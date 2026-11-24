# -*- coding: utf-8 -*-
"""save_only 集成测试(真实 PostgreSQL):字段修正保持 candidate,随后 confirm 继承修正值。"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library.limits_export_service import LIMITS_DIR
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.extensions.regulation_library.pdf_direct_job_service import (
    review_pdf_extract_indicator,
)
from pisuan.services.eia_limit_extract_core import norm_code
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

DOC_CODE = "GB 12402-2026"


async def _seed_single_candidate(candidate_id: int) -> tuple[str, str, int]:
    job_id = uuid.uuid4().hex
    task_id = uuid.uuid4().hex
    table_id = 9501
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_jobs
                    (job_id, task_id, kb_id, file_id, doc_code, doc_name,
                     engine_id, status, started_by)
                VALUES
                    (:job_id, :task_id, 'outside-pdf-review', 'outside-file',
                     :doc_code, 'save-only 测试', 'deepseek_ocr', 'success', 'save-only-t')
                """
            ),
            {"job_id": job_id, "task_id": task_id, "doc_code": DOC_CODE},
        )
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_tables
                    (id, job_id, page_numbers, unit_no, title, table_role,
                     table_html, row_count, source_text, indicators, continuation)
                VALUES
                    (:id, :job_id, '[8]'::jsonb, '表1', '限值表', 'limit',
                     '<table></table>', 1, '', '[]'::jsonb, false)
                """
            ),
            {"id": table_id, "job_id": job_id},
        )
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_indicators
                    (id, job_id, table_id, row_number, pollutant, metric,
                     limit_value, unit, condition, category, period,
                     page_numbers, status)
                VALUES
                    (:id, :job_id, :table_id, 1, 'COD', '最高允许浓度',
                     100, 'mg/L', '现有企业', '', '日均',
                     '[8]'::jsonb, 'candidate')
                """
            ),
            {"id": candidate_id, "job_id": job_id, "table_id": table_id},
        )
        await session.commit()
    return job_id, DOC_CODE, candidate_id


async def _cleanup(job_id: str, candidate_id: int) -> None:
    target = LIMITS_DIR / "GB12402-2026.json"
    if target.exists():
        target.unlink()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM standard_indicators WHERE table_key = :job_id"),
            {"job_id": job_id},
        )
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_indicators WHERE job_id = :job_id"),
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
        await session.commit()


async def test_save_only_updates_fields_but_keeps_candidate():
    """仅保存：字段修正落库、状态保持 candidate、不发布 standard_indicators；随后 confirm 继承修正值。"""
    job_id, doc_code, candidate_id = await _seed_single_candidate(9601)
    try:
        result = await review_pdf_extract_indicator(
            candidate_id,
            action="save_only",
            operator="save-only-t",
            updates={"limit_value": 25, "condition": "IV类水域"},
            note="档位看错，先修正",
        )
        assert result["status"] == "candidate"
        assert result["after"]["limit_value"] == 25.0

        async with pg_manager.get_async_session_context() as session:
            candidate = (
                await session.execute(
                    text(
                        "SELECT status, limit_value::double precision AS lv, condition, review_note "
                        "FROM regulation_pdf_extract_indicators WHERE id = :id"
                    ),
                    {"id": candidate_id},
                )
            ).mappings().one()
            published = (
                await session.execute(
                    text("SELECT count(*) FROM standard_indicators WHERE table_key = :job_id"),
                    {"job_id": job_id},
                )
            ).scalar_one()

        assert candidate["status"] == "candidate"
        assert candidate["lv"] == 25.0
        assert candidate["condition"] == "IV类水域"
        assert candidate["review_note"] == "档位看错，先修正"
        assert published == 0  # 仅保存不发布

        # 修正后的值随后被 confirm 发布（save→confirm 链）
        result2 = await review_pdf_extract_indicator(
            candidate_id, action="confirm", operator="save-only-t"
        )
        assert result2["status"] == "published"
        async with pg_manager.get_async_session_context() as session:
            published_row = (
                await session.execute(
                    text(
                        "SELECT limit_value::double precision AS lv, condition "
                        "FROM standard_indicators WHERE table_key = :job_id"
                    ),
                    {"job_id": job_id},
                )
            ).mappings().one()
        assert published_row["lv"] == 25.0
        assert published_row["condition"] == "IV类水域"
    finally:
        await _cleanup(job_id, candidate_id)
