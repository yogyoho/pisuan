"""规范库直连抽取质量诊断报告：覆盖度 KPI 与可操作问题清单。

口径与文档列表一致：产物计数取每个文件最新一次成功(含部分成功)的直连任务；
图谱指标不纳入本报告（直连管线不写图谱，旧 enrich 图谱写入已随管线退役）。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy import text as sql_text

from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.storage.postgres.manager import pg_manager
from pisuan.storage.postgres.models_knowledge import KnowledgeFile

# 候选指标超过该天数仍未核验即进入「长期未核验」清单
STALE_CANDIDATE_DAYS = 7


async def build_quality_report(kb_id: str) -> dict[str, Any]:
    """聚合 KB 直连抽取质量诊断报告；KPI 与问题清单均可追溯到具体文件/任务。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        file_rows = (
            await session.execute(
                select(KnowledgeFile).where(
                    KnowledgeFile.kb_id == kb_id,
                    KnowledgeFile.is_folder.is_(False),
                )
            )
        ).scalars().all()

        latest_direct_rows = (
            await session.execute(
                sql_text(
                    """
                    SELECT DISTINCT ON (file_id)
                           file_id, job_id, doc_code, status, total_pages,
                           started_at, finished_at, error_message
                      FROM regulation_pdf_extract_jobs
                     WHERE kb_id = :kb_id
                     ORDER BY file_id, started_at DESC, job_id DESC
                    """
                ),
                {"kb_id": kb_id},
            )
        ).mappings()
        latest_success_rows = (
            await session.execute(
                sql_text(
                    """
                    SELECT DISTINCT ON (file_id)
                           file_id, job_id, doc_code
                      FROM regulation_pdf_extract_jobs
                     WHERE kb_id = :kb_id AND status IN ('success', 'partial')
                     ORDER BY file_id, finished_at DESC NULLS LAST, started_at DESC, job_id DESC
                    """
                ),
                {"kb_id": kb_id},
            )
        ).mappings()

    latest_direct = {str(row.file_id): dict(row) for row in latest_direct_rows}
    latest_success = {str(row.file_id): dict(row) for row in latest_success_rows}
    success_job_ids = [row["job_id"] for row in latest_success.values()]

    table_stats: dict[str, dict[str, int]] = {}
    unclassified: list[dict[str, Any]] = []
    review_by_job: dict[str, dict[str, int]] = {}
    stale_candidates: list[dict[str, Any]] = []

    if success_job_ids:
        table_stat_rows = (
            await session.execute(
                sql_text(
                    """
                    SELECT t.job_id,
                           count(*) AS tables_total,
                           count(*) FILTER (WHERE t.table_role = 'limit') AS tables_limit
                      FROM regulation_pdf_extract_tables t
                     WHERE t.job_id = ANY(:job_ids)
                     GROUP BY t.job_id
                    """
                ),
                {"job_ids": success_job_ids},
            )
        ).mappings()
        table_stats = {
            str(row.job_id): {
                "total": int(row.tables_total or 0),
                "limit": int(row.tables_limit or 0),
            }
            for row in table_stat_rows
        }

        unclassified_rows = (
            await session.execute(
                sql_text(
                    """
                    SELECT j.file_id, j.doc_code, t.unit_no, t.title, t.table_role, t.row_count
                      FROM regulation_pdf_extract_tables t
                      JOIN regulation_pdf_extract_jobs j ON j.job_id = t.job_id
                     WHERE t.job_id = ANY(:job_ids) AND t.table_role <> 'limit'
                     ORDER BY j.file_id, t.unit_no
                     LIMIT 50
                    """
                ),
                {"job_ids": success_job_ids},
            )
        ).mappings()
        unclassified = [dict(row) for row in unclassified_rows]

        review_rows = (
            await session.execute(
                sql_text(
                    """
                    SELECT job_id,
                           count(*) FILTER (WHERE status = 'candidate') AS candidate,
                           count(*) FILTER (WHERE status = 'published') AS published,
                           count(*) FILTER (WHERE status = 'discarded') AS discarded,
                           count(*) FILTER (WHERE status = 'candidate'
                                     AND created_at < now() - make_interval(days => :stale_days)) AS stale
                      FROM regulation_pdf_extract_indicators
                     WHERE job_id = ANY(:job_ids)
                     GROUP BY job_id
                    """
                ),
                {"job_ids": success_job_ids, "stale_days": STALE_CANDIDATE_DAYS},
            )
        ).mappings()
        review_by_job = {
            str(row.job_id): {
                "candidate": int(row.candidate or 0),
                "published": int(row.published or 0),
                "discarded": int(row.discarded or 0),
                "stale": int(row.stale or 0),
            }
            for row in review_rows
        }

        stale_rows = (
            await session.execute(
                sql_text(
                    """
                    SELECT j.file_id, j.doc_code, i.id AS candidate_id,
                           i.pollutant, i.metric, i.created_at
                      FROM regulation_pdf_extract_indicators i
                      JOIN regulation_pdf_extract_jobs j ON j.job_id = i.job_id
                     WHERE i.job_id = ANY(:job_ids) AND i.status = 'candidate'
                       AND i.created_at < now() - make_interval(days => :stale_days)
                     ORDER BY i.created_at
                     LIMIT 50
                    """
                ),
                {"job_ids": success_job_ids, "stale_days": STALE_CANDIDATE_DAYS},
            )
        ).mappings()
        stale_candidates = [
            {**dict(row), "created_at": row.created_at.isoformat() if row.created_at else None}
            for row in stale_rows
        ]

    return _summarize_quality(
        kb_id,
        [dict(file_id=f.file_id, filename=f.filename) for f in file_rows],
        latest_direct,
        latest_success,
        table_stats,
        review_by_job,
        unclassified,
        stale_candidates,
    )


def _summarize_quality(
    kb_id: str,
    files: list[dict[str, Any]],
    latest_direct: dict[str, dict[str, Any]],
    latest_success: dict[str, dict[str, Any]],
    table_stats: dict[str, dict[str, int]],
    review_by_job: dict[str, dict[str, int]],
    unclassified: list[dict[str, Any]],
    stale_candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """纯函数组装报告：KPI 与问题清单全部可追溯到文件 / 任务 / 候选行。"""
    files_by_id = {f["file_id"]: f for f in files}
    documents = len(files)

    not_extracted: list[dict[str, Any]] = []
    failed_docs: list[dict[str, Any]] = []
    extracted_documents = 0
    tables_total = 0
    tables_limit = 0
    review_total = {"candidate": 0, "published": 0, "discarded": 0, "stale": 0}

    for file in files:
        file_id = file["file_id"]
        job = latest_direct.get(file_id)
        if not job:
            not_extracted.append({"file_id": file_id, "filename": file["filename"]})
            continue
        if job["status"] in ("failed", "conflict"):
            failed_docs.append(
                {
                    "file_id": file_id,
                    "filename": file["filename"],
                    "status": job["status"],
                    "error_message": job.get("error_message") or "",
                }
            )
        if job["status"] in ("success", "partial"):
            extracted_documents += 1
            stats = table_stats.get(job["job_id"], {"total": 0, "limit": 0})
            tables_total += stats["total"]
            tables_limit += stats["limit"]
            review = review_by_job.get(job["job_id"], {})
            for key in review_total:
                review_total[key] += int(review.get(key, 0))

    doc_code_by_file: dict[str, set[str]] = {}
    for file_id, row in latest_success.items():
        code = str(row.get("doc_code") or "").strip()
        if code:
            doc_code_by_file.setdefault(code, set()).add(file_id)
    doc_code_conflicts = [
        {
            "doc_code": code,
            "files": sorted(
                files_by_id[fid]["filename"] for fid in fids if fid in files_by_id
            ),
        }
        for code, fids in doc_code_by_file.items()
        if len(fids) > 1
    ]

    indicators_total = review_total["candidate"] + review_total["published"] + review_total["discarded"]

    def _ratio(part: int, whole: int) -> float:
        return round(part / whole, 4) if whole else 0.0

    return {
        "kb_id": kb_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stale_candidate_days": STALE_CANDIDATE_DAYS,
        "summary": {
            "documents": documents,
            "extracted_documents": extracted_documents,
            "document_coverage": _ratio(extracted_documents, documents),
            "failed_documents": len(failed_docs),
            "table_candidates": tables_total,
            "limit_tables": tables_limit,
            "limit_table_coverage": _ratio(tables_limit, tables_total),
            "indicator_candidates": indicators_total,
            "published": review_total["published"],
            "discarded": review_total["discarded"],
            "verified_ratio": _ratio(review_total["published"], indicators_total),
            "stale_candidates": review_total["stale"],
            "doc_code_conflicts": len(doc_code_conflicts),
        },
        "issues": {
            "not_extracted_docs": not_extracted,
            "failed_docs": failed_docs,
            "unclassified_tables": unclassified,
            "stale_candidates": stale_candidates,
            "doc_code_conflicts": doc_code_conflicts,
        },
    }
