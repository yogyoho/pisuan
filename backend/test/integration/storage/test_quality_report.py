"""质量诊断报告聚合的真实 PostgreSQL 集成测试（KPI 分母、stale 阈值、冲突归组）。"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.extensions.regulation_library.quality_report_service import build_quality_report
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

# 固定主键段（9701/9801+），与同库其他用例的 91xx/93xx/94xx 段错开
_TABLE_ID_BASE = 9700
_INDICATOR_ID_BASE = 9800


async def _insert_report_fixture(kb_id: str, files: dict[str, str]) -> None:
    """构造一个 KB：成功/失败/未抽取文件、limit/非 limit 表、stale 与新鲜候选。"""
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                INSERT INTO knowledge_bases (kb_id, name, kb_type)
                VALUES (:kb_id, '质量报告集成测试', 'doc')
                """
            ),
            {"kb_id": kb_id},
        )
        for file_id, filename in files.items():
            await session.execute(
                text(
                    """
                    INSERT INTO knowledge_files (file_id, kb_id, filename, status, is_folder)
                    VALUES (:file_id, :kb_id, :filename, 'indexed', false)
                    """
                ),
                {"file_id": file_id, "kb_id": kb_id, "filename": filename},
            )

        async def insert_job(job_id: str, file_id: str, doc_code: str, status: str,
                             started_at: datetime, finished_at: datetime | None) -> None:
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_jobs
                        (job_id, task_id, kb_id, file_id, doc_code, doc_name,
                         engine_id, status, started_at, finished_at, error_message, started_by)
                    VALUES
                        (:job_id, :task_id, :kb_id, :file_id, :doc_code, '质量报告测试',
                         'deepseek_ocr', :status, :started_at,
                         :finished_at, :error_message, 'qr-tester')
                    """
                ),
                {
                    "job_id": job_id,
                    "task_id": uuid.uuid4().hex,
                    "kb_id": kb_id,
                    "file_id": file_id,
                    "doc_code": doc_code,
                    "status": status,
                    "started_at": started_at,
                    "finished_at": finished_at,
                    "error_message": "OCR 引擎失败" if status == "failed" else None,
                },
            )

        async def insert_table(table_id: int, job_id: str, unit_no: str, table_role: str) -> None:
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_tables
                        (id, job_id, page_numbers, unit_no, title, table_role,
                         table_html, row_count, source_text, indicators, continuation)
                    VALUES
                        (:id, :job_id, '[1]'::jsonb, :unit_no, '标题', :table_role,
                         '<table></table>', 2, '', '[]'::jsonb, false)
                    """
                ),
                {"id": table_id, "job_id": job_id, "unit_no": unit_no, "table_role": table_role},
            )

        async def insert_indicator(indicator_id: int, job_id: str, table_id: int,
                                   row_number: int, status: str, created_at: datetime) -> None:
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_indicators
                        (id, job_id, table_id, row_number, pollutant, metric, limit_value,
                         unit, condition, category, period, page_numbers, status, created_at)
                    VALUES
                        (:id, :job_id, :table_id, :row_number, 'COD', '最高允许浓度', 20,
                         'mg/L', '', '', '', '[1]'::jsonb, :status, :created_at)
                    """
                ),
                {
                    "id": indicator_id,
                    "job_id": job_id,
                    "table_id": table_id,
                    "row_number": row_number,
                    "status": status,
                    "created_at": created_at,
                },
            )

        # f-ok1 / f-ok2：同一 doc_code 的两个成功文件 → doc_code 冲突
        await insert_job("qr-j-ok1", "qr-f-ok1", "GB 12353-2026", "success", now - timedelta(days=2), now - timedelta(days=2))
        await insert_table(_TABLE_ID_BASE + 1, "qr-j-ok1", "表1", "limit")
        await insert_table(_TABLE_ID_BASE + 2, "qr-j-ok1", "表2", "other")
        await insert_indicator(_INDICATOR_ID_BASE + 1, "qr-j-ok1", _TABLE_ID_BASE + 1, 1, "candidate", now - timedelta(days=8))
        await insert_indicator(_INDICATOR_ID_BASE + 2, "qr-j-ok1", _TABLE_ID_BASE + 1, 2, "candidate", now)
        await insert_indicator(_INDICATOR_ID_BASE + 3, "qr-j-ok1", _TABLE_ID_BASE + 1, 3, "published", now - timedelta(days=3))

        await insert_job("qr-j-ok2", "qr-f-ok2", "GB 12353-2026", "success", now - timedelta(days=1), now - timedelta(days=1))
        await insert_table(_TABLE_ID_BASE + 3, "qr-j-ok2", "表1", "method")

        # f-failed：先成功后失败 → 覆盖率不计入，产物计数仍来自旧成功任务
        await insert_job("qr-j-old", "qr-f-failed", "GB 12354-2026", "success", now - timedelta(days=5), now - timedelta(days=5))
        await insert_table(_TABLE_ID_BASE + 4, "qr-j-old", "表1", "limit")
        await insert_job("qr-j-bad", "qr-f-failed", "GB 12354-2026", "failed", now - timedelta(hours=1), now - timedelta(minutes=30))
        await session.commit()


async def _cleanup_report_fixture(kb_id: str, job_ids: list[str]) -> None:
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_indicators WHERE job_id = ANY(:job_ids)"),
            {"job_ids": job_ids},
        )
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_tables WHERE job_id = ANY(:job_ids)"),
            {"job_ids": job_ids},
        )
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_jobs WHERE job_id = ANY(:job_ids)"),
            {"job_ids": job_ids},
        )
        await session.execute(
            text("DELETE FROM knowledge_files WHERE kb_id = :kb_id"),
            {"kb_id": kb_id},
        )
        await session.execute(
            text("DELETE FROM knowledge_bases WHERE kb_id = :kb_id"),
            {"kb_id": kb_id},
        )
        await session.commit()


async def test_quality_report_aggregates_direct_pipeline_metrics():
    """覆盖率分母、stale 阈值、doc_code 冲突与问题清单可追溯。"""
    kb_id = f"qr-{uuid.uuid4().hex[:12]}"
    files = {
        "qr-f-ok1": "地表水标准.pdf",
        "qr-f-ok2": "地表水标准副本.pdf",
        "qr-f-failed": "土壤标准.pdf",
        "qr-f-never": "大气标准.pdf",
    }
    job_ids = ["qr-j-ok1", "qr-j-ok2", "qr-j-old", "qr-j-bad"]
    await _insert_report_fixture(kb_id, files)
    try:
        report = await build_quality_report(kb_id)

        summary = report["summary"]
        assert summary["documents"] == 4
        # 最新任务为 failed/conflict 的文件不计入文档覆盖
        assert summary["extracted_documents"] == 2
        assert summary["document_coverage"] == 0.5
        # 产物计数仅聚合「最新任务即成功」的文件（f-failed 最新为 failed，其旧成功任务产物不计入）
        assert summary["table_candidates"] == 3
        assert summary["limit_tables"] == 1
        assert summary["limit_table_coverage"] == round(1 / 3, 4)
        assert summary["indicator_candidates"] == 3
        assert summary["published"] == 1
        assert summary["verified_ratio"] == round(1 / 3, 4)
        # 7 天阈值：8 天前的 candidate 计 stale，新鲜 candidate 与 published 不计
        assert summary["stale_candidates"] == 1
        assert report["stale_candidate_days"] == 7
        assert summary["failed_documents"] == 1
        assert summary["doc_code_conflicts"] == 1

        issues = report["issues"]
        assert [row["file_id"] for row in issues["not_extracted_docs"]] == ["qr-f-never"]
        failed = issues["failed_docs"][0]
        assert failed["file_id"] == "qr-f-failed" and failed["status"] == "failed"
        assert failed["error_message"] == "OCR 引擎失败"
        stale = issues["stale_candidates"][0]
        assert stale["candidate_id"] == _INDICATOR_ID_BASE + 1
        assert stale["doc_code"] == "GB 12353-2026"
        assert stale["created_at"] is not None
        assert {row["doc_code"] for row in issues["doc_code_conflicts"]} == {"GB 12353-2026"}
        assert sorted(issues["doc_code_conflicts"][0]["files"]) == ["地表水标准.pdf", "地表水标准副本.pdf"]
        unclassified_roles = {row["table_role"] for row in issues["unclassified_tables"]}
        assert unclassified_roles == {"other", "method"}
        assert all(row["unit_no"] for row in issues["unclassified_tables"])
    finally:
        await _cleanup_report_fixture(kb_id, job_ids)


async def test_quality_report_empty_kb_is_all_zero():
    """空库报告：全部 KPI 为 0 且不抛错。"""
    kb_id = f"qr-{uuid.uuid4().hex[:12]}"
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                INSERT INTO knowledge_bases (kb_id, name, kb_type)
                VALUES (:kb_id, '空库质量报告测试', 'doc')
                """
            ),
            {"kb_id": kb_id},
        )
        await session.commit()
    try:
        report = await build_quality_report(kb_id)
        assert report["summary"]["documents"] == 0
        assert report["summary"]["document_coverage"] == 0.0
        assert report["summary"]["limit_table_coverage"] == 0.0
        assert report["summary"]["verified_ratio"] == 0.0
        assert report["issues"] == {
            "not_extracted_docs": [],
            "failed_docs": [],
            "unclassified_tables": [],
            "stale_candidates": [],
            "doc_code_conflicts": [],
        }
    finally:
        await _cleanup_report_fixture(kb_id, [])
