"""Row-level candidate review, discard and conflict resolution contract."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library.enrichment_service import (
    review_standard_indicator,
)
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _create_indicator(**overrides):
    indicator_id = uuid.uuid4().hex
    values = {
        "doc_code": f"GB REVIEW-{uuid.uuid4().hex[:8]}",
        "doc_name": "行级治理测试",
        "unit_no": "表1",
        "chunk_id": f"chunk-{indicator_id[:10]}",
        "pollutant": "COD",
        "metric": "最高允许浓度",
        "limit_value": 100,
        "unit": "mg/L",
        "condition": "现有企业",
        "category": "一级",
        "period": "全时段",
        "source": "enrich",
        "review_state": "active",
        "conflict_state": "none",
    }
    values.update(overrides)
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, doc_name, unit_no, chunk_id, pollutant, metric,
                     limit_value, unit, condition, category, period, source,
                     review_state, conflict_state)
                VALUES
                    (:id, :doc_code, :doc_name, :unit_no, :chunk_id, :pollutant, :metric,
                     :limit_value, :unit, :condition, :category, :period, :source,
                     :review_state, :conflict_state)
                """
            ),
            {"id": indicator_id, **values},
        )
        await session.commit()
    return indicator_id


async def _cleanup(indicator_id):
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM standard_indicator_reviews WHERE indicator_id = :id"),
            {"id": indicator_id},
        )
        await session.execute(
            text("DELETE FROM standard_indicators WHERE id = :id"),
            {"id": indicator_id},
        )
        await session.commit()


async def test_confirm_candidate_writes_review_state_and_audit():
    indicator_id = await _create_indicator()
    try:
        result = await review_standard_indicator(
            indicator_id=indicator_id,
            action="confirm",
            operator="review-tester",
            note="原文一致",
        )
        assert result["review_state"] == "confirmed"
        assert result["layer"] == "reviewed"
        async with pg_manager.get_async_session_context() as session:
            row = (
                await session.execute(
                    text("SELECT review_state, verified_at, verified_by FROM standard_indicators WHERE id = :id"),
                    {"id": indicator_id},
                )
            ).mappings().one()
            audit = (
                await session.execute(
                    text("SELECT action, operator FROM standard_indicator_reviews WHERE indicator_id = :id"),
                    {"id": indicator_id},
                )
            ).mappings().all()
        assert row["review_state"] == "confirmed"
        assert row["verified_at"] is not None
        assert [item["action"] for item in audit] == ["confirm"]
    finally:
        await _cleanup(indicator_id)


async def test_modify_candidate_updates_fields_and_marks_reviewed():
    indicator_id = await _create_indicator()
    try:
        result = await review_standard_indicator(
            indicator_id=indicator_id,
            action="modify",
            operator="review-tester",
            updates={"limit_value": 80, "unit": "mg/L", "condition": "新建企业"},
            note="原文数值为 80",
        )
        assert result["review_state"] == "modified"
        async with pg_manager.get_async_session_context() as session:
            row = (
                await session.execute(
                    text("SELECT limit_value, unit, condition, review_state FROM standard_indicators WHERE id = :id"),
                    {"id": indicator_id},
                )
            ).mappings().one()
            audit = (
                await session.execute(
                    text("SELECT before_values, after_values FROM standard_indicator_reviews WHERE indicator_id = :id")
                    ,
                    {"id": indicator_id},
                )
            ).mappings().one()
        assert row["limit_value"] == 80
        assert row["condition"] == "新建企业"
        assert row["review_state"] == "modified"
        assert audit["after_values"]["limit_value"] == 80
    finally:
        await _cleanup(indicator_id)


async def test_discard_keeps_audit_row_and_marks_inactive():
    indicator_id = await _create_indicator()
    try:
        result = await review_standard_indicator(
            indicator_id=indicator_id,
            action="discard",
            operator="review-tester",
            note="解析错误",
        )
        assert result["review_state"] == "discarded"
        async with pg_manager.get_async_session_context() as session:
            row = (
                await session.execute(
                    text("SELECT review_state, discarded_at, discarded_by FROM standard_indicators WHERE id = :id")
                    ,
                    {"id": indicator_id},
                )
            ).mappings().one()
            audit = (
                await session.execute(
                    text("SELECT action, note FROM standard_indicator_reviews WHERE indicator_id = :id"),
                    {"id": indicator_id},
                )
            ).mappings().all()
        assert row["review_state"] == "discarded"
        assert row["discarded_at"] is not None
        assert row["discarded_by"] == "review-tester"
        assert [item["action"] for item in audit] == ["discard"]
        assert [item["note"] for item in audit] == ["解析错误"]
    finally:
        await _cleanup(indicator_id)


async def test_conflict_resolution_marks_candidate_reviewed_and_resolved():
    indicator_id = await _create_indicator(
        conflict_state="unresolved",
        conflict_values={"expert": 80, "enrich": 100},
    )
    try:
        result = await review_standard_indicator(
            indicator_id=indicator_id,
            action="resolve_conflict",
            operator="review-tester",
            updates={"limit_value": 80},
            note="采纳专家值",
        )
        assert result["conflict_state"] == "resolved"
        async with pg_manager.get_async_session_context() as session:
            row = (
                await session.execute(
                    text("SELECT conflict_state, review_state, limit_value FROM standard_indicators WHERE id = :id")
                    ,
                    {"id": indicator_id},
                )
            ).mappings().one()
            audit = (
                await session.execute(
                    text("SELECT action, after_values FROM standard_indicator_reviews WHERE indicator_id = :id"),
                    {"id": indicator_id},
                )
            ).mappings().all()
        assert row["conflict_state"] == "resolved"
        assert row["review_state"] == "modified"
        assert row["limit_value"] == 80
        assert [item["action"] for item in audit] == ["resolve_conflict"]
    finally:
        await _cleanup(indicator_id)


async def test_expert_row_cannot_be_discarded_by_candidate_review():
    indicator_id = await _create_indicator(source="expert")
    try:
        with pytest.raises(ValueError, match="expert 行"):
            await review_standard_indicator(
                indicator_id=indicator_id,
                action="discard",
                operator="review-tester",
            )
    finally:
        await _cleanup(indicator_id)


async def test_expert_conflict_row_cannot_be_resolved_as_candidate():
    indicator_id = await _create_indicator(
        source="expert",
        conflict_state="unresolved",
        conflict_values={"expert": 80, "enrich": 100},
    )
    try:
        with pytest.raises(ValueError, match="expert 行"):
            await review_standard_indicator(
                indicator_id=indicator_id,
                action="resolve_conflict",
                operator="review-tester",
                updates={"limit_value": 80},
            )
    finally:
        await _cleanup(indicator_id)


async def test_review_rejects_invalid_current_state_transitions():
    discarded_id = await _create_indicator(review_state="discarded")
    conflict_id = await _create_indicator(conflict_state="unresolved", conflict_values={"a": 1})
    reviewed_id = await _create_indicator(verified_at=datetime(2026, 1, 1, tzinfo=UTC))
    resolved_id = await _create_indicator(review_state="modified")
    plain_id = await _create_indicator()
    try:
        with pytest.raises(ValueError, match="已丢弃"):
            await review_standard_indicator(indicator_id=discarded_id, action="confirm", operator="review-tester")
        with pytest.raises(ValueError, match="冲突"):
            await review_standard_indicator(indicator_id=conflict_id, action="confirm", operator="review-tester")
        with pytest.raises(ValueError, match="冲突"):
            await review_standard_indicator(indicator_id=reviewed_id, action="resolve_conflict", operator="review-tester", updates={"limit_value": 2})
        with pytest.raises(ValueError, match="已核验"):
            await review_standard_indicator(indicator_id=resolved_id, action="modify", operator="review-tester", updates={"limit_value": 2})
        with pytest.raises(ValueError, match="冲突"):
            await review_standard_indicator(indicator_id=plain_id, action="resolve_conflict", operator="review-tester", updates={"limit_value": 2})
    finally:
        for indicator_id in (discarded_id, conflict_id, reviewed_id, resolved_id, plain_id):
            await _cleanup(indicator_id)


async def test_modify_normalises_text_and_rejects_invalid_values():
    invalid_id = await _create_indicator()
    modify_id = await _create_indicator()
    try:
        with pytest.raises(ValueError, match="污染物"):
            await review_standard_indicator(
                indicator_id=invalid_id,
                action="modify",
                operator="review-tester",
                updates={"pollutant": 123, "metric": "最高允许浓度", "limit_value": 1},
            )
        with pytest.raises(ValueError, match="限值"):
            await review_standard_indicator(
                indicator_id=invalid_id,
                action="modify",
                operator="review-tester",
                updates={"pollutant": "COD", "metric": "最高允许浓度", "limit_value": float("nan")},
            )

        result = await review_standard_indicator(
            indicator_id=modify_id,
            action="modify",
            operator="review-tester",
            updates={"pollutant": "  COD  ", "metric": " 最高允许浓度 ", "limit_value": 1.0},
        )
        assert result["after_values"]["pollutant"] == "COD"
        assert result["after_values"]["metric"] == "最高允许浓度"
        async with pg_manager.get_async_session_context() as session:
            row = (
                await session.execute(
                    text("SELECT pollutant, metric FROM standard_indicators WHERE id = :id"),
                    {"id": modify_id},
                )
            ).mappings().one()
        assert row["pollutant"] == "COD"
        assert row["metric"] == "最高允许浓度"
    finally:
        await _cleanup(invalid_id)
        await _cleanup(modify_id)


async def test_discard_resolves_an_open_conflict():
    indicator_id = await _create_indicator(conflict_state="unresolved", conflict_values={"a": 1})
    try:
        result = await review_standard_indicator(
            indicator_id=indicator_id,
            action="discard",
            operator="review-tester",
            note="冲突候选整体废弃",
        )
        assert result["review_state"] == "discarded"
        assert result["conflict_state"] == "resolved"
    finally:
        await _cleanup(indicator_id)
