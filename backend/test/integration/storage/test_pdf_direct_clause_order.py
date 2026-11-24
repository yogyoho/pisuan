# -*- coding: utf-8 -*-
"""条款排序集成测试(真实 PostgreSQL):clause_no 必须按点分数值升序,而非字符串字典序。"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.extensions.regulation_library.pdf_direct_job_service import get_pdf_extract_job
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

# 插入顺序刻意打乱:字典序会把 4.10 排在 4.2 之前,数值序要求 4.9 < 4.10
_SEED_CLAUSES = [
    (6, "4.10", "乱序插入-4.10"),
    (6, "4.1", "乱序插入-4.1"),
    (7, "6.2", "乱序插入-6.2"),
    (6, "4.9", "乱序插入-4.9"),
    (6, "5.1", "乱序插入-5.1"),
    (7, "6.1.2", "乱序插入-6.1.2"),
    (6, "4.2", "乱序插入-4.2"),
    (6, "6.1.1", "乱序插入-6.1.1"),
]
_EXPECTED_ORDER = ["4.1", "4.2", "4.9", "4.10", "5.1", "6.1.1", "6.1.2", "6.2"]


async def test_clauses_sorted_by_numeric_value() -> None:
    job_id = uuid.uuid4().hex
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
                        (:job_id, :task_id, 'clause-order-test', 'clause-order-file',
                         'GB 18597-2023', '条款排序测试', 'deepseek_ocr', 'success',
                         'clause-order-test')
                    """
                ),
                {"job_id": job_id, "task_id": uuid.uuid4().hex},
            )
            for page_number, clause_no, title in _SEED_CLAUSES:
                await session.execute(
                    text(
                        """
                        INSERT INTO regulation_pdf_extract_clauses
                            (job_id, page_number, clause_no, title, content, requirement_hits)
                        VALUES
                            (:job_id, :page_number, :clause_no, :title, :title, 0)
                        """
                    ),
                    {
                        "job_id": job_id,
                        "page_number": page_number,
                        "clause_no": clause_no,
                        "title": title,
                    },
                )
            await session.commit()

        detail = await get_pdf_extract_job(job_id)
        assert detail is not None
        assert [row["clause_no"] for row in detail["clauses"]] == _EXPECTED_ORDER
    finally:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(
                text("DELETE FROM regulation_pdf_extract_clauses WHERE job_id = :job_id"),
                {"job_id": job_id},
            )
            await session.execute(
                text("DELETE FROM regulation_pdf_extract_jobs WHERE job_id = :job_id"),
                {"job_id": job_id},
            )
            await session.commit()
