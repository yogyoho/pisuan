"""规范文档富化编排：读 chunks → 解析结构 → 表格打标分流 → 提取指标/方法映射 → 回填 tags → 建图"""

from __future__ import annotations

import json
import math
import re
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy import text as sql_text

from pisuan.extensions.regulation_library import indicator_extractor
from pisuan.extensions.regulation_library.graph_writer import RegulationGraphWriter
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.extensions.regulation_library.taxonomy_extractor import extract_taxonomy_rows, row_id
from pisuan.extensions.regulation_library.table_role_classifier import (
    TableRoleClassifier,
    classify_table_role_by_title,
)
from pisuan.extensions.regulation_library.table_splitter import split_table_units
from pisuan.extensions.regulation_library.unit_parser import parse_chunk_unit
from pisuan.services.eia_data_service import _SKILL_ROOT
from pisuan.services.eia_limit_extract_core import norm_code
from pisuan.services.task_service import Tasker
from pisuan.config.options import invalidate_option_cache, system_options, update_option_value
from pisuan.storage.postgres.manager import pg_manager
from pisuan.storage.postgres.models_knowledge import KnowledgeChunk
from pisuan.storage.postgres.models_knowledge import KnowledgeFile
from pisuan.utils import logger
from pisuan.utils.datetime_utils import format_utc_datetime

_ALL_ROLES = ("limit", "method", "criteria", "param", "taxonomy", "other")
_CONTINUATION_RE = re.compile(r"[（(]续[)）]\s*$")  # 续表 unit_no 后缀（表N（续）），半/全角括号兼容
_MANUAL_MAX_ROWS = 500  # 手工单次录入行数上限（防误传超大载荷）
_MANUAL_UNIT_NO = "手录"  # 手工行统一表单元号
_DOC_CODE_RE = re.compile(
    r"(?:GB/T|GBT|GB|HJ|DB\d{1,2}|CJ|SL|NY)\s*\d{3,5}(?:\.\d+)?(?:\s*[-—–]\s*\d{4})?",
    re.IGNORECASE,
)

REGULATION_RUN_ACTIVE_STATUSES = {"queued", "running"}
REGULATION_RUN_STATUS_ORDER = (
    "not_extracted",
    "queued",
    "running",
    "success",
    "partial",
    "failed",
    "conflict",
    "canceled",
)


def resolve_run_status(summary: dict[str, Any]) -> str:
    """从表格执行汇总直接解析运行终态；skipped 是非结构化表的正常结果。"""
    success = int(summary.get("success") or 0)
    failed = int(summary.get("failed") or 0)
    conflict = int(summary.get("conflict") or 0)
    if conflict:
        return "conflict"
    if failed and success:
        return "partial"
    if failed:
        return "failed"
    return "success"

# enrich 幂等删旧：仅清自身候选行——expert 权威行对重跑免疫（P1 合流，spec §5）
ENRICH_DELETE_SQL = """
DELETE FROM standard_indicators
 WHERE doc_code = :code AND source = 'enrich'
   AND COALESCE(review_state, 'active') = 'active'
   AND COALESCE(conflict_state, 'none') <> 'unresolved'
"""


class StandardConflictError(Exception):
    """standard_indicators 写冲突（手工行挡道 / doc_code 已存在 / 非手工行），路由映射 409。"""


class EnrichRunInProgressError(Exception):
    """同一标准的规范加工任务仍在进行中，路由映射 409。"""


class EnrichRunStateError(Exception):
    """加工运行不存在或已离开 queued/running 状态，任务状态更新被拒绝。"""


def _indicator_replacement_key(row: dict[str, Any]) -> str:
    """构造重跑保护键；同键说明是同一抽取行，保留人工治理状态。"""
    return json.dumps(
        {
            "unit_no": str(row.get("unit_no") or "").strip(),
            "pollutant": str(row.get("pollutant") or "").strip(),
            "metric": str(row.get("metric") or "").strip(),
            "limit_value": None if row.get("limit_value") is None else float(row["limit_value"]),
            "unit": str(row.get("unit") or "").strip(),
            "condition": str(row.get("condition") or "").strip(),
            "category": str(row.get("category") or "").strip(),
            "period": str(row.get("period") or "").strip(),
        },
        ensure_ascii=False,
        sort_keys=True,
    )


async def _load_protected_enrich_rows(session: Any, doc_code: str, unit_no: str | None = None) -> dict[str, dict[str, Any]]:
    """读取已人工裁决或冲突中的 enrich 行，防止幂等重跑抹掉证据。"""
    sql = """
        SELECT id, doc_code, doc_name, unit_no, chunk_id, pollutant, metric,
               limit_value, unit, condition, category, period,
               review_state, conflict_state
          FROM standard_indicators
         WHERE doc_code = :code AND source = 'enrich'
           AND (COALESCE(review_state, 'active') NOT IN ('active')
                OR COALESCE(conflict_state, 'none') = 'unresolved')
    """
    params: dict[str, Any] = {"code": doc_code}
    if unit_no is not None:
        sql += " AND unit_no = :unit_no"
        params["unit_no"] = unit_no
    rows = (await session.execute(sql_text(sql), params)).mappings().all()
    return {_indicator_replacement_key(dict(row)): dict(row) for row in rows}


async def enqueue_batch_enrich_jobs(
    file_ids: list[str],
    operator: str | None,
    tasker: Tasker,
) -> dict[str, Any]:
    """校验文件并逐个创建加工运行、durable 任务及其关联；返回本次批次元数据。"""
    await ensure_schema()
    kb_id = await get_bound_kb_id()
    normalized_file_ids = [file_id.strip() for file_id in file_ids]
    if not normalized_file_ids or any(not file_id for file_id in normalized_file_ids):
        raise ValueError("file_ids 必须是非空字符串列表")
    if len(set(normalized_file_ids)) != len(normalized_file_ids):
        raise ValueError("file_ids 不能重复")

    created_tasks: list[dict[str, Any]] = []
    async with pg_manager.get_async_session_context() as session:
        try:
            files = (
                await session.execute(
                    select(KnowledgeFile).where(
                        KnowledgeFile.kb_id == kb_id,
                        KnowledgeFile.file_id.in_(normalized_file_ids),
                        KnowledgeFile.is_folder.is_(False),
                    )
                )
            ).scalars().all()
            files_by_id = {file.file_id: file for file in files}
            missing = [file_id for file_id in normalized_file_ids if file_id not in files_by_id]
            if missing:
                raise ValueError(f"文件不存在或不是文件: {', '.join(missing)}")
            chunk_rows = (
                await session.execute(
                    select(KnowledgeChunk.file_id, KnowledgeChunk.tags).where(
                        KnowledgeChunk.kb_id == kb_id,
                        KnowledgeChunk.file_id.in_(normalized_file_ids),
                    )
                )
            ).all()
            tags_by_file: dict[str, list[str]] = {file_id: [] for file_id in normalized_file_ids}
            for file_id, tags in chunk_rows:
                code = str((tags or {}).get("doc_code") or "").strip()
                if code:
                    tags_by_file[file_id].append(code)

            created_tasks = []
            for file_id in normalized_file_ids:
                file = files_by_id[file_id]
                doc_code = _suggest_doc_code(file.filename or "", tags_by_file[file_id])
                if not doc_code:
                    raise ValueError(f"文件没有可解析的标准编号: {file_id}")
                run_id = await start_enrich_run_in_session(
                    session,
                    kb_id,
                    file_id,
                    doc_code,
                    (file.original_filename or file.filename or file_id).rsplit(".", 1)[0],
                    "technical_standard",
                    operator,
                )
                task = await tasker.create_in_session(
                    session,
                    name=f"regulation enrich {doc_code}",
                    task_type="regulation_enrich",
                    payload={"run_id": run_id},
                )
                await attach_enrich_run_task_in_session(
                    session,
                    run_id,
                    task_id=task.id,
                    stage="queued",
                    total_tables=0,
                    input_hash=None,
                )
                created_tasks.append(
                    {"task_id": task.id, "run_id": run_id, "file_id": file_id, "task": task}
                )
            await session.commit()
        except Exception:
            await session.rollback()
            raise

    for created_task in created_tasks:
        task = created_task.pop("task")
        await tasker.publish(task)
    return {"job_id": uuid.uuid4().hex, "tasks": created_tasks}


async def get_enrich_job_task(task_id: str, kb_id: str) -> dict[str, Any] | None:
    """按 ID 读取绑定指定知识库的 regulation enrich 任务。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        row = (
            await session.execute(
                sql_text(
                    """
                    SELECT t.id, t.type, r.kb_id
                      FROM tasks t
                      JOIN regulation_enrich_runs r ON r.task_id = t.id
                     WHERE t.id = :task_id
                    """
                ),
                {"task_id": task_id},
            )
        ).mappings().first()
    if row is None or row["type"] != "regulation_enrich" or row["kb_id"] != kb_id:
        return None
    return dict(row)


async def list_enrich_jobs(kb_id: str, status: str | None, limit: int) -> dict[str, Any]:
    """返回绑定知识库下 regulation_enrich 任务及其关联加工运行的列表与总数。"""
    await ensure_schema()
    filters = "t.type = 'regulation_enrich' AND r.kb_id = :kb_id"
    params: dict[str, Any] = {"kb_id": kb_id, "limit": limit}
    if status:
        filters += " AND t.status = :status"
        params["status"] = status
    async with pg_manager.get_async_session_context() as session:
        total = int(
            await session.scalar(
                sql_text(
                    f"SELECT count(*) FROM tasks t JOIN regulation_enrich_runs r ON r.task_id = t.id WHERE {filters}"
                ),
                params,
            )
            or 0
        )
        rows = (
            await session.execute(
                sql_text(
                    f"""
                    SELECT t.*, r.run_id, r.file_id, r.doc_code, r.doc_name,
                           r.status AS run_status, r.stage, r.progress,
                           r.processed_tables, r.total_tables,
                           r.started_at AS run_started_at,
                           r.finished_at AS run_finished_at,
                           r.error_message AS run_error_message
                      FROM tasks t
                      JOIN regulation_enrich_runs r ON r.task_id = t.id
                     WHERE {filters}
                     ORDER BY r.started_at DESC, r.id DESC
                     LIMIT :limit
                    """
                ),
                params,
            )
        ).mappings().all()
    return {"items": [dict(row) for row in rows], "total": total}


_ENRICH_TERMINAL_TRANSITIONS = {
    "success": ("queued", "running"),
    "partial": ("queued", "running"),
    "failed": ("queued", "running"),
    "canceled": ("queued", "running"),
    "conflict": ("queued", "running"),
}


_ENRICH_TERMINAL_STAGES = {
    "success": "completed",
    "partial": "completed",
    "failed": "failed",
    "canceled": "canceled",
    "conflict": "conflict",
}


def _suggest_doc_code(filename: str, tag_codes: list[str]) -> str:
    """优先取富化 chunk 中的 doc_code；未加工文件从标准文件名解析标准号。"""
    counts = Counter(code.strip() for code in tag_codes if str(code or "").strip())
    if counts:
        return counts.most_common(1)[0][0]
    normalized = (filename or "").replace("－", "-").replace("—", "-").replace("／", "/").upper()
    match = _DOC_CODE_RE.search(normalized)
    if not match:
        return ""
    return re.sub(r"\s+", "", match.group(1)) if match.groups() else re.sub(r"\s+", "", match.group(0))


def _build_regulation_document_items(
    files: list[Any],
    chunks: list[Any],
    direct_metrics_by_file: dict[str, dict[str, Any]],
    indicator_review_by_job: dict[str, dict[str, int]],
) -> list[dict[str, Any]]:
    """把文件、chunk 标准号提示与最新直连任务产物组装为文档工作台行；纯函数便于测试。

    产物口径为该文件最新一次成功(含部分成功)的直连任务；chunk 标签仅用于提示
    已识别的标准号，不再提供结构单元/表格/指标计数。
    """
    chunks_by_file: dict[str, list[Any]] = {}
    for chunk in chunks:
        chunks_by_file.setdefault(chunk.file_id, []).append(chunk)

    items: list[dict[str, Any]] = []
    for file in files:
        file_chunks = chunks_by_file.get(file.file_id, [])
        doc_codes: Counter[str] = Counter()
        for chunk in file_chunks:
            code = str((chunk.tags or {}).get("doc_code") or "").strip()
            if code:
                doc_codes[code] += 1

        metrics_row = direct_metrics_by_file.get(file.file_id)
        review = (
            indicator_review_by_job.get(str(metrics_row["job_id"]), {})
            if metrics_row
            else {}
        )
        suggested_code = _suggest_doc_code(file.filename or "", list(doc_codes.elements()))
        suggested_name = re.sub(r"\.(pdf|docx?|md)$", "", file.filename or "", flags=re.IGNORECASE)
        suggested_name = re.sub(r"^\s*《?|\》?\s*$", "", suggested_name).strip()
        suggested_name = re.sub(
            r"\s*(GB/T|GBT|GB|HJ|DB\d{0,2}|CJ|SL|NY)\s*\d{3,5}(?:\.\d+)?(?:\s*[-—–]\s*\d{4})?.*$",
            "",
            suggested_name,
            flags=re.IGNORECASE,
        ).strip("《》（）() -—–")

        items.append(
            {
                "file_id": file.file_id,
                "kb_id": file.kb_id,
                "filename": file.filename,
                "status": file.status,
                "file_size": int(file.file_size or 0),
                "updated_at": file.updated_at.isoformat() if file.updated_at else None,
                "doc_codes": sorted(doc_codes),
                "suggested_doc_code": suggested_code,
                "suggested_doc_name": suggested_name,
                "metrics": {
                    "pages": int(metrics_row["total_pages"] or 0) if metrics_row else 0,
                    "tables": int(metrics_row["total_tables"] or 0) if metrics_row else 0,
                    "indicators": (
                        int(review.get("candidate", 0))
                        + int(review.get("published", 0))
                        + int(review.get("discarded", 0))
                    ),
                    "clauses": int(metrics_row["total_clauses"] or 0) if metrics_row else 0,
                },
                "indicator_review": {
                    "candidate": int(review.get("candidate", 0)),
                    "published": int(review.get("published", 0)),
                    "discarded": int(review.get("discarded", 0)),
                },
            }
        )
    return items


async def list_regulation_documents(
    kb_id: str,
    *,
    keyword: str | None = None,
  status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """列出规范知识库中的文件及其加工/指标状态，供页面工作台消费。"""
    await ensure_schema()
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    async with pg_manager.get_async_session_context() as session:
        file_result = await session.execute(
            select(KnowledgeFile)
            .where(KnowledgeFile.kb_id == kb_id, KnowledgeFile.is_folder.is_(False))
            .order_by(KnowledgeFile.filename)
        )
        files = file_result.scalars().all()
        chunk_result = await session.execute(
            select(
                KnowledgeChunk.file_id,
                KnowledgeChunk.tags,
            ).where(KnowledgeChunk.kb_id == kb_id)
        )

        class _ChunkRow:
            def __init__(self, file_id: str, tags: Any):
                self.file_id = file_id
                self.tags = tags

        chunks = [_ChunkRow(row.file_id, row.tags) for row in chunk_result.all()]

        # 最新一次直连任务(任意状态)：驱动处理状态与最近提取时间
        latest_direct_rows = (
            await session.execute(
                sql_text(
                    """
                    SELECT DISTINCT ON (file_id)
                           job_id, file_id, status, started_at, finished_at, error_message
                      FROM regulation_pdf_extract_jobs
                     WHERE kb_id = :kb_id
                     ORDER BY file_id, started_at DESC, job_id DESC
                    """
                ),
                {"kb_id": kb_id},
            )
        ).mappings()
        # 最新一次成功(含部分成功)任务：驱动产物计数，重新抽取后即被新任务取代
        latest_success_rows = (
            await session.execute(
                sql_text(
                    """
                    SELECT DISTINCT ON (file_id)
                           file_id, job_id, total_pages, total_tables, total_clauses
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
    review_by_job: dict[str, dict[str, int]] = {}
    success_job_ids = [row["job_id"] for row in latest_success.values()]
    if success_job_ids:
        review_rows = (
            await session.execute(
                sql_text(
                    """
                    SELECT job_id,
                           count(*) FILTER (WHERE status = 'candidate') AS candidate,
                           count(*) FILTER (WHERE status = 'published') AS published,
                           count(*) FILTER (WHERE status = 'discarded') AS discarded
                      FROM regulation_pdf_extract_indicators
                     WHERE job_id = ANY(:job_ids)
                     GROUP BY job_id
                    """
                ),
                {"job_ids": success_job_ids},
            )
        ).mappings()
        review_by_job = {
            str(row.job_id): {
                "candidate": int(row.candidate or 0),
                "published": int(row.published or 0),
                "discarded": int(row.discarded or 0),
            }
            for row in review_rows
        }

    items = _build_regulation_document_items(files, chunks, latest_success, review_by_job)
    for item in items:
        job = latest_direct.get(item["file_id"])
        item["last_run_id"] = job["job_id"] if job else None
        item["last_run_status"] = job["status"] if job else "not_extracted"
        item["last_run_started_at"] = (
            job["started_at"].isoformat() if job and job["started_at"] else None
        )
        item["last_run_finished_at"] = (
            job["finished_at"].isoformat() if job and job["finished_at"] else None
        )
        item["last_run_error"] = job["error_message"] if job else None
        item["processing"] = job["status"] in REGULATION_RUN_ACTIVE_STATUSES if job else False
        item["run_status"] = job["status"] if job else "not_extracted"
        item["status_reason"] = (
            job["error_message"] if job and job["status"] in {"failed", "conflict"} else ""
        )
    summary = {
        "documents": len(items),
        "enriched": sum(1 for item in items if item["run_status"] == "success"),
        "indicators": sum(item["metrics"]["indicators"] for item in items),
        "verified": sum(item["indicator_review"]["published"] for item in items),
        "status_counts": {
            status: sum(1 for item in items if item["run_status"] == status)
            for status in REGULATION_RUN_STATUS_ORDER
        },
    }
    if keyword:
        keyword_value = keyword.strip().lower()
        items = [
            item
            for item in items
            if keyword_value in " ".join([item["filename"], item["suggested_doc_code"], *item["doc_codes"]]).lower()
        ]
    if status:
        items = [item for item in items if item["run_status"] == status]
    total = len(items)
    start = (page - 1) * page_size
    return {
        "kb_id": kb_id,
        "items": items[start : start + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "summary": summary,
    }


async def get_bound_kb_id() -> str:
    """返回当前部署绑定的标准规范库知识库 ID；空串表示未绑定。"""
    config = await system_options.get()
    return str(config.get("regulation_library_kb_id") or "").strip()


async def bind_kb(kb_id: str, operator: str | None) -> str:
    """手动绑定当前部署的标准规范库；必须为已索引知识库，写后失效配置缓存。"""
    from pisuan.knowledge.runtime import knowledge_base

    kb_id = str(kb_id or "").strip()
    if not kb_id:
        raise ValueError("kb_id 不能为空")
    if await knowledge_base.get_database_info(kb_id) is None:
        raise ValueError(f"绑定的知识库不存在: {kb_id}")
    async with pg_manager.get_async_session_context() as session:
        await update_option_value(
            session,
            system_options.key,
            {"regulation_library_kb_id": kb_id},
            operator or "",
        )
        await session.commit()
    await invalidate_option_cache(system_options.key)
    return kb_id


async def start_enrich_run(
    kb_id: str,
    file_id: str,
    doc_code: str,
    doc_name: str,
    doc_type: str,
    operator: str | None,
) -> str:
    """创建一次规范加工的 queued 记录，返回 run_id。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        run_id = await start_enrich_run_in_session(
            session,
            kb_id,
            file_id,
            doc_code,
            doc_name,
            doc_type,
            operator,
        )
        await session.commit()
    return run_id


async def start_enrich_run_in_session(
    session,
    kb_id: str,
    file_id: str,
    doc_code: str,
    doc_name: str,
    doc_type: str,
    operator: str | None,
) -> str:
    """在调用方事务内创建加工运行；重复编号的 active run 会导致整批回滚。"""
    run_id = uuid.uuid4().hex
    await session.execute(
        sql_text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"regulation-enrich:{kb_id}:{doc_code}"},
    )
    await session.execute(
        sql_text(
            """
            UPDATE regulation_enrich_runs
               SET status = 'failed',
                   finished_at = now(),
                   error_message = '加工进程中断或超过 30 分钟未收敛',
                   updated_at = now()
  WHERE kb_id = :kb_id
  AND doc_code = :doc_code
  AND status IN ('queued', 'running')
               AND started_at < now() - interval '30 minutes'
            """
        ),
        {"kb_id": kb_id, "doc_code": doc_code},
    )
    active_run = await session.execute(
        sql_text(
            """
            SELECT run_id
              FROM regulation_enrich_runs
             WHERE kb_id = :kb_id
               AND doc_code = :doc_code
  AND status IN ('queued', 'running')
             LIMIT 1
            """
        ),
        {"kb_id": kb_id, "doc_code": doc_code},
    )
    if active_run.scalar_one_or_none() is not None:
        raise EnrichRunInProgressError(f"{doc_code} 正在加工，请等待当前任务完成")
    await session.execute(
        sql_text(
            """
            INSERT INTO regulation_enrich_runs
                (run_id, kb_id, file_id, doc_code, doc_name, doc_type,
                 status, started_by, started_at)
            VALUES
                (:run_id, :kb_id, :file_id, :doc_code, :doc_name, :doc_type,
  'queued', :started_by, now())
            """
        ),
        {
            "run_id": run_id,
            "kb_id": kb_id,
            "file_id": file_id,
            "doc_code": doc_code,
            "doc_name": doc_name,
            "doc_type": doc_type,
            "started_by": operator,
        },
    )
    return run_id


async def attach_enrich_run_task(
    run_id: str,
    *,
    task_id: str,
    stage: str,
    total_tables: int,
    input_hash: str | None = None,
) -> None:
    """将派发成功的 durable task 绑定到 queued 加工运行。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await attach_enrich_run_task_in_session(
            session,
            run_id,
            task_id=task_id,
            stage=stage,
            total_tables=total_tables,
            input_hash=input_hash,
        )
        await session.commit()


async def attach_enrich_run_task_in_session(
    session,
    run_id: str,
    *,
    task_id: str,
    stage: str,
    total_tables: int,
    input_hash: str | None = None,
) -> None:
    """在调用方事务内 guarded 绑定任务；未命中 queued 运行时抛错回滚。"""
    result = await session.execute(
        sql_text(
            """
            UPDATE regulation_enrich_runs
               SET task_id = :task_id,
                   stage = :stage,
                   total_tables = :total_tables,
                   input_hash = :input_hash,
                   updated_at = now()
             WHERE run_id = :run_id
             AND status = 'queued'
               AND (task_id IS NULL OR task_id = :task_id)
            """
        ),
        {
            "run_id": run_id,
            "task_id": task_id,
            "stage": stage,
            "total_tables": total_tables,
            "input_hash": input_hash,
        },
    )
    if result.rowcount == 0:
        raise EnrichRunStateError(f"加工运行不存在或不在 queued/running 状态: {run_id}")




async def update_enrich_run_progress(
    run_id: str,
    *,
    stage: str,
    progress: int,
    processed_tables: int,
    expected_task_id: str | None = None,
) -> None:
    """更新 worker 汇报的加工阶段与表格进度。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(
            sql_text(
                """
                UPDATE regulation_enrich_runs
                SET status = 'running',
                    stage = :stage,
                       progress = :progress,
                       processed_tables = :processed_tables,
                       updated_at = now()
                 WHERE run_id = :run_id
                 AND status IN ('queued', 'running')
                   AND (
                       (task_id IS NULL AND CAST(:expected_task_id AS VARCHAR) IS NULL)
                       OR (task_id IS NOT NULL AND task_id = CAST(:expected_task_id AS VARCHAR))
                   )
                """
            ),
            {
                "run_id": run_id,
                "stage": stage,
                "progress": progress,
                "processed_tables": processed_tables,
                "expected_task_id": expected_task_id,
            },
        )
        if result.rowcount == 0:
            raise EnrichRunStateError(f"加工运行不存在或不在 queued/running 状态: {run_id}")
        await session.commit()


async def get_enrich_run_by_task_id(task_id: str) -> dict[str, Any] | None:
    """按 durable task ID 读取加工运行，供 worker 定位执行上下文。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(
            sql_text("SELECT * FROM regulation_enrich_runs WHERE task_id = :task_id"),
            {"task_id": task_id},
        )
        row = result.mappings().first()
    return dict(row) if row is not None else None


async def delete_enrich_run(run_id: str) -> None:
    """按 run ID 删除加工运行记录，仅用于测试数据清理。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            sql_text("DELETE FROM regulation_enrich_runs WHERE run_id = :run_id"),
            {"run_id": run_id},
        )
        await session.commit()


async def finish_enrich_run_in_session(
    session,
    run_id: str,
    status: str,
    *,
    error_message: str | None = None,
    result: dict[str, Any] | None = None,
    expected_task_id: str | None = None,
    cancel_reason: str | None = None,
) -> None:
    """在既有事务中 guarded 收敛运行，供 Tasker hook 复用。"""
    if status not in _ENRICH_TERMINAL_TRANSITIONS:
        raise ValueError(f"不支持的加工运行终态: {status}")
    table_count = (
        int(result["tables"])
        if status == "success" and isinstance(result, dict) and result.get("tables") is not None
        else None
    )
    statement = """
        UPDATE regulation_enrich_runs
           SET status = CAST(:status AS VARCHAR),
               stage = CAST(:stage AS VARCHAR),
               progress = :progress,
               processed_tables = CASE
                   WHEN CAST(:table_count AS INTEGER) IS NULL THEN processed_tables
                   ELSE CAST(:table_count AS INTEGER)
               END,
               total_tables = CASE
                   WHEN CAST(:table_count AS INTEGER) IS NULL THEN total_tables
                   ELSE CAST(:table_count AS INTEGER)
               END,
               finished_at = now(),
               error_message = :error_message,
               result = CAST(:result AS JSONB),
               canceled_at = CASE WHEN CAST(:status AS VARCHAR) = 'canceled' THEN now() ELSE canceled_at END,
               cancel_reason = CASE
                   WHEN CAST(:status AS VARCHAR) = 'canceled' THEN :cancel_reason
                   ELSE cancel_reason
               END,
               updated_at = now()
         WHERE run_id = :run_id
           AND status IN ('queued', 'running')
           AND (
               (task_id IS NULL AND CAST(:expected_task_id AS VARCHAR) IS NULL)
               OR (task_id IS NOT NULL AND task_id = CAST(:expected_task_id AS VARCHAR))
           )
    """
    params = {
        "run_id": run_id,
        "status": status,
        "stage": _ENRICH_TERMINAL_STAGES[status],
        "progress": 100,
        "table_count": table_count,
        "error_message": error_message,
        "result": json.dumps(result, ensure_ascii=False) if result is not None else None,
        "cancel_reason": cancel_reason if status == "canceled" else None,
    }
    params["expected_task_id"] = expected_task_id
    update_result = await session.execute(sql_text(statement), params)
    if update_result.rowcount == 0:
        raise EnrichRunStateError(f"加工运行不存在或已是终态: run_id={run_id}")


async def cancel_superseded_by_success_in_session(
    session,
    run_id: str,
    *,
    expected_task_id: str,
) -> bool:
    """在同一 owning transaction 中判断已提交成功/部分成功是否优先于取消。"""
    row = (
        await session.execute(
            sql_text(
                """
                SELECT status, task_id
                  FROM regulation_enrich_runs
                 WHERE run_id = :run_id
                """
            ),
            {"run_id": run_id},
        )
    ).mappings().first()
    return bool(
        row is not None
        and row["status"] in {"success", "partial"}
        and str(row["task_id"] or "") == expected_task_id
    )


async def get_enrich_run_hook_alignment_in_session(
    session,
    run_id: str,
    *,
    expected_task_id: str,
) -> dict[str, Any] | None:
    """在同一 owning transaction 中读取 run 终态，供 task hook 对齐。"""
    row = (
        await session.execute(
            sql_text(
                """
                SELECT status, task_id
                  FROM regulation_enrich_runs
                 WHERE run_id = :run_id
                """
            ),
            {"run_id": run_id},
        )
    ).mappings().first()
    if row is None or str(row["task_id"] or "") != expected_task_id:
        return None
    return dict(row)


async def finish_enrich_run(
    run_id: str,
    status: str,
    *,
    error_message: str | None = None,
    result: dict[str, Any] | None = None,
    expected_task_id: str | None = None,
    cancel_reason: str | None = None,
) -> None:
    """收敛一次规范加工记录；result 仅保存统计与图谱写入结果。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await finish_enrich_run_in_session(
            session,
            run_id,
            status,
            error_message=error_message,
            result=result,
            expected_task_id=expected_task_id,
            cancel_reason=cancel_reason,
        )


async def cancel_enrich_run(
    run_id: str,
    *,
    cancel_reason: str,
    expected_task_id: str,
) -> None:
    """仅把仍在执行的加工运行 guarded 收敛为 canceled。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await finish_enrich_run_in_session(
            session,
            run_id,
            "canceled",
            cancel_reason=cancel_reason,
            expected_task_id=expected_task_id,
        )


async def get_regulation_document_detail(kb_id: str, file_id: str) -> dict[str, Any]:
    """返回单份规范的 chunk 结构、表格分类、指标预览和加工运行历史。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        file = (
            await session.execute(
                select(KnowledgeFile).where(
                    KnowledgeFile.kb_id == kb_id,
                    KnowledgeFile.file_id == file_id,
                    KnowledgeFile.is_folder.is_(False),
                )
            )
        ).scalar_one_or_none()
        if file is None:
            return {}

        chunks = (
            await session.execute(
                select(KnowledgeChunk)
                .where(KnowledgeChunk.kb_id == kb_id, KnowledgeChunk.file_id == file_id)
                .order_by(KnowledgeChunk.chunk_index)
            )
        ).scalars().all()
        runs = (
            await session.execute(
                sql_text(
                    """
                    SELECT run_id, status, started_by, started_at, finished_at,
                           error_message, result
                      FROM regulation_enrich_runs
                     WHERE kb_id = :kb_id AND file_id = :file_id
                     ORDER BY started_at DESC, id DESC
                    """
                ),
                {"kb_id": kb_id, "file_id": file_id},
            )
        ).mappings().all()

    doc_codes: set[str] = set()
    units: list[dict[str, Any]] = []
    table_roles: dict[str, int] = {}
    for chunk in chunks:
        tags = chunk.tags or {}
        code = str(tags.get("doc_code") or "").strip()
        if not code:
            continue
        doc_codes.add(code)
        if tags.get("unit_no"):
            units.append(
                {
                    "chunk_id": chunk.chunk_id,
                    "chunk_index": chunk.chunk_index,
                    "doc_code": code,
                    "unit_no": str(tags.get("unit_no") or ""),
                    "unit_type": str(tags.get("unit_type") or "other"),
                    "parent_unit": tags.get("parent_unit"),
                    "title": tags.get("title") or "",
                    "table_role": tags.get("table_role"),
                }
            )
            # 单表 chunk 的角色是标量键（table 预设产出的整表块均为单表）——
            # 此前只数多表 chunk 的 table_units 清单，单表 chunk 角色从不进计数
            if tags.get("unit_type") == "table":
                role = str(tags.get("table_role") or "unclassified")
                table_roles[role] = table_roles.get(role, 0) + 1
        for unit in tags.get("table_units") or []:
            if not isinstance(unit, dict):
                continue
            code_unit = str(unit.get("unit_no") or "").strip()
            if not code_unit:
                continue
            units.append(
                {
                    "chunk_id": chunk.chunk_id,
                    "chunk_index": chunk.chunk_index,
                    "doc_code": code,
                    "unit_no": code_unit,
                    "unit_type": str(unit.get("unit_type") or "table"),
                    "parent_unit": unit.get("parent_unit"),
                    "title": unit.get("title") or "",
                    "table_role": unit.get("table_role"),
                }
            )
            role = str(unit.get("table_role") or "unclassified")
            table_roles[role] = table_roles.get(role, 0) + 1

    codes = sorted(doc_codes)
    indicators: list[dict[str, Any]] = []
    extract_tables: list[dict[str, Any]] = []
    if codes:
        placeholders = ", ".join(f":code_{i}" for i in range(len(codes)))
        params = {f"code_{i}": code for i, code in enumerate(codes)}
        rows = (
            await session.execute(
                sql_text(
                    f"""
                     SELECT id, doc_code, unit_no, pollutant, metric, limit_value, unit,
                            condition, category, period, source, verified_at, verified_by,
                            review_state, conflict_state
                      FROM standard_indicators
                     WHERE doc_code IN ({placeholders})
                       AND COALESCE(review_state, 'active') <> 'discarded'
                       AND COALESCE(conflict_state, 'none') <> 'unresolved'
                     ORDER BY unit_no, pollutant, metric
                    """
                ),
                params,
            )
        ).mappings()
        for row in rows:
            item = dict(row)
            item["verified_at"] = format_utc_datetime(item.get("verified_at"))
            item["layer"] = _layer_of(
                item.get("source") or "",
                item.get("verified_at"),
                item.get("review_state") or "active",
                item.get("conflict_state") or "none",
            )
            indicators.append(item)

        extract_rows = (
            await session.execute(
                sql_text(
                    f"""
                    SELECT DISTINCT ON (t.unit_no)
                           t.run_id, t.unit_no, t.title, t.table_role, t.row_count,
                           t.indicator_count, t.confidence, t.status,
                           t.error_message, t.created_at, t.updated_at
                      FROM regulation_extract_tables t
                      JOIN regulation_enrich_runs r ON r.run_id = t.run_id
                     WHERE r.kb_id = :kb_id AND r.file_id = :file_id
                  ORDER BY t.unit_no, t.updated_at DESC, t.id DESC
                    """,
                ),
                {"kb_id": kb_id, "file_id": file_id},
            )
        ).mappings()
        seen_runs: set[str] = set()
        for row in extract_rows:
            item = dict(row)
            item["created_at"] = format_utc_datetime(item.get("created_at"))
            item["updated_at"] = format_utc_datetime(item.get("updated_at"))
            extract_tables.append(item)
            seen_runs.add(item["run_id"])

    run_items = []
    latest_result = None
    for run in runs:
        raw_result = run.get("result")
        run_items.append(
            {
                "run_id": run["run_id"],
                "status": run["status"],
                "started_by": run["started_by"],
                "started_at": run["started_at"].isoformat() if run["started_at"] else None,
                "finished_at": run["finished_at"].isoformat() if run["finished_at"] else None,
                "error_message": run["error_message"],
                "result": raw_result,
            }
        )
        if latest_result is None:
            latest_result = raw_result

    return {
        "file": {
            "file_id": file.file_id,
            "kb_id": file.kb_id,
            "filename": file.filename,
            "file_type": file.file_type,
            "status": file.status,
            "chunk_count": int(file.chunk_count or 0),
            "updated_at": file.updated_at.isoformat() if file.updated_at else None,
        },
        "doc_codes": codes,
        "units": units,
        "table_roles": table_roles,
        "extract_tables": extract_tables,
        "indicators": indicators,
        "runs": run_items,
        "latest_run": run_items[0] if run_items else None,
        "latest_result": latest_result,
    }


async def enrich_regulation_file(
    kb_id: str,
    file_id: str,
    doc_code: str,
    doc_name: str,
    doc_type: str,
) -> dict[str, Any]:
    """对已入库的规范文档文件执行富化（幂等，可重跑）。

    Args:
        kb_id/file_id: 知识库与文件标识（上游已入库）
        doc_code: 文档编号，如 "GB 3095-2012"
        doc_name: 文档名称
        doc_type: LEGAL_TYPE_MAP 的 9 类之一
    """
    await ensure_schema()

    # 1+2. 读取 chunks 并解析结构单元 → 回填 tags（同一会话内完成写回）。
    # 含闭合 HTML 表格的 chunk 一律按 <table> 边界拆成独立表格单元（大 chunk 埋多表时不再只认开头一表）；
    # 纯文本/markdown 表格 chunk 仍走 parse_chunk_unit 老路。
    units: list[dict] = []
    table_chunks: list[tuple[str, str, str, str]] = []  # (chunk_id, unit_no, title, content)
    multi_table_chunk_ids: set[str] = set()  # 埋多张表的 chunk：tags 走 table_units 清单，不写标量
    async with pg_manager.get_async_session_context() as session:
        # 冲突守护（检测点唯一）：expert 手工行在场时整个 enrich 直接拒绝，防静默冲掉专家成果
        expert_rows = (
            await session.execute(
                sql_text("SELECT count(*) FROM standard_indicators WHERE doc_code = :code AND source = 'expert'"),
                {"code": doc_code},
            )
        ).scalar_one()
        if expert_rows:
            raise StandardConflictError(f"{doc_code} 检测到手工行，拒绝覆盖，请先删除或迁移手工行")
        protected_rows = await _load_protected_enrich_rows(session, doc_code)

        result = await session.execute(
            select(KnowledgeChunk)
            .where(KnowledgeChunk.kb_id == kb_id, KnowledgeChunk.file_id == file_id)
            .order_by(KnowledgeChunk.chunk_index)
        )
        chunks = result.scalars().all()
        if not chunks:
            return {"error": "该文件无 chunks，请先完成知识库索引"}

        for chunk in chunks:
            unit = parse_chunk_unit(chunk.content, doc_type)
            table_units = split_table_units(chunk.content or "")
            if table_units:
                head_unit = unit if unit and unit["unit_type"] != "table" else None
                chunk.tags = {
                    **(chunk.tags or {}),  # 保留入库期预置的既有键，富化键以本次为准
                    "doc_code": doc_code,
                    "doc_type": doc_type,
                    **(head_unit or {}),
                }
                if head_unit:
                    units.append({**head_unit, "chunk_id": chunk.chunk_id})
                for tu in table_units:
                    units.append(
                        {
                            "unit_no": tu["unit_no"],
                            "unit_type": "table",
                            "parent_unit": None,
                            "title": tu["title"],
                            "chunk_id": chunk.chunk_id,
                        }
                    )
                    table_chunks.append((chunk.chunk_id, tu["unit_no"], tu["title"], tu["table_content"]))
                if len(table_units) >= 2:
                    multi_table_chunk_ids.add(chunk.chunk_id)
                elif not head_unit:
                    # 单表 chunk：tags 标量形态与现状一致（向后兼容）
                    tu = table_units[0]
                    chunk.tags.update(unit_no=tu["unit_no"], unit_type="table", parent_unit=None, title=tu["title"])
                continue

            if unit and unit["unit_type"] == "table" and "<table" in (chunk.content or ""):
                # 表格被分块器拦腰切（无闭合 </table>）：整段丢弃不识别，宁可漏不可错
                logger.debug(f"规范富化: chunk {chunk.chunk_id} 含未闭合表格残段，丢弃不识别")
                continue

            if not unit:
                continue
            chunk.tags = {
                **(chunk.tags or {}),
                "doc_code": doc_code,
                "doc_type": doc_type,
                **unit,
            }
            units.append({**unit, "chunk_id": chunk.chunk_id})
            if unit["unit_type"] == "table":
                table_chunks.append((chunk.chunk_id, unit["unit_no"], unit["title"], chunk.content))

    logger.info(f"规范富化: {doc_code} 解析出 {len(units)} 个结构单元, {len(table_chunks)} 张表")

    # 3. 表格打标分流：快路径标题规则 → 慢路径 LLM（判别失败/拿不准 → other，宁可漏抽不可错抽）。
    # limit → 指标抽取；method → 因子→方法名→标准号映射入 tags（本期不建新表）；其余仅打标建图。
    # 多表 chunk 的角色/映射逐单元写 tags["table_units"] 清单；单表 chunk 保持标量键（向后兼容）。
    role_classifier = TableRoleClassifier()
    role_counts = dict.fromkeys(_ALL_ROLES, 0)
    tag_updates: dict[str, dict[str, Any]] = {}  # 单表 chunk_id -> 追加 tags（所有表格都带 table_role）
    unit_tags_by_chunk: dict[str, list[dict[str, Any]]] = {}  # 多表 chunk_id -> table_units 清单
    all_indicators: list[dict] = []
    all_taxonomy_rows: list[dict] = []
    role_memo: dict[str, str] = {}  # unit_no -> role；续表（表N（续））按主表序号继承角色，不重复走 LLM
    last_known_role = None  # 无编号表（表?）继承前一张已判别表的角色（同一文档内的续片）
    table_executions: list[dict[str, Any]] = []
    for chunk_id, unit_no, title, content in table_chunks:
        role = classify_table_role_by_title(title)
        if role is None and unit_no:
            base = _CONTINUATION_RE.sub("", unit_no).strip()
            if base != unit_no:
                role = role_memo.get(base)
        if role is None and unit_no.endswith("?") and last_known_role:
            role = last_known_role  # 表? 为前表的无标题续片
        if role is None:
            role = await role_classifier.classify(doc_code, unit_no, title, content)
        if role != "other":
            last_known_role = role
        role_memo[unit_no] = role
        role_counts[role] += 1
        unit_tag: dict[str, Any] = {"table_role": role}
        execution = {
            "chunk_id": chunk_id,
            "unit_no": unit_no,
            "title": title,
            "table_role": role,
            "status": "skipped",
            "row_count": 0,
            "indicator_count": 0,
            "confidence": None,
            "raw_table": {"content": content},
        }
        if role == "limit":
            rows = await indicator_extractor.extract_indicators(doc_code, unit_no, content)
            for r in rows:
                r["unit_no"] = unit_no
                r["chunk_id"] = chunk_id
            all_indicators.extend(rows)
            execution.update(status="success", row_count=len(rows), indicator_count=len(rows))
        elif role == "taxonomy":
            tax_rows = extract_taxonomy_rows(content)
            for r in tax_rows:
                r["unit_no"] = unit_no
                r["chunk_id"] = chunk_id
            all_taxonomy_rows.extend(tax_rows)
            execution.update(status="success", row_count=len(tax_rows), indicator_count=len(tax_rows))
        elif role == "method":
            unit_tag["method_map"] = await indicator_extractor.extract_method_mappings(doc_code, unit_no, content)
            execution.update(status="success", indicator_count=len(unit_tag["method_map"] or {}))
        table_executions.append(execution)
        if chunk_id in multi_table_chunk_ids:
            unit_tag.update(unit_no=unit_no, title=title)
            unit_tags_by_chunk.setdefault(chunk_id, []).append(unit_tag)
        else:
            tag_updates[chunk_id] = unit_tag

    # 3.5 表格打标回写 chunk tags（含不抽取的 criteria/param/other 表）。
    # tags 先提交、指标事务在后属有意顺序：两段间中断只留下短暂不一致，幂等重跑可治愈。
    if tag_updates or unit_tags_by_chunk:
        async with pg_manager.get_async_session_context() as session:
            result = await session.execute(
                select(KnowledgeChunk).where(KnowledgeChunk.chunk_id.in_([*tag_updates, *unit_tags_by_chunk]))
            )
            for chunk in result.scalars().all():
                updates = tag_updates.get(chunk.chunk_id, {})
                if chunk.chunk_id in unit_tags_by_chunk:
                    updates = {**updates, "table_units": unit_tags_by_chunk[chunk.chunk_id]}
                chunk.tags = {**(chunk.tags or {}), **updates}

    if all_indicators:
        async with pg_manager.get_async_session_context() as session:
            # 幂等：先删该文档旧指标再插入
            await session.execute(
                sql_text(ENRICH_DELETE_SQL),
                {"code": doc_code},
            )
            for ind in all_indicators:
                if _indicator_replacement_key({**ind, "doc_code": doc_code}) in protected_rows:
                    continue
                await session.execute(
                    sql_text(
                        "INSERT INTO standard_indicators "
                        "(id, doc_code, doc_name, unit_no, chunk_id, pollutant, metric, limit_value,"
                        " unit, condition, category, period) "
                        "VALUES (:id, :code, :doc_name, :uno, :cid, :p, :m, :v, :u, :c, :cat, :prd)"
                    ),
                    {
                        "id": uuid.uuid4().hex[:32],
                        "code": doc_code,
                        "doc_name": doc_name,
                        "uno": ind.get("unit_no"),
                        "cid": ind.get("chunk_id"),
                        "p": ind["pollutant"],
                        "m": ind["metric"],
                        "v": ind["limit_value"],
                        "u": ind.get("unit", ""),
                        "c": ind.get("condition", ""),
                        "cat": ind.get("category", ""),
                        "prd": ind.get("period", ""),
                    },
                )

    if all_taxonomy_rows:
        async with pg_manager.get_async_session_context() as session:
            # 幂等：按 (doc_code, code) upsert，续表/重跑覆盖不重复
            for r in all_taxonomy_rows:
                await session.execute(
                    sql_text(
                        "INSERT INTO eia_taxonomy_rows "
                        "(id, doc_code, unit_no, chunk_id, code, name, meaning, parent_code) "
                        "VALUES (:id, :doc, :uno, :cid, :code, :name, :meaning, :pcode) "
                        "ON CONFLICT (doc_code, code) DO UPDATE SET "
                        "name = EXCLUDED.name, meaning = EXCLUDED.meaning, "
                        "unit_no = EXCLUDED.unit_no, chunk_id = EXCLUDED.chunk_id, "
                        "parent_code = EXCLUDED.parent_code"
                    ),
                    {
                        "id": row_id(doc_code, r["code"]),
                        "doc": doc_code,
                        "uno": r.get("unit_no"),
                        "cid": r.get("chunk_id"),
                        "code": r["code"],
                        "name": r.get("name") or "",
                        "meaning": r.get("meaning") or "",
                        "pcode": r.get("parent_code") or "",
                    },
                )

    # 4. 确定性建图
    writer = RegulationGraphWriter()
    try:
        graph_stats = writer.write_document_graph(doc_code, doc_name, doc_type, units, all_indicators)
    finally:
        writer.close()

    return {
        "doc_code": doc_code,
        "units": len(units),
        "tables": len(table_chunks),
        "indicators": len(all_indicators),
        "taxonomy_rows": len(all_taxonomy_rows),
        "table_roles": role_counts,
        "graph": graph_stats,
        "table_executions": table_executions,
    }


def _layer_of(
    source: str,
    verified_at: Any,
    review_state: str = "active",
    conflict_state: str = "none",
) -> str:
    """行级分层：expert 权威 / verified 行 reviewed / enrich 裸候选 / discarded / conflict。"""
    if source == "expert":
        return "authority"
    if source == "pdf_direct":
        return "reviewed" if verified_at else "candidate"
    if review_state == "discarded":
        return "discarded"
    if conflict_state == "unresolved":
        return "conflict"
    return "reviewed" if verified_at else "candidate"


def _anchor_maps(doc: dict[str, Any]) -> tuple[dict[str, str], dict[str, bool]]:
    """standards_index.json 锚点：{code: tier} + {table_key: needs_verification}。"""
    tier_by_code = {s["code"]: s.get("tier") for s in doc.get("standards", []) if s.get("code")}
    tables = doc.get("limit_tables", {})
    # isinstance 守卫承重：实库 limit_tables 含字符串项 _comment，无守卫实测崩溃
    nv_by_ref = {k: bool(t.get("needs_verification")) for k, t in tables.items() if isinstance(t, dict)}
    return tier_by_code, nv_by_ref


async def query_indicators(doc_code: str | None = None, pollutant: str | None = None) -> list[dict]:
    """精确查询指标（分层：authority > reviewed > candidate；供 API 与 writer 工具使用）"""
    await ensure_schema()
    conditions = [
        "COALESCE(review_state, 'active') <> 'discarded'",
        "COALESCE(conflict_state, 'none') <> 'unresolved'",
    ]
    params = {}
    if doc_code:
        conditions.append("doc_code = :code")
        params["code"] = doc_code
    if pollutant:
        conditions.append("pollutant = :p")
        params["p"] = pollutant
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(
            sql_text(
                f"SELECT doc_code, doc_name, unit_no, pollutant, metric, limit_value, "
                f"unit, condition, category, period, verified_at, verified_by, source, review_state, conflict_state, "
                f"table_key FROM standard_indicators {where} "
                f"ORDER BY CASE WHEN source = 'expert' THEN 0 ELSE 1 END, doc_code, unit_no"
            ),
            params,
        )
        rows = [dict(r._mapping) for r in result.all()]
    doc = json.loads((_SKILL_ROOT / "references" / "standards_index.json").read_text(encoding="utf-8"))
    tier_by_code, nv_by_ref = _anchor_maps(doc)
    for r in rows:  # TIMESTAMPTZ → ISO 串 + 派生分层/锚点标注
        r["verified_at"] = format_utc_datetime(r["verified_at"])
        r["layer"] = _layer_of(
            r["source"],
            r["verified_at"],
            r.get("review_state") or "active",
            r.get("conflict_state") or "none",
        )
        r["tier"] = tier_by_code.get(r["doc_code"])
        r["table_nv"] = nv_by_ref.get(r["table_key"]) if r["table_key"] else None
    return rows


async def set_unit_verification(doc_code: str, unit_no: str, verified: bool, username: str) -> int:
    """核验/撤销核验指定表单元（doc_code+unit_no）的全部指标行，返回受影响行数。

    discarded 与 unresolved conflict 行不参与单元核验；重跑保护行仍由行级治理矩阵约束。
    """
    await ensure_schema()
    if verified:
        sql = (
            "UPDATE standard_indicators SET verified_at = now(), verified_by = :verified_by "
            "WHERE doc_code = :code AND unit_no = :uno "
            "AND COALESCE(review_state, 'active') <> 'discarded' "
            "AND COALESCE(conflict_state, 'none') <> 'unresolved'"
        )
        params: dict[str, Any] = {"verified_by": username, "code": doc_code, "uno": unit_no}
    else:
        sql = (
            "UPDATE standard_indicators SET verified_at = NULL, verified_by = NULL "
            "WHERE doc_code = :code AND unit_no = :uno "
            "AND COALESCE(review_state, 'active') <> 'discarded' "
            "AND COALESCE(conflict_state, 'none') <> 'unresolved'"
        )
        params = {"code": doc_code, "uno": unit_no}
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(sql_text(sql), params)
        return result.rowcount


async def replace_regulation_extract_tables(
    *,
    run_id: str,
    kb_id: str,
    file_id: str,
    executions: list[dict[str, Any]],
) -> dict[str, int]:
    """按 run 幂等替换表格级执行状态，并写回 run 的 partial_summary。"""
    await ensure_schema()
    allowed = {"success", "failed", "skipped", "conflict"}
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, execution in enumerate(executions, 1):
        if not isinstance(execution, dict):
            raise ValueError(f"第 {index} 个表格执行结果须为对象")
        unit_no = str(execution.get("unit_no") or "").strip()
        status = str(execution.get("status") or "").strip()
        if not unit_no:
            raise ValueError(f"第 {index} 个表格执行结果缺少 unit_no")
        if unit_no in seen:
            raise ValueError(f"同一 run 内 unit_no 重复: {unit_no}")
        if status not in allowed:
            raise ValueError(f"不支持的表格状态: {status}")
        seen.add(unit_no)
        normalized.append({**execution, "unit_no": unit_no, "status": status})

    async with pg_manager.get_async_session_context() as session:
        run = (
            await session.execute(
                sql_text("SELECT kb_id, file_id FROM regulation_enrich_runs WHERE run_id = :run_id"),
                {"run_id": str(run_id)},
            )
        ).mappings().first()
        if run is None:
            raise ValueError(f"加工运行不存在: {run_id}")
        resolved_kb_id = str(run["kb_id"])
        resolved_file_id = str(run["file_id"])
        await session.execute(
            sql_text("DELETE FROM regulation_extract_tables WHERE run_id = :run_id"),
            {"run_id": run_id},
        )
        for execution in normalized:
            raw_table = execution.get("raw_table")
            confidence = execution.get("confidence")
            await session.execute(
                sql_text(
                    """
                    INSERT INTO regulation_extract_tables
                        (run_id, kb_id, file_id, chunk_id, unit_no, title, table_role,
                         row_count, indicator_count, confidence, status, error_message, raw_table)
                    VALUES
                        (:run_id, :kb_id, :file_id, :chunk_id, :unit_no, :title, :table_role,
                         :row_count, :indicator_count, :confidence, :status, :error_message,
                         CAST(:raw_table AS JSONB))
                    """
                ),
                {
                    "run_id": run_id,
                    "kb_id": resolved_kb_id,
                    "file_id": resolved_file_id,
                    "chunk_id": execution.get("chunk_id"),
                    "unit_no": execution["unit_no"],
                    "title": execution.get("title") or "",
                    "table_role": str(execution.get("table_role") or "other"),
                    "row_count": int(execution.get("row_count") or 0),
                    "indicator_count": int(execution.get("indicator_count") or 0),
                    "confidence": confidence,
                    "status": execution["status"],
                    "error_message": execution.get("error_message"),
                    "raw_table": json.dumps(raw_table, ensure_ascii=False) if raw_table is not None else None,
                },
            )

        summary = Counter(execution["status"] for execution in normalized)
        partial_summary = {
            "success": summary["success"],
            "failed": summary["failed"],
            "skipped": summary["skipped"],
            "conflict": summary["conflict"],
        }
        await session.execute(
            sql_text(
                """
                UPDATE regulation_enrich_runs
                   SET processed_tables = :processed_tables,
                       total_tables = :total_tables,
                       partial_summary = CAST(:partial_summary AS JSONB),
                       updated_at = now()
                 WHERE run_id = :run_id
                """
            ),
            {
                "processed_tables": partial_summary["success"],
                "total_tables": len(normalized),
                "partial_summary": json.dumps(partial_summary, ensure_ascii=False),
                "run_id": run_id,
            },
        )
        await session.commit()
    return partial_summary


async def retry_regulation_extract_table(
    *,
    run_id: str,
    unit_no: str,
    operator: str,
) -> dict[str, Any]:
    """重试 failed/skipped 表格；只替换该表 enrich 行，expert 行保持不受影响。"""
    await ensure_schema()
    normalized_unit_no = str(unit_no or "").strip()
    if not normalized_unit_no:
        raise ValueError("unit_no 不能为空")

    async with pg_manager.get_async_session_context() as session:
        current = (
            await session.execute(
                sql_text(
                    """
                    SELECT t.id, t.chunk_id, t.unit_no, t.title, t.table_role,
                           t.status, t.raw_table, r.kb_id, r.file_id,
                           r.doc_code, r.doc_name, r.doc_type, r.status AS run_status
                      FROM regulation_extract_tables t
                      JOIN regulation_enrich_runs r ON r.run_id = t.run_id
                     WHERE t.run_id = :run_id AND t.unit_no = :unit_no
                       AND r.status IN ('success', 'partial', 'failed', 'conflict')
                     FOR UPDATE OF t
                    """
                ),
                {"run_id": run_id, "unit_no": normalized_unit_no},
            )
        ).mappings().first()
    if current is None:
        raise ValueError("可重试的表格不存在，或所属 run 正在处理/已取消")
    if current["status"] not in {"failed", "skipped"}:
        raise ValueError("仅 failed/skipped 表格可重试")

    raw_table = current.get("raw_table") or {}
    content = str(raw_table.get("content") or "")
    chunk_id = current.get("chunk_id")
    if not content and chunk_id:
        async with pg_manager.get_async_session_context() as session:
            content = (
                await session.execute(
                    sql_text("SELECT content FROM knowledge_chunks WHERE chunk_id = :chunk_id"),
                    {"chunk_id": chunk_id},
                )
            ).scalar_one_or_none() or ""

    role_classifier = TableRoleClassifier()
    role = await role_classifier.classify(
        current["doc_code"], current["unit_no"], current.get("title") or "", content
    )
    indicator_rows: list[dict[str, Any]] = []
    taxonomy_rows: list[dict[str, Any]] = []
    method_map: dict[str, Any] | None = None
    error_message = None
    status = "success"
    indicator_count = 0
    try:
        if role == "limit":
            indicator_rows = await indicator_extractor.extract_indicators(
                current["doc_code"], current["unit_no"], content
            )
            for row in indicator_rows:
                row["unit_no"] = current["unit_no"]
                row["chunk_id"] = chunk_id
            indicator_count = len(indicator_rows)
        elif role == "taxonomy":
            taxonomy_rows = extract_taxonomy_rows(content)
            indicator_count = len(taxonomy_rows)
        elif role == "method":
            method_map = await indicator_extractor.extract_method_mappings(
                current["doc_code"], current["unit_no"], content
            )
        else:
            status = "skipped"
    except Exception as exc:
        status = "failed"
        error_message = str(exc)

    expected_status = current["status"]
    async with pg_manager.get_async_session_context() as session:
        row_result = await session.execute(
            sql_text(
                """
                UPDATE regulation_extract_tables
                   SET table_role = :table_role,
                       row_count = :row_count,
                       indicator_count = :indicator_count,
                       status = :status,
                       error_message = :error_message,
                       updated_at = now()
                 WHERE run_id = :run_id
                   AND unit_no = :unit_no
                   AND status = :expected_status
                """
            ),
            {
                "table_role": role,
                "row_count": len(content.splitlines()),
                "indicator_count": indicator_count,
                "status": status,
                "error_message": error_message,
                "run_id": run_id,
                "unit_no": normalized_unit_no,
                "expected_status": expected_status,
            },
        )
        if row_result.rowcount == 0:
            raise EnrichRunStateError("表格状态已被其他操作更新")

        if role == "limit":
            await session.execute(
                sql_text(
                    """
                    DELETE FROM standard_indicators
                     WHERE doc_code = :code AND unit_no = :uno AND source = 'enrich'
                       AND COALESCE(review_state, 'active') = 'active'
                       AND COALESCE(conflict_state, 'none') <> 'unresolved'
                    """
                ),
                {"code": current["doc_code"], "uno": current["unit_no"]},
            )
            protected_rows = await _load_protected_enrich_rows(session, current["doc_code"], current["unit_no"])
            for row in indicator_rows:
                if _indicator_replacement_key({**row, "chunk_id": chunk_id, "unit_no": current["unit_no"]}) in protected_rows:
                    continue
                row["unit_no"] = current["unit_no"]
                row["chunk_id"] = chunk_id
                await session.execute(
                    sql_text(
                        """
                        INSERT INTO standard_indicators
                            (id, doc_code, doc_name, unit_no, chunk_id, pollutant, metric,
                             limit_value, unit, condition, category, period)
                        VALUES
                            (:id, :code, :doc_name, :uno, :cid, :p, :m, :v, :u, :c, :cat, :prd)
                        """
                    ),
                    {
                        "id": uuid.uuid4().hex[:32],
                        "code": current["doc_code"],
                        "doc_name": current["doc_name"],
                        "uno": current["unit_no"],
                        "cid": chunk_id,
                        "p": row["pollutant"],
                        "m": row["metric"],
                        "v": row["limit_value"],
                        "u": row["unit"],
                        "c": row["condition"],
                        "cat": row["category"],
                        "prd": row["period"],
                    },
                )
        elif role == "taxonomy":
            await session.execute(
                sql_text(
                    "DELETE FROM eia_taxonomy_rows WHERE doc_code = :code AND unit_no = :uno"
                ),
                {"code": current["doc_code"], "uno": current["unit_no"]},
            )
            for row in taxonomy_rows:
                row["unit_no"] = current["unit_no"]
                row["chunk_id"] = chunk_id
                await session.execute(
                    sql_text(
                        """
                        INSERT INTO eia_taxonomy_rows
                            (id, doc_code, unit_no, chunk_id, code, name, meaning, parent_code)
                        VALUES
                            (:id, :doc, :uno, :cid, :code, :name, :meaning, :pcode)
                        ON CONFLICT (doc_code, code) DO UPDATE SET
                            name = EXCLUDED.name, meaning = EXCLUDED.meaning,
                            unit_no = EXCLUDED.unit_no, chunk_id = EXCLUDED.chunk_id,
                            parent_code = EXCLUDED.parent_code
                        """
                    ),
                    {
                        "id": row_id(current["doc_code"], row["code"]),
                        "doc": current["doc_code"],
                        "uno": current["unit_no"],
                        "cid": chunk_id,
                        "code": row["code"],
                        "name": row["name"],
                        "meaning": row["meaning"],
                        "pcode": row["parent_code"],
                    },
                )
        await session.commit()

    if role == "method" and method_map is not None and chunk_id:
        async with pg_manager.get_async_session_context() as session:
            chunk = (
                await session.execute(
                    select(KnowledgeChunk).where(KnowledgeChunk.chunk_id == chunk_id)
                )
            ).scalar_one_or_none()
            if chunk is not None:
                tags = dict(chunk.tags or {})
                table_units = tags.get("table_units")
                if isinstance(table_units, list):
                    for unit in table_units:
                        if isinstance(unit, dict) and str(unit.get("unit_no")) == current["unit_no"]:
                            unit["table_role"] = role
                            unit["method_map"] = method_map
                            break
                else:
                    tags["table_role"] = role
                    tags["method_map"] = method_map
                chunk.tags = tags
                await session.commit()

    async with pg_manager.get_async_session_context() as session:
        statuses = (
            await session.execute(
                sql_text(
                    "SELECT status, count(*) AS count FROM regulation_extract_tables WHERE run_id = :run_id GROUP BY status"
                ),
                {"run_id": run_id},
            )
        ).all()
        summary = {status: int(count) for status, count in statuses}
        partial_summary = {
            "success": summary.get("success", 0),
            "failed": summary.get("failed", 0),
            "skipped": summary.get("skipped", 0),
            "conflict": summary.get("conflict", 0),
        }
        run_status = (
            "conflict" if partial_summary["conflict"]
            else "failed" if partial_summary["failed"]
            else "partial" if partial_summary["skipped"]
            else "success"
        )
        await session.execute(
            sql_text(
                """
                UPDATE regulation_enrich_runs
                   SET status = :status,
                       processed_tables = :processed_tables,
                       total_tables = :total_tables,
                       partial_summary = CAST(:partial_summary AS JSONB),
                       updated_at = now()
                 WHERE run_id = :run_id
                """
            ),
            {
                "status": run_status,
                "processed_tables": partial_summary["success"],
                "total_tables": sum(partial_summary.values()),
                "partial_summary": json.dumps(partial_summary, ensure_ascii=False),
                "run_id": run_id,
            },
        )
        await session.commit()

    return {
        "run_id": run_id,
        "unit_no": normalized_unit_no,
        "table_role": role,
        "status": status,
        "run_status": run_status,
        "indicator_count": indicator_count,
        "retried_by": operator,
    }


async def distinct_doc_codes() -> list[str]:
    """全部去重 doc_code（缺源候选差集与手工查重的归一化比对面）。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(sql_text("SELECT DISTINCT doc_code FROM standard_indicators"))
        return [r[0] for r in result.all()]


_REVIEWABLE_FIELDS = (
    "pollutant",
    "metric",
    "limit_value",
    "unit",
    "condition",
    "category",
    "period",
)
_REVIEW_ACTIONS = {"confirm", "modify", "discard", "resolve_conflict"}
_REVIEW_TEXT_FIELDS = {"pollutant", "metric", "unit", "condition", "category", "period"}


async def review_standard_indicator(
    *,
    indicator_id: str,
    action: str,
    operator: str,
    updates: dict[str, Any] | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """行级治理候选指标；审计表保留修改前/后值，丢弃行保留原始审计。"""
    await ensure_schema()
    if action not in _REVIEW_ACTIONS:
        raise ValueError(f"不支持的行级治理动作: {action}")
    updates = updates or {}
    if not isinstance(updates, dict):
        raise ValueError("updates 必须是对象")
    unknown = set(updates) - set(_REVIEWABLE_FIELDS)
    if unknown:
        raise ValueError(f"不允许修改字段: {', '.join(sorted(unknown))}")
    if action in {"modify", "resolve_conflict"} and not updates:
        raise ValueError(f"{action} 必须提供修改值")
    if note is not None and not isinstance(note, str):
        raise ValueError("note 必须是字符串")

    async with pg_manager.get_async_session_context() as session:
        row = (
            await session.execute(
                sql_text(
                    """
                    SELECT id, doc_code, doc_name, unit_no, chunk_id, pollutant, metric,
                           limit_value, unit, condition, category, period, source,
                           verified_at, verified_by, review_state, review_note,
                           discarded_at, discarded_by, conflict_state, conflict_values
                      FROM standard_indicators
                     WHERE id = :id
                     FOR UPDATE
                    """
                ),
                {"id": indicator_id},
            )
        ).mappings().first()
        if row is None:
            raise ValueError(f"指标行不存在: {indicator_id}")

        before = {
            key: row.get(key)
            for key in ("pollutant", "metric", "limit_value", "unit", "condition", "category", "period")
        }
        source = str(row["source"] or "enrich")
        if source == "expert":
            raise ValueError("expert 行已是 authority，不可通过候选治理修改")
        current_review_state = str(row.get("review_state") or "active")
        current_conflict_state = str(row.get("conflict_state") or "none")
        if current_review_state == "discarded":
            raise ValueError("已丢弃候选不可再次治理；如需恢复请使用显式恢复动作")
        if current_review_state in {"confirmed", "modified"}:
            raise ValueError("已核验行不可再次候选治理")
        if action in {"confirm", "modify"} and current_conflict_state == "unresolved":
            raise ValueError("冲突未裁决前不可确认或普通修改")
        if action == "resolve_conflict" and current_conflict_state != "unresolved":
            raise ValueError("仅 unresolved conflict 可冲突裁决")

        after = {**before}
        if action in {"modify", "resolve_conflict"}:
            for key, value in updates.items():
                if key == "limit_value":
                    if isinstance(value, bool) or not isinstance(value, (int, float)):
                        raise ValueError("限值必须是有限数字")
                    numeric_value = float(value)
                    if not math.isfinite(numeric_value) or numeric_value < 0:
                        raise ValueError("限值必须是不小于 0 的有限数字")
                    after[key] = numeric_value
                elif not isinstance(value, str):
                    field_label = {
                        "pollutant": "污染物",
                        "metric": "计量口径",
                        "limit_value": "限值",
                        "unit": "单位",
                        "condition": "条件",
                        "category": "类别",
                        "period": "周期",
                    }[key]
                    raise ValueError(f"{field_label}必须是字符串")
                else:
                    after[key] = value.strip()
            if not str(after.get("pollutant") or "").strip():
                raise ValueError("pollutant 不能为空")
            if not str(after.get("metric") or "").strip():
                raise ValueError("metric 不能为空")
            if after.get("limit_value") is None:
                raise ValueError("limit_value 不能为空")

        review_state = {
            "confirm": "confirmed",
            "modify": "modified",
            "discard": "discarded",
            "resolve_conflict": "modified",
        }[action]
        conflict_state = (
            "resolved"
            if action in {"resolve_conflict", "discard"} and current_conflict_state == "unresolved"
            else current_conflict_state
        )
        verified = action in {"confirm", "modify", "resolve_conflict"}
        after_values = {
            **after,
            "review_state": review_state,
            "conflict_state": conflict_state,
            "verified": verified,
        }

        await session.execute(
            sql_text(
                """
                UPDATE standard_indicators
                   SET pollutant = :pollutant,
                       metric = :metric,
                       limit_value = :limit_value,
                       unit = :unit,
                       condition = :condition,
                       category = :category,
                       period = :period,
                       review_state = :review_state,
                       review_note = :review_note,
                       discarded_at = :discarded_at,
                       discarded_by = :discarded_by,
                       conflict_state = :conflict_state,
                       verified_at = :verified_at,
                       verified_by = :verified_by,
                       updated_at = now()
                 WHERE id = :id
                """
            ),
            {
                **after,
                "review_state": review_state,
                "review_note": note,
                "discarded_at": datetime.now(UTC) if action == "discard" else None,
                "discarded_by": operator if action == "discard" else None,
                "conflict_state": conflict_state,
                "verified_at": datetime.now(UTC) if verified else None,
                "verified_by": operator if verified else None,
                "id": indicator_id,
            },
        )
        await session.execute(
            sql_text(
                """
                INSERT INTO standard_indicator_reviews
                    (indicator_id, action, before_values, after_values, note, operator)
                VALUES
                    (:indicator_id, :action, CAST(:before_values AS JSONB),
                     CAST(:after_values AS JSONB), :note, :operator)
                """
            ),
            {
                "indicator_id": indicator_id,
                "action": action,
                "before_values": json.dumps(before, ensure_ascii=False, default=str),
                "after_values": json.dumps(after_values, ensure_ascii=False, default=str),
                "note": note,
                "operator": operator,
            },
        )
        await session.commit()

    return {
        "id": indicator_id,
        "review_state": review_state,
        "layer": _layer_of(source, datetime.now(UTC) if verified else None, review_state, conflict_state),
        "conflict_state": conflict_state,
        "after_values": after_values,
    }


def _validated_manual_rows(rows: list[Any]) -> list[dict[str, Any]]:
    """手工行校验 + limit_value 数值归一（沿用指标抽取同款口径，保证 NUMERIC 列类型安全）。"""
    if len(rows) > _MANUAL_MAX_ROWS:
        raise ValueError(f"限值行数超上限 {_MANUAL_MAX_ROWS}（当前 {len(rows)}）")
    out: list[dict[str, Any]] = []
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            raise ValueError(f"第 {i} 行须为对象")
        pollutant = str(r.get("pollutant") or "").strip()
        if not pollutant:
            raise ValueError(f"第 {i} 行 pollutant 必填")
        value = indicator_extractor.normalize_limit_value(r.get("limit_value"))
        if value is None:
            raise ValueError(f"第 {i} 行 limit_value 无法解析为数值: {r.get('limit_value')!r}")
        out.append(
            {
                "pollutant": pollutant,
                "metric": str(r.get("metric") or ""),
                "limit_value": value,
                "unit": str(r.get("unit") or ""),
                "condition": str(r.get("condition") or ""),
                "category": str(r.get("category") or ""),
                "period": str(r.get("period") or ""),
            }
        )
    return out


async def _insert_manual_rows(
    session: Any, doc_code: str, doc_name: str | None, rows: list[dict[str, Any]], username: str
) -> None:
    """手工行落库：born-verified（保存即核验生效），unit_no 固定「手录」，source='expert'。"""
    for r in rows:
        await session.execute(
            sql_text(
                "INSERT INTO standard_indicators "
                "(id, doc_code, doc_name, unit_no, chunk_id, pollutant, metric, limit_value,"
                " unit, condition, category, period, verified_at, verified_by, source) "
                "VALUES (:id, :code, :doc_name, :uno, NULL, :p, :m, :v, :u, :c, :cat, :prd,"
                " now(), :verified_by, 'expert')"
            ),
            {
                "id": uuid.uuid4().hex[:32],
                "code": doc_code,
                "doc_name": doc_name,
                "uno": _MANUAL_UNIT_NO,
                "p": r["pollutant"],
                "m": r["metric"],
                "v": r["limit_value"],
                "u": r["unit"],
                "c": r["condition"],
                "cat": r["category"],
                "prd": r["period"],
                "verified_by": username,
            },
        )


async def create_manual_standard(doc_code: str, doc_name: str | None, rows: list[dict[str, Any]], username: str) -> int:
    """专家手工新建标准：doc_code 归一化查重（任何既有行都拒绝），行 born-verified 入权威表。

    返回插入行数；doc_code 已存在 → StandardConflictError，行校验失败 → ValueError。
    """
    await ensure_schema()
    doc_code = doc_code.strip()
    rows = _validated_manual_rows(rows)
    covered = {norm_code(c) for c in await distinct_doc_codes()}
    if norm_code(doc_code) in covered:
        raise StandardConflictError(f"doc_code 已存在指标行，拒绝重复创建: {doc_code}")
    async with pg_manager.get_async_session_context() as session:
        await _insert_manual_rows(session, doc_code, doc_name, rows, username)
    return len(rows)


async def replace_manual_standard(
    doc_code: str, doc_name: str | None, rows: list[dict[str, Any]], username: str
) -> int:
    """整标准替换手工行：事务内删该 doc_code 全部 expert 行再重插（重插行保持 born-verified）。

    目标 doc_code 无 expert 行（不存在或 enrich 行）→ StandardConflictError。
    """
    await ensure_schema()
    doc_code = doc_code.strip()
    rows = _validated_manual_rows(rows)
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(
            sql_text("DELETE FROM standard_indicators WHERE doc_code = :code AND source = 'expert'"),
            {"code": doc_code},
        )
        if result.rowcount == 0:
            raise StandardConflictError(f"doc_code 无手工行，拒绝替换: {doc_code}")
        await _insert_manual_rows(session, doc_code, doc_name, rows, username)
    return len(rows)


async def delete_manual_standard(doc_code: str) -> int:
    """删除该 doc_code 全部手工行；enrich 行拒删（无 expert 行 → StandardConflictError）。"""
    await ensure_schema()
    doc_code = doc_code.strip()
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(
            sql_text("DELETE FROM standard_indicators WHERE doc_code = :code AND source = 'expert'"),
            {"code": doc_code},
        )
        deleted = result.rowcount
    if deleted == 0:
        raise StandardConflictError(f"doc_code 无手工行，拒绝删除: {doc_code}")
    return deleted
