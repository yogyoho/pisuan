"""Canonical regulation run status lifecycle contract."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library.enrichment_service import (
    attach_enrich_run_task,
    finish_enrich_run,
    get_enrich_run_by_task_id,
    resolve_run_status,
    start_enrich_run,
    update_enrich_run_progress,
)
from pisuan.extensions.regulation_library.pdf_direct_extraction import (
    DirectClauseCandidate,
    DirectExtractReport,
    DirectTableCandidate,
)
from pisuan.extensions.regulation_library.pdf_direct_job_service import (
    finish_pdf_extract_job,
    persist_pdf_extract_results,
)
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _cleanup(run_id: str, task_id: str | None = None):
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM regulation_extract_tables WHERE run_id = :run_id"),
            {"run_id": run_id},
        )
        await session.execute(
            text("DELETE FROM regulation_enrich_runs WHERE run_id = :run_id"),
            {"run_id": run_id},
        )
        if task_id:
            await session.execute(
                text("DELETE FROM tasks WHERE id = :task_id"),
                {"task_id": task_id},
            )
        await session.commit()


async def test_run_lifecycle_uses_queued_running_and_partial_directly():
    run_id = await start_enrich_run(
        f"outside-{uuid.uuid4().hex}",
        uuid.uuid4().hex,
        "GB 12400-2026",
        "Canonical status lifecycle",
        "technical_standard",
        "status-tester",
    )
    task_id = uuid.uuid4().hex
    try:
        run = await get_enrich_run_by_task_id(task_id)
        assert run is None
        async with pg_manager.get_async_session_context() as session:
            row = (
                await session.execute(
                    text("SELECT status, stage FROM regulation_enrich_runs WHERE run_id = :run_id"),
                    {"run_id": run_id},
                )
            ).mappings().one()
        assert row["status"] == "queued"
        assert row["stage"] == "queued"

        await attach_enrich_run_task(
            run_id,
            task_id=task_id,
            stage="queued",
            total_tables=0,
        )
        await update_enrich_run_progress(
            run_id,
            stage="parse",
            progress=10,
            processed_tables=0,
            expected_task_id=task_id,
        )
        run = await get_enrich_run_by_task_id(task_id)
        assert run["status"] == "running"

        await finish_enrich_run(
            run_id,
            "partial",
            result={"tables": 2, "graph": {"nodes": 1, "relationships": 1}},
            expected_task_id=task_id,
        )
        run = await get_enrich_run_by_task_id(task_id)
        assert run["status"] == "partial"
    finally:
        await _cleanup(run_id, task_id)


def test_run_status_resolves_table_summary_without_mapping_layer():
    assert resolve_run_status({"success": 2, "failed": 0, "skipped": 1, "conflict": 0}) == "success"
    assert resolve_run_status({"success": 1, "failed": 1, "skipped": 0, "conflict": 0}) == "partial"
    assert resolve_run_status({"success": 0, "failed": 1, "skipped": 0, "conflict": 0}) == "failed"
    assert resolve_run_status({"success": 1, "failed": 0, "skipped": 0, "conflict": 1}) == "conflict"


async def test_persist_pdf_direct_results_accepts_page_score_objects():
    job_id = uuid.uuid4().hex
    task_id = uuid.uuid4().hex
    try:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_jobs
                        (job_id, task_id, kb_id, file_id, doc_code, doc_name,
                         engine_id, status, candidate_pages, total_pages, started_by)
                    VALUES
                        (:job_id, :task_id, 'outside-status-test', 'outside-file',
                         'GB 12401-2026', '页级证据持久化', 'deepseek_ocr', 'running',
                         '[36, 37]'::jsonb, 47, 'status-tester')
                    """
                ),
                {"job_id": job_id, "task_id": task_id},
            )
            await session.commit()

        report = DirectExtractReport(
            file_id="outside-file",
            engine_id="deepseek_ocr",
            kb_id="outside-status-test",
            doc_code="GB 12401-2026",
            filename="status test.pdf",
            pdf_pages=47,
            text_layer=False,
            candidate_pages=[36, 37],
            page_scores=[
                {
                    "page_number": 36,
                    "score": 18,
                    "table_titles": ["表1"],
                    "unit_hits": 2,
                    "numeric_lines": 4,
                    "limit_keyword_hits": 1,
                },
                {
                    "page_number": 37,
                    "score": 11,
                    "table_titles": [],
                    "unit_hits": 1,
                    "numeric_lines": 3,
                    "limit_keyword_hits": 0,
                },
            ],
            tables=[
                DirectTableCandidate(
                    page_number=36,
                    page_numbers=[36],
                    unit_no="表1",
                    title="限值表",
                    table_role="limit",
                    table_html="<table><tr><td>COD</td><td>20</td></tr></table>",
                    markdown_chars=100,
                    table_rows=1,
                    source_text="",
                    indicators=[
                        {
                            "pollutant": "COD",
                            "metric": "最高允许排放浓度",
                            "limit_value": 20.0,
                            "unit": "mg/L",
                            "condition": "",
                            "category": "",
                            "period": "",
                        }
                    ],
                    continuation=False,
                )
            ],
            clauses=[
                DirectClauseCandidate(
                    page_number=36,
                    clause_no="5.2.1",
                    title="监测要求",
                    content="监测井布设应符合要求。",
                    requirement_hits=1,
                )
            ],
            started_at=0.0,
            finished_at=1.0,
            errors=[],
        )
        summary = await persist_pdf_extract_results(
            job_id,
            expected_task_id=task_id,
            report=report,
            page_markdown={36: "# page 36", 37: "# page 37"},
        )
        await finish_pdf_extract_job(
            job_id,
            "success",
            expected_task_id=task_id,
            result={"job_id": job_id, **summary},
        )

        async with pg_manager.get_async_session_context() as session:
            pages = (
                await session.execute(
                    text(
                        """
                        SELECT page_number, score
                          FROM regulation_pdf_extract_pages
                         WHERE job_id = :job_id
                         ORDER BY page_number
                        """
                    ),
                    {"job_id": job_id},
                )
            ).all()
            job = (
                await session.execute(
                    text(
                        """
                        SELECT status, total_pages, total_tables, total_clauses
                          FROM regulation_pdf_extract_jobs
                         WHERE job_id = :job_id
                        """
                    ),
                    {"job_id": job_id},
                )
            ).mappings().one()

        assert pages == [(36, 18), (37, 11)]
        indicators = (
            await session.execute(
                text(
                    """
                    SELECT pollutant, metric, limit_value
                      FROM regulation_pdf_extract_indicators
                     WHERE job_id = :job_id
                    """
                ),
                {"job_id": job_id},
            )
        ).all()
        assert indicators == [("COD", "最高允许排放浓度", 20.0)]
        assert job["status"] == "success"
        assert job["total_pages"] == 47
        assert job["total_tables"] == 1
        assert job["total_clauses"] == 1
    finally:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(
                    text("DELETE FROM regulation_pdf_extract_indicators WHERE job_id = :job_id"),
                    {"job_id": job_id},
                )
            await session.execute(
                text("DELETE FROM regulation_pdf_extract_pages WHERE job_id = :job_id"),
                {"job_id": job_id},
            )
            await session.execute(
                text("DELETE FROM regulation_pdf_extract_clauses WHERE job_id = :job_id"),
                {"job_id": job_id},
            )
            await session.execute(
                text("DELETE FROM regulation_pdf_extract_tables WHERE job_id = :job_id"),
                {"job_id": job_id},
            )
            await session.execute(
                text("DELETE FROM regulation_pdf_extract_jobs WHERE job_id = :job_id"),
                {"job_id": job_id},
            )
            await session.execute(
                text("DELETE FROM tasks WHERE id = :task_id"),
                {"task_id": task_id},
            )
            await session.commit()
