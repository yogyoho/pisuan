"""已核验限值行物化导出契约（真实 PostgreSQL + 真实技能 references 目录）。"""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library.limits_export_service import (
    export_assertable_limits,
)
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.services.eia_limit_extract_core import norm_code
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

DOC_CODE = "GB 99991-2030"


async def _seed(doc_code: str = DOC_CODE) -> None:
    """预置四类行：expert 权威 / 直连发布 / 直连丢弃 / 未核验候选（后两类不可断言）。"""
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, unit_no, pollutant, metric, limit_value, unit,
                     condition, category, period, verified_at, verified_by,
                     source, review_state, conflict_state, updated_at)
                VALUES
                    ('lim-exp-1', :doc_code, '表1', 'COD', '最高允许浓度', 20, 'mg/L',
                     'III类', '', '日均', now(), 'expert-t', 'expert', 'active', 'none', now()),
                    ('lim-pub-1', :doc_code, '表2', '氨氮', '最高允许浓度', 5, 'mg/L',
                     'III类', '', '日均', now(), 'limits-t', 'pdf_direct', 'published', 'none', now())
                """
            ),
            {"doc_code": doc_code},
        )
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, unit_no, pollutant, metric, limit_value, unit,
                     verified_at, verified_by, source, review_state, updated_at)
                VALUES
                    ('lim-dis-1', :doc_code, '表2', '总磷', '最高允许浓度', 0.5, 'mg/L',
                     now(), 'limits-t', 'pdf_direct', 'discarded', now())
                """
            ),
            {"doc_code": doc_code},
        )
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, unit_no, pollutant, metric, limit_value, unit,
                     source, review_state, updated_at)
                VALUES
                    ('lim-cand-1', :doc_code, '表2', '总氮', '最高允许浓度', 1, 'mg/L',
                     'pdf_direct', 'candidate', now())
                """
            ),
            {"doc_code": doc_code},
        )
        await session.commit()


async def _cleanup() -> None:
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM standard_indicators WHERE doc_code = :doc_code"),
            {"doc_code": DOC_CODE},
        )
        await session.commit()


async def test_export_assertable_limits_writes_verified_rows_only():
    """物化文件只含可断言行（expert + 发布），排除丢弃与未核验；重复导出幂等。"""
    from pisuan.extensions.regulation_library.limits_export_service import LIMITS_DIR

    target = LIMITS_DIR / f"{norm_code(DOC_CODE)}.json"
    await _seed()
    try:
        result = await export_assertable_limits(DOC_CODE, "limits-t")
        assert result["rows"] == 2
        assert result["commit"] is None  # 测试环境未配置 refs 仓,仅落技能文件

        assert target.exists()
        doc = json.loads(target.read_text(encoding="utf-8"))
        assert doc["doc_code"] == DOC_CODE
        assert doc["sources"] == ["expert", "pdf_direct"]
        assert len(doc["rows"]) == 2
        by_pollutant = {row["pollutant"]: row for row in doc["rows"]}
        assert by_pollutant["COD"]["source"] == "expert"
        assert by_pollutant["氨氮"]["source"] == "pdf_direct"
        # 丢弃与未核验行不得进入可断言集
        assert "总磷" not in by_pollutant and "总氮" not in by_pollutant

        # 幂等:重复导出除时间戳外逐字段一致
        first = json.loads(target.read_text(encoding="utf-8"))
        await export_assertable_limits(DOC_CODE, "limits-t")
        second = json.loads(target.read_text(encoding="utf-8"))
        first.pop("generated_at")
        second.pop("generated_at")
        assert first == second
    finally:
        if target.exists():
            target.unlink()
        await _cleanup()


async def test_export_assertable_limits_empty_doc_writes_empty_rows():
    """无可断言行的 doc_code 也物化（空 rows 空态），供消费端判定「未录入档」。"""
    from pisuan.extensions.regulation_library.limits_export_service import LIMITS_DIR

    doc_code = "GB 99992-2030"
    target = LIMITS_DIR / f"{norm_code(doc_code)}.json"
    try:
        result = await export_assertable_limits(doc_code, "limits-t")
        assert result["rows"] == 0
        doc = json.loads(target.read_text(encoding="utf-8"))
        assert doc["rows"] == []
        assert doc["generated_at"]
    finally:
        if target.exists():
            target.unlink()
