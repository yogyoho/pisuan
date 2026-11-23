"""Table-level extraction persistence contract."""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library.enrichment_service import (
    indicator_extractor,
    replace_regulation_extract_tables,
    retry_regulation_extract_table,
)
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.extensions.regulation_library.table_role_classifier import TableRoleClassifier
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_replace_extract_tables_is_idempotent_and_updates_partial_summary():
    run_id = uuid.uuid4().hex
    kb_id = f"kb-{uuid.uuid4().hex[:10]}"
    file_id = f"file-{uuid.uuid4().hex[:10]}"
    executions = [
        {
            "unit_no": "表1",
            "title": "水质限值",
            "table_role": "limit",
            "status": "success",
            "row_count": 2,
            "indicator_count": 2,
            "confidence": 0.92,
            "raw_table": {"headers": ["污染物", "限值"], "rows": [["COD", "100"]]},
        },
        {
            "unit_no": "表2",
            "title": "方法表",
            "table_role": "method",
            "status": "failed",
            "row_count": 4,
            "indicator_count": 0,
            "confidence": None,
            "error_message": "列头映射失败",
        },
        {
            "unit_no": "表3",
            "title": "说明表",
            "table_role": "other",
            "status": "skipped",
            "row_count": 1,
            "indicator_count": 0,
            "confidence": None,
        },
    ]

    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id IN (SELECT id FROM standard_indicators WHERE doc_code = 'GB 123-2026')"))
        await session.execute(text("DELETE FROM standard_indicators WHERE doc_code = 'GB 123-2026'"))
        await session.execute(
            text("DELETE FROM standard_indicators WHERE id = 'old-enrich' OR doc_code = 'GB 123-2026'")
        )
        await session.execute(
            text(
                "DELETE FROM regulation_extract_tables WHERE run_id IN (SELECT run_id FROM regulation_enrich_runs WHERE doc_code = 'GB 123-2026')"
            )
        )
        await session.execute(
            text("DELETE FROM regulation_enrich_runs WHERE doc_code = 'GB 123-2026'")
        )
        await session.execute(
            text(
                """
                INSERT INTO regulation_enrich_runs
                    (run_id, kb_id, file_id, doc_code, doc_name, doc_type, status)
                VALUES
                    (:run_id, :kb_id, :file_id, 'GB TEST-2026', '测试标准', 'technical_standard', 'running')
                """
            ),
            {"run_id": run_id, "kb_id": kb_id, "file_id": file_id},
        )
        await session.commit()

    await replace_regulation_extract_tables(
        run_id=run_id,
        kb_id=kb_id,
        file_id=file_id,
        executions=executions,
    )
    await replace_regulation_extract_tables(
        run_id=run_id,
        kb_id=kb_id,
        file_id=file_id,
        executions=executions,
    )

    async with pg_manager.get_async_session_context() as session:
        rows = (
            await session.execute(
                text("SELECT * FROM regulation_extract_tables WHERE run_id = :run_id ORDER BY unit_no"),
                {"run_id": run_id},
            )
        ).mappings().all()
        run = (
            await session.execute(
                text("SELECT partial_summary FROM regulation_enrich_runs WHERE run_id = :run_id"),
                {"run_id": run_id},
            )
        ).mappings().one()

    assert len(rows) == 3
    assert sum(row["status"] == "success" for row in rows) == 1
    assert sum(row["status"] == "failed" for row in rows) == 1
    assert sum(row["status"] == "skipped" for row in rows) == 1
    assert rows[0]["raw_table"]["rows"][0][1] == "100"
    assert run["partial_summary"] == {"success": 1, "failed": 1, "skipped": 1, "conflict": 0}

    async with pg_manager.get_async_session_context() as session:
        await session.execute(text("DELETE FROM regulation_extract_tables WHERE run_id = :run_id"), {"run_id": run_id})
        await session.execute(text("DELETE FROM regulation_enrich_runs WHERE run_id = :run_id"), {"run_id": run_id})
        await session.commit()


async def test_retry_failed_limit_table_replaces_enrich_rows_and_converges_run(tmp_path: Path):
    run_id = uuid.uuid4().hex
    kb_id = f"kb-{uuid.uuid4().hex[:10]}"
    file_id = f"file-{uuid.uuid4().hex[:10]}"
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id IN (SELECT id FROM standard_indicators WHERE doc_code = 'GB 123-2026')"))
        await session.execute(text("DELETE FROM standard_indicators WHERE doc_code = 'GB 123-2026'"))
        await session.execute(
            text(
                """
                INSERT INTO regulation_enrich_runs
                    (run_id, kb_id, file_id, doc_code, doc_name, doc_type, status)
                VALUES
                    (:run_id, :kb_id, :file_id, 'GB 123-2026', '测试标准', 'technical_standard', 'failed')
                """
            ),
            {"run_id": run_id, "kb_id": kb_id, "file_id": file_id},
        )
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, doc_name, unit_no, chunk_id, pollutant, metric, limit_value,
                     unit, condition, category, period, source, verified_at)
                VALUES
                    ('old-enrich', 'GB 123-2026', '测试标准', '表1', NULL, '旧污染物', '旧指标', 1,
                     'mg/L', '湖库', 'III 类', '月均', 'enrich', NULL),
                    ('old-discarded', 'GB 123-2026', '测试标准', '表1', 'chunk-retry', '总磷', '最高允许浓度', 0.2,
                     'mg/L', '湖库', 'III 类', '月均', 'enrich', NULL)
                """
            )
        )
        await session.execute(
            text(
                """
                UPDATE standard_indicators
                   SET review_state='discarded', discarded_at=now(), discarded_by='review-test'
                 WHERE id='old-discarded'
                """
            )
        )
        await session.execute(
            text(
                """
                INSERT INTO regulation_extract_tables
                    (run_id, kb_id, file_id, chunk_id, unit_no, title, table_role,
                     row_count, indicator_count, status, error_message, raw_table)
                VALUES
                    (:run_id, :kb_id, :file_id, 'chunk-retry', '表1', '水质限值', 'limit',
                     2, 0, 'failed', '列头映射失败',
                     '{"content":"<table><tr><td>总磷</td></tr></table>"}'::jsonb)
                """
            ),
            {"run_id": run_id, "kb_id": kb_id, "file_id": file_id},
        )
        await session.commit()

    async def fake_extract_indicators(doc_code, unit_no, content):
        assert content and "<table>" in content
        return [
            {
                "pollutant": "总磷",
                "metric": "最高允许浓度",
                "limit_value": 0.2,
                "unit": "mg/L",
                "condition": "湖库",
                "category": "III 类",
                "period": "月均",
            }
        ]

    original_classify = TableRoleClassifier.classify
    original_extract = indicator_extractor.extract_indicators
    async def fake_classify(self, *args, **kwargs):
        return "limit"
    async def fake_extract_indicators_wrapper(doc_code, unit_no, content):
        return await fake_extract_indicators(doc_code, unit_no, content)

    TableRoleClassifier.classify = fake_classify
    indicator_extractor.extract_indicators = fake_extract_indicators_wrapper
    try:
        result = await retry_regulation_extract_table(
            run_id=run_id,
            unit_no="表1",
            operator="retry-test",
        )
    finally:
        TableRoleClassifier.classify = original_classify
        indicator_extractor.extract_indicators = original_extract

    assert result["status"] == "success"
    assert result["run_status"] == "success"
    async with pg_manager.get_async_session_context() as session:
        execution = (
            await session.execute(
                text("SELECT status, table_role FROM regulation_extract_tables WHERE run_id = :run_id"),
                {"run_id": run_id},
            )
        ).mappings().one()
        assert execution["status"] == "success"
        enrich_rows = (
            await session.execute(
                text(
                    """
                    SELECT id, pollutant, review_state
                      FROM standard_indicators
                     WHERE doc_code = 'GB 123-2026'
                     ORDER BY pollutant
                    """
                )
            )
        ).mappings().all()
        assert [(row["pollutant"], row["review_state"]) for row in enrich_rows] == [
            ("总磷", "discarded"),
        ]
        assert "old-discarded" in {row["id"] for row in enrich_rows}
        run = (
            await session.execute(
                text("SELECT status, partial_summary FROM regulation_enrich_runs WHERE run_id = :run_id"),
                {"run_id": run_id},
            )
        ).mappings().one()
        assert run["status"] == "success"
        assert run["partial_summary"]["success"] == 1

    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM standard_indicator_reviews WHERE indicator_id IN (SELECT id FROM standard_indicators WHERE doc_code = 'GB 123-2026')"),
            {"run_id": run_id},
        )
        await session.execute(
            text("DELETE FROM regulation_extract_tables WHERE run_id = :run_id"),
            {"run_id": run_id},
        )
        await session.execute(
            text("DELETE FROM standard_indicators WHERE doc_code = 'GB 123-2026'"),
            {"run_id": run_id},
        )
        await session.execute(
            text("DELETE FROM regulation_enrich_runs WHERE run_id = :run_id"),
            {"run_id": run_id},
        )
        await session.commit()
