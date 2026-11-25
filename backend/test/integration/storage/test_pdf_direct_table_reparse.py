# -*- coding: utf-8 -*-
"""重新解析候选指标集成测试(真实 PG + mock 解析器):替换 candidate、保留 published、门控。"""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library import pdf_direct_job_service
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

DOC_CODE = "GB 15618-2018"
MOCK_ROWS = [
    {"pollutant": "镉", "metric": "风险筛选值", "limit_value": 0.3, "unit": "mg/kg",
     "condition": "pH≤5.5 / 其他", "category": "水田", "period": ""},
    {"pollutant": "镉", "metric": "风险筛选值", "limit_value": 0.6, "unit": "mg/kg",
     "condition": "pH≤5.5 / 其他", "category": "其他", "period": ""},
    {"pollutant": "汞", "metric": "风险筛选值", "limit_value": 1.3, "unit": "mg/kg",
     "condition": "pH≤5.5 / 其他", "category": "水田", "period": ""},
]


async def _seed(kb_id: str) -> tuple[str, int]:
    job_id = uuid.uuid4().hex
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_jobs
                    (job_id, task_id, kb_id, file_id, doc_code, doc_name,
                     engine_id, status, started_by)
                VALUES
                    (:job_id, :task_id, :kb_id, 'reparse-file', :doc_code,
                     '重解析测试', 'deepseek_ocr', 'success', 'reparse-test')
                """
            ),
            {"job_id": job_id, "task_id": uuid.uuid4().hex, "kb_id": kb_id, "doc_code": DOC_CODE},
        )
        table_id = (
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_tables
                        (job_id, page_numbers, unit_no, title, table_role, table_html,
                         corrected_html, row_count)
                    VALUES
                        (:job_id, '[6]'::jsonb, '表1', '风险筛选值', 'limit',
                         '<table><tr><td>旧</td></tr></table>',
                         '<table><tr><td>修正后</td></tr></table>', 1)
                    RETURNING id
                    """
                ),
                {"job_id": job_id},
            )
        ).scalar()
        # 两条旧候选 + 一条已发布(row_number 占 1/2/3)
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_indicators
                    (job_id, table_id, row_number, pollutant, metric, limit_value,
                     unit_no, status, published_indicator_id)
                VALUES
                    (:job_id, :table_id, 1, '旧镉', '旧值', 0.1, 'mg/kg', 'candidate', NULL),
                    (:job_id, :table_id, 2, '旧汞', '旧值', 0.2, 'mg/kg', 'candidate', NULL),
                    (:job_id, :table_id, 3, '已发布砷', '已发布', 0.5, 'mg/kg', 'published', 'std-1')
                """
            ),
            {"job_id": job_id, "table_id": table_id},
        )
        await session.commit()
    return job_id, table_id


async def _cleanup(job_id: str, table_id: int) -> None:
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_indicators WHERE table_id = :tid"),
            {"tid": table_id},
        )
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_tables WHERE id = :tid"),
            {"tid": table_id},
        )
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_jobs WHERE job_id = :job_id"),
            {"job_id": job_id},
        )
        await session.commit()


async def test_reparse_replaces_candidates_keeps_published(monkeypatch: pytest.MonkeyPatch) -> None:
    job_id, table_id = await _seed("kb-reparse-test")
    try:
        async def _fake_extract(doc_code, unit_no, table_content, **_kwargs):
            assert doc_code == DOC_CODE, "调用约定:doc_code 必须在前(与 worker 一致)"
            assert "修正后" in table_content, "重解析必须读取 corrected_html"
            return [dict(r) for r in MOCK_ROWS]

        monkeypatch.setattr(pdf_direct_job_service, "extract_indicators", _fake_extract)
        result = await pdf_direct_job_service.reparse_pdf_extract_table_indicators(
            table_id, kb_id="kb-reparse-test", operator="tester"
        )
        assert result == {"table_id": table_id, "replaced": 2, "parsed": 3}

        async with pg_manager.get_async_session_context() as session:
            rows = (
                await session.execute(
                    text(
                        """
                        SELECT row_number, pollutant, status
                          FROM regulation_pdf_extract_indicators
                         WHERE table_id = :tid ORDER BY row_number, id
                        """
                    ),
                    {"tid": table_id},
                )
            ).mappings().all()
            published = [r for r in rows if r["status"] == "published"]
            candidates = [r for r in rows if r["status"] == "candidate"]
            # 已发布行原样保留(row_number 3)
            assert len(published) == 1 and published[0]["row_number"] == 3
            # 新候选 3 条,row_number 从现有最大值(3)之后接续
            assert len(candidates) == 3
            assert [r["row_number"] for r in candidates] == [4, 5, 6]
            assert [r["pollutant"] for r in candidates] == ["镉", "镉", "汞"]
            # tables.indicators JSONB 同步(asyncpg 反序列化为 list,转回文本断言)
            ind = (
                await session.execute(
                    text("SELECT indicators FROM regulation_pdf_extract_tables WHERE id = :tid"),
                    {"tid": table_id},
                )
            ).scalar()
            ind_text = ind if isinstance(ind, str) else json.dumps(ind, ensure_ascii=False)
            assert "镉" in ind_text
    finally:
        await _cleanup(job_id, table_id)


async def test_reparse_llm_failure_keeps_old_candidates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LLM 解析失败(raise_on_error)时旧 candidate 与 indicators JSONB 原样保留。"""
    job_id, table_id = await _seed("kb-reparse-test")
    try:
        async def _boom(doc_code, unit_no, table_content, **_kwargs):
            raise RuntimeError("LLM 超时")

        monkeypatch.setattr(pdf_direct_job_service, "extract_indicators", _boom)
        with pytest.raises(RuntimeError):
            await pdf_direct_job_service.reparse_pdf_extract_table_indicators(
                table_id, kb_id="kb-reparse-test", operator="tester"
            )
        async with pg_manager.get_async_session_context() as session:
            rows = (
                await session.execute(
                    text(
                        """
                        SELECT pollutant
                          FROM regulation_pdf_extract_indicators
                         WHERE table_id = :tid AND status = 'candidate'
                         ORDER BY row_number
                        """
                    ),
                    {"tid": table_id},
                )
            ).mappings().all()
            # 旧候选原样保留(未被清空)
            assert [r["pollutant"] for r in rows] == ["旧镉", "旧汞"]
            # tables.indicators 原样(种子为空列表,失败路径不得改写)
            ind = (
                await session.execute(
                    text("SELECT indicators FROM regulation_pdf_extract_tables WHERE id = :tid"),
                    {"tid": table_id},
                )
            ).scalar()
            ind_text = ind if isinstance(ind, str) else json.dumps(ind, ensure_ascii=False)
            assert json.loads(ind_text) == []
    finally:
        await _cleanup(job_id, table_id)


async def test_reparse_rejects_non_limit_table(monkeypatch: pytest.MonkeyPatch) -> None:
    job_id, table_id = await _seed("kb-reparse-test")
    try:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(
                text("UPDATE regulation_pdf_extract_tables SET table_role = 'other' WHERE id = :tid"),
                {"tid": table_id},
            )
            await session.commit()
        with pytest.raises(ValueError, match="仅限值表"):
            await pdf_direct_job_service.reparse_pdf_extract_table_indicators(
                table_id, kb_id="kb-reparse-test", operator="tester"
            )
    finally:
        await _cleanup(job_id, table_id)
