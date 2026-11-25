# -*- coding: utf-8 -*-
"""候选表格人工修正集成测试(真实 PostgreSQL):保存脱敏、恢复原文、跨库拒绝。"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.extensions.regulation_library.pdf_direct_job_service import (
    save_pdf_extract_table_correction,
)
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _seed_job_table(kb_id: str) -> tuple[str, int]:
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
                    (:job_id, :task_id, :kb_id, 'corr-file', 'GB 15618-2018',
                     '表格修正测试', 'deepseek_ocr', 'success', 'corr-test')
                """
            ),
            {"job_id": job_id, "task_id": uuid.uuid4().hex, "kb_id": kb_id},
        )
        result = await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_tables
                    (job_id, page_numbers, unit_no, title, table_role, table_html, row_count)
                VALUES
                    (:job_id, '[1]'::jsonb, '表1', '种子表', 'limit', :html, 2)
                RETURNING id
                """
            ),
            {
                "job_id": job_id,
                "html": '<table><tr><td rowspan="2">项目</td><td>0.3</td></tr></table>',
            },
        )
        table_id = result.scalar()
        await session.commit()
    return job_id, table_id


async def _cleanup(job_id: str) -> None:
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_tables WHERE job_id = :job_id"),
            {"job_id": job_id},
        )
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_jobs WHERE job_id = :job_id"),
            {"job_id": job_id},
        )
        await session.commit()


async def test_correction_saved_sanitized_and_reset() -> None:
    job_id, table_id = await _seed_job_table("kb-corr-test")
    try:
        edited = await save_pdf_extract_table_correction(
            table_id,
            corrected_html=(
                '<table><tr><td rowspan="2">项目<script>alert(1)</script></td>'
                '<td onclick="x()">0.5</td></tr></table><p>段落</p>'
            ),
            kb_id="kb-corr-test",
            operator="tester",
        )
        # 白名单:script 剥离、内联事件丢弃、跨表标签丢弃,合法结构与跨行属性保留
        assert "<script>" not in edited["corrected_html"]
        assert "onclick" not in edited["corrected_html"]
        assert "<p>" not in edited["corrected_html"]
        assert 'rowspan="2"' in edited["corrected_html"]
        assert "<td" in edited["corrected_html"]
        assert edited["edited_by"] == "tester"
        assert edited["edited_at"] is not None

        reset = await save_pdf_extract_table_correction(
            table_id,
            corrected_html=None,
            kb_id="kb-corr-test",
            operator="tester",
        )
        assert reset["corrected_html"] is None
        assert reset["edited_by"] is None
        assert reset["edited_at"] is None
    finally:
        await _cleanup(job_id)


async def test_correction_rejects_other_kb_and_blank() -> None:
    job_id, table_id = await _seed_job_table("kb-corr-test")
    try:
        with pytest.raises(ValueError):
            await save_pdf_extract_table_correction(
                table_id,
                corrected_html="<table><tr><td>x</td></tr></table>",
                kb_id="kb-other",
                operator="tester",
            )
        with pytest.raises(ValueError):
            await save_pdf_extract_table_correction(
                table_id,
                corrected_html="   ",
                kb_id="kb-corr-test",
                operator="tester",
            )
    finally:
        await _cleanup(job_id)
