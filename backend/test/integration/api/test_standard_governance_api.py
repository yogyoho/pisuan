"""Standard governance bridge read-only API integration tests."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from server.main import app
from server.utils.auth_middleware import get_admin_user
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture
async def admin_client(monkeypatch: pytest.MonkeyPatch):
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        admin_operator_id = (
            await session.execute(text("SELECT id FROM users WHERE role = 'superadmin' ORDER BY id LIMIT 1"))
        ).scalar_one()

    async def provide_admin() -> Any:
        return SimpleNamespace(
            username="governance-api-tester",
            uid="governance-api-tester",
            id=admin_operator_id,
            department_id="governance-api-test-department",
            role="superadmin",
        )

    app.dependency_overrides[get_admin_user] = provide_admin
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.pop(get_admin_user, None)


async def test_governance_snapshot_returns_both_source_contracts(admin_client: httpx.AsyncClient):
    response = await admin_client.get("/api/regulation-library/governance/standards")

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["contracts"]["registry"]["owner"] == "reference_file"
    assert payload["contracts"]["registry"]["path"] == "references/standards_index.json"
    assert payload["contracts"]["indicators"]["owner"] == "postgres"
    assert payload["contracts"]["indicators"]["table"] == "standard_indicators"
    assert payload["summary"]["standards"] == len(payload["standards"])
    assert payload["summary"]["indicators"] == sum(
        len(item["indicators"]) for item in payload["standards"]
    )
    assert payload["summary"]["domain_counts"].keys() <= {"eia", "general"}


async def test_governance_snapshot_filters_rows_not_just_standards(admin_client: httpx.AsyncClient):
    response = await admin_client.get(
        "/api/regulation-library/governance/standards",
        params={"layer": "authority"},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["summary"]["layer_counts"]["authority"] == payload["summary"]["indicators"]
    assert all(
        row["layer"] == "authority"
        for standard in payload["standards"]
        for row in standard["indicators"]
    )


async def test_governance_snapshot_requires_admin(admin_client: httpx.AsyncClient):
    previous_override = app.dependency_overrides.pop(get_admin_user)
    try:
        response = await admin_client.get("/api/regulation-library/governance/standards")
    finally:
        app.dependency_overrides[get_admin_user] = previous_override
    assert response.status_code == 401


async def test_governance_registry_import_is_idempotent(admin_client: httpx.AsyncClient):
    first = await admin_client.post("/api/regulation-library/governance/registry/import")
    assert first.status_code == 200, first.text
    first_payload = first.json()
    assert first_payload["imported"] in {True, False}
    assert first_payload["standard_count"] >= 1

    second = await admin_client.post("/api/regulation-library/governance/registry/import")
    assert second.status_code == 200, second.text
    second_payload = second.json()
    assert second_payload["imported"] is False
    assert second_payload["batch_id"] == first_payload["batch_id"]
    assert second_payload["standard_count"] == first_payload["standard_count"]

    snapshot = await admin_client.get("/api/regulation-library/governance/standards")
    assert snapshot.status_code == 200, snapshot.text
    snapshot_payload = snapshot.json()
    assert snapshot_payload["contracts"]["canonical_registry"]["status"] == "imported"
    registered = [
        item
        for item in snapshot_payload["standards"]
        if item["canonical_status"] == "registered"
    ]
    assert registered
    assert snapshot_payload["summary"]["canonical_registered"] == len(registered)


async def test_governance_registry_import_requires_admin(admin_client: httpx.AsyncClient):
    previous_override = app.dependency_overrides.pop(get_admin_user)
    try:
        response = await admin_client.post("/api/regulation-library/governance/registry/import")
    finally:
        app.dependency_overrides[get_admin_user] = previous_override
    assert response.status_code == 401


async def test_extract_table_retry_requires_admin(admin_client: httpx.AsyncClient):
    previous_override = app.dependency_overrides.pop(get_admin_user)
    try:
        response = await admin_client.post(
            "/api/regulation-library/governance/tables/retry",
            json={"run_id": "missing", "unit_no": "表1"},
        )
    finally:
        app.dependency_overrides[get_admin_user] = previous_override
    assert response.status_code == 401


async def test_extract_table_retry_rejects_non_retriable_state_without_mutation(
    admin_client: httpx.AsyncClient,
):
    response = await admin_client.post(
        "/api/regulation-library/governance/tables/retry",
        json={"run_id": "missing", "unit_no": "表1"},
    )
    assert response.status_code == 400, response.text
    assert "可重试的表格不存在" in response.json()["detail"]


async def test_indicator_review_api_confirms_candidate(admin_client: httpx.AsyncClient):
    indicator_id = "governance-review-api-confirm"
    async with pg_manager.get_async_session_context() as session:
        await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id = :id"), {"id": indicator_id})
        await session.execute(text("DELETE FROM standard_indicators WHERE id = :id"), {"id": indicator_id})
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, doc_name, unit_no, pollutant, metric, limit_value,
                     unit, source, review_state, conflict_state)
                VALUES
                    (:id, 'GOVERNANCE-REVIEW-API', '行级治理 API 测试', '表1',
                     'COD', '最高允许浓度', 1.0, 'mg/L', 'enrich', 'active', 'none')
                """
            ),
            {"id": indicator_id},
        )

    try:
        response = await admin_client.post(
            f"/api/regulation-library/indicators/{indicator_id}/review",
            json={"action": "confirm", "updates": {}, "note": "HTTP 契约确认"},
        )

        assert response.status_code == 200, response.text
        assert response.json()["review_state"] == "confirmed"
        assert response.json()["layer"] == "reviewed"
    finally:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id = :id"), {"id": indicator_id})
            await session.execute(text("DELETE FROM standard_indicators WHERE id = :id"), {"id": indicator_id})


async def test_indicator_review_api_rejects_expert_row(admin_client: httpx.AsyncClient):
    indicator_id = "governance-review-api-expert"
    async with pg_manager.get_async_session_context() as session:
        await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id = :id"), {"id": indicator_id})
        await session.execute(text("DELETE FROM standard_indicators WHERE id = :id"), {"id": indicator_id})
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, doc_name, unit_no, pollutant, metric, limit_value,
                     unit, source, review_state, conflict_state)
                VALUES
                    (:id, 'GOVERNANCE-REVIEW-API', '行级治理 API 测试', '表1',
                     'COD', '最高允许浓度', 1.0, 'mg/L', 'expert', 'active', 'none')
                """
            ),
            {"id": indicator_id},
        )

    try:
        response = await admin_client.post(
            f"/api/regulation-library/indicators/{indicator_id}/review",
            json={"action": "discard", "updates": {}, "note": "expert 保护"},
        )

        assert response.status_code == 400
        assert "expert 行" in response.json()["detail"]
    finally:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id = :id"), {"id": indicator_id})
            await session.execute(text("DELETE FROM standard_indicators WHERE id = :id"), {"id": indicator_id})


async def test_indicator_review_api_requires_admin(admin_client: httpx.AsyncClient):
    indicator_id = "governance-review-api-unauthorized"
    previous_override = app.dependency_overrides.pop(get_admin_user)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"/api/regulation-library/indicators/{indicator_id}/review",
                json={"action": "confirm", "updates": {}, "note": ""},
            )
        assert response.status_code == 401
    finally:
        app.dependency_overrides[get_admin_user] = previous_override


async def test_governance_snapshot_exposes_unresolved_conflict_state(
    admin_client: httpx.AsyncClient,
):
    indicator_id = "governance-conflict-ui-contract"
    async with pg_manager.get_async_session_context() as session:
        await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id = :id"), {"id": indicator_id})
        await session.execute(text("DELETE FROM standard_indicators WHERE id = :id"), {"id": indicator_id})
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, doc_name, unit_no, pollutant, metric, limit_value,
                     unit, source, review_state, conflict_state)
                VALUES
                    (:id, 'GOVERNANCE-CONTRACT-UI', '治理冲突投影测试', '表1',
                     '冲突污染物', '最高允许浓度', 1.0, 'mg/L', 'enrich', 'active', 'unresolved')
                """
            ),
            {"id": indicator_id},
        )

    try:
        response = await admin_client.get(
            "/api/regulation-library/governance/standards",
            params={"keyword": "GOVERNANCE-CONTRACT-UI"},
        )

        assert response.status_code == 200, response.text
        rows = response.json()["standards"][0]["indicators"]
        assert [row["conflict_state"] for row in rows] == ["unresolved"]
        assert [row["layer"] for row in rows] == ["conflict"]
    finally:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id = :id"), {"id": indicator_id})
            await session.execute(text("DELETE FROM standard_indicators WHERE id = :id"), {"id": indicator_id})


async def test_governance_snapshot_projects_discarded_review_state(
    admin_client: httpx.AsyncClient,
):
    indicator_id = "governance-discarded-ui-contract"
    async with pg_manager.get_async_session_context() as session:
        await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id = :id"), {"id": indicator_id})
        await session.execute(text("DELETE FROM standard_indicators WHERE id = :id"), {"id": indicator_id})
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, doc_name, unit_no, pollutant, metric, limit_value,
                     unit, source, review_state, discarded_at, discarded_by, conflict_state)
                VALUES
                    (:id, 'GOVERNANCE-DISCARD-UI', '治理丢弃投影测试', '表1',
                     '丢弃污染物', '最高允许浓度', 1.0, 'mg/L', 'enrich',
                     'discarded', now(), 'governance-api-tester', 'none')
                """
            ),
            {"id": indicator_id},
        )

    try:
        response = await admin_client.get(
            "/api/regulation-library/governance/standards",
            params={"keyword": "GOVERNANCE-DISCARD-UI"},
        )

        assert response.status_code == 200, response.text
        rows = response.json()["standards"][0]["indicators"]
        assert [row["review_state"] for row in rows] == ["discarded"]
        assert [row["layer"] for row in rows] == ["discarded"]
        assert [row["discarded_by"] for row in rows] == ["governance-api-tester"]
    finally:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(text("DELETE FROM standard_indicator_reviews WHERE indicator_id = :id"), {"id": indicator_id})
            await session.execute(text("DELETE FROM standard_indicators WHERE id = :id"), {"id": indicator_id})
