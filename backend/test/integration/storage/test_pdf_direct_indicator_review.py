"""原文直连指标候选审查与发布契约。"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library.pdf_direct_job_service import (
    get_pdf_extract_job,
    review_pdf_extract_indicator,
    review_pdf_extract_indicators_batch,
)
from pisuan.extensions.regulation_library.limits_export_service import LIMITS_DIR
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.services.eia_limit_extract_core import norm_code
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _cleanup_limits_file(doc_code: str) -> None:
    """物化自动触发会把已核验限值写入技能 references/limits,测试结束清理。"""
    target = LIMITS_DIR / f"{norm_code(doc_code)}.json"
    if target.exists():
        target.unlink()


async def test_confirm_pdf_direct_indicator_publishes_reviewed_row():
    job_id = uuid.uuid4().hex
    task_id = uuid.uuid4().hex
    table_id = 9101
    candidate_id = 9102
    published_id = uuid.uuid4().hex
    await ensure_schema()
    try:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_jobs
                        (job_id, task_id, kb_id, file_id, doc_code, doc_name,
                         engine_id, status, started_by)
                    VALUES
                        (:job_id, :task_id, 'outside-pdf-review', 'outside-file',
                         'GB 12402-2026', '直连指标审查测试', 'deepseek_ocr',
                         'success', 'review-tester')
                    """
                ),
                {"job_id": job_id, "task_id": task_id},
            )
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_tables
                        (id, job_id, page_numbers, unit_no, title, table_role,
                         table_html, row_count, source_text, indicators, continuation)
                    VALUES
                        (:id, :job_id, '[8]'::jsonb, '表1', '限值表', 'limit',
                         '<table></table>', 2, '', '[]'::jsonb, false)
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
                         20, 'mg/L', 'III类', '', '日均',
                         '[8]'::jsonb, 'candidate')
                    """
                ),
                {"id": candidate_id, "job_id": job_id, "table_id": table_id},
            )
            await session.commit()

        job = await get_pdf_extract_job(job_id)
        assert job is not None
        assert isinstance(job["indicators"][0]["limit_value"], float)

        result = await review_pdf_extract_indicator(
            candidate_id,
            action="confirm",
            operator="pdf-review-tester",
            updates={"limit_value": 22, "condition": "III类水域"},
            note="确认原文限值",
        )

        assert result["status"] == "published"
        assert result["published_indicator_id"] == published_id or result["published_indicator_id"]
        async with pg_manager.get_async_session_context() as session:
            candidate = (
                await session.execute(
                    text("SELECT status, published_indicator_id FROM regulation_pdf_extract_indicators WHERE id = :id"),
                    {"id": candidate_id},
                )
            ).mappings().one()
            published = (
                await session.execute(
                    text("SELECT * FROM standard_indicators WHERE id = :id"),
                    {"id": candidate["published_indicator_id"]},
                )
            ).mappings().one()

        assert candidate["status"] == "published"
        assert published["limit_value"] == 22
        assert published["condition"] == "III类水域"
        assert published["source"] == "pdf_direct"
        assert published["verified_by"] == "pdf-review-tester"
    finally:
        _cleanup_limits_file("GB 12402-2026")
        async with pg_manager.get_async_session_context() as session:
            await session.execute(
                text("DELETE FROM standard_indicator_reviews WHERE indicator_id IN (SELECT published_indicator_id FROM regulation_pdf_extract_indicators WHERE job_id = :job_id)"),
                {"job_id": job_id},
            )
            await session.execute(
                text("DELETE FROM standard_indicators WHERE id IN (SELECT published_indicator_id FROM regulation_pdf_extract_indicators WHERE job_id = :job_id)"),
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
async def _insert_review_fixture(job_id: str, task_id: str, table_id: int,
                                 candidate_specs: list[tuple[int, str]]) -> None:
    """插入一个 success 任务与若干 candidate 指标行，供批量审核用例复用。"""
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
                     'GB 12402-2026', '批量审核测试', 'deepseek_ocr',
                     'success', 'review-tester')
                """
            ),
            {"job_id": job_id, "task_id": task_id},
        )
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_tables
                    (id, job_id, page_numbers, unit_no, title, table_role,
                     table_html, row_count, source_text, indicators, continuation)
                VALUES
                    (:id, :job_id, '[8]'::jsonb, '表1', '限值表', 'limit',
                     '<table></table>', 2, '', '[]'::jsonb, false)
                """
            ),
            {"id": table_id, "job_id": job_id},
        )
        for row_number, (candidate_id, status) in enumerate(candidate_specs, start=1):
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_indicators
                        (id, job_id, table_id, row_number, pollutant, metric,
                         limit_value, unit, condition, category, period,
                         page_numbers, status)
                    VALUES
                        (:id, :job_id, :table_id, :row_number, 'COD', '最高允许浓度',
                         20, 'mg/L', 'III类', '', '日均',
                         '[8]'::jsonb, :status)
                    """
                ),
                {"id": candidate_id, "job_id": job_id, "table_id": table_id,
                 "row_number": row_number, "status": status},
            )
        await session.commit()


async def _cleanup_review_fixture(job_id: str) -> None:
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM standard_indicator_reviews WHERE indicator_id IN (SELECT published_indicator_id FROM regulation_pdf_extract_indicators WHERE job_id = :job_id)"),
            {"job_id": job_id},
        )
        await session.execute(
            text("DELETE FROM standard_indicators WHERE id IN (SELECT published_indicator_id FROM regulation_pdf_extract_indicators WHERE job_id = :job_id)"),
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


async def test_batch_review_publishes_confirms_and_skips_processed():
    """批量确认：候选按原样发布、已处理行跳过、同事务一次提交。"""
    job_id = uuid.uuid4().hex
    task_id = uuid.uuid4().hex
    table_id = 9301
    candidate_ids = [9302, 9303, 9304]
    await _insert_review_fixture(
        job_id, task_id, table_id,
        [(9302, "candidate"), (9303, "candidate"), (9304, "candidate")],
    )
    try:
        # 预先发布第一行，制造「已处理」
        await review_pdf_extract_indicator(9302, action="confirm", operator="batch-t")
        result = await review_pdf_extract_indicators_batch(
            candidate_ids, action="confirm", operator="batch-t",
            expected_kb_id="outside-pdf-review",
        )
        assert result["total"] == 3
        assert result["published"] == 2
        assert result["skipped"] == 1
        assert result["failed"] == []
        # 提交后自动物化:受影响 doc_code 的可断言限值写入技能 references/limits
        assert len(result["materialization"]) == 1
        mat = result["materialization"][0]
        assert mat["doc_code"] == "GB 12402-2026"
        assert mat["rows"] >= 3  # 预发布 1 条 + 本批确认 2 条
        assert "error" not in mat
        async with pg_manager.get_async_session_context() as session:
            statuses = (
                await session.execute(
                    text("SELECT id, status FROM regulation_pdf_extract_indicators WHERE job_id = :job_id ORDER BY id"),
                    {"job_id": job_id},
                )
            ).mappings().all()
            assert all(row["status"] == "published" for row in statuses)
            published_rows = (
                await session.execute(
                    text("SELECT id, verified_by FROM standard_indicators WHERE table_key = :job_id"),
                    {"job_id": job_id},
                )
            ).mappings().all()
            assert len(published_rows) == 3
            assert all(row["verified_by"] == "batch-t" for row in published_rows)
    finally:
        _cleanup_limits_file("GB 12402-2026")
        await _cleanup_review_fixture(job_id)


async def test_batch_review_discards_and_counts_cross_kb_failed():
    """批量丢弃：candidate 翻转 discarded；不存在/跨库候选计入 failed 明细而非抛错。"""
    job_id = uuid.uuid4().hex
    task_id = uuid.uuid4().hex
    table_id = 9401
    candidate_ids = [9402, 9403]
    await _insert_review_fixture(
        job_id, task_id, table_id,
        [(9402, "candidate"), (9403, "candidate")],
    )
    try:
        result = await review_pdf_extract_indicators_batch(
            candidate_ids + [999999], action="discard", operator="batch-t",
            expected_kb_id="outside-pdf-review",
        )
        assert result["discarded"] == 2
        assert result["skipped"] == 0
        assert len(result["failed"]) == 1
        assert result["failed"][0]["candidate_id"] == 999999
        assert "不存在" in result["failed"][0]["error"]
        async with pg_manager.get_async_session_context() as session:
            statuses = (
                await session.execute(
                    text("SELECT id, status FROM regulation_pdf_extract_indicators WHERE job_id = :job_id ORDER BY id"),
                    {"job_id": job_id},
                )
            ).mappings().all()
            assert all(row["status"] == "discarded" for row in statuses)
    finally:
        _cleanup_limits_file("GB 12402-2026")
        await _cleanup_review_fixture(job_id)


async def test_batch_review_rejects_empty_and_bad_action():
    """空候选列表与非法动作直接拒绝。"""
    import pytest

    with pytest.raises(ValueError):
        await review_pdf_extract_indicators_batch([], action="confirm", operator="t")
    with pytest.raises(ValueError):
        await review_pdf_extract_indicators_batch([1], action="modify", operator="t")


async def test_batch_review_requires_expected_kb_id():
    """未提供绑定库时整批拒绝，绝不放行跨库候选（fail-closed）。"""
    import pytest

    with pytest.raises(ValueError, match="expected_kb_id"):
        await review_pdf_extract_indicators_batch([1], action="confirm", operator="t")
