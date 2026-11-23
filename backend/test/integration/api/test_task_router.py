"""
Integration tests for the task management router.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import text

import httpx
from pisuan.storage.postgres.manager import pg_manager
from pisuan.storage.postgres.models_business import TaskRecord
from pisuan.services import task_service as task_service_module
from pisuan.utils.datetime_utils import utc_now_naive
from server.main import app
from server.utils.auth_middleware import get_admin_user
pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture
async def admin_client(monkeypatch: pytest.MonkeyPatch):
    """Expose the real task router with only admin identity supplied locally."""
    async with pg_manager.get_async_session_context() as session:
        admin_operator_id = (
            await session.execute(text("SELECT id FROM users WHERE role = 'superadmin' ORDER BY id LIMIT 1"))
        ).scalar_one()

    async def provide_admin():
        return type(
            "AdminUser",
            (),
            {
                "id": admin_operator_id,
                "uid": "task-router-admin",
                "username": "task-router-admin",
                "department_id": "task-router-admin",
                "role": "superadmin",
            },
        )()

    async def suppress_task_publication(task_id: str) -> None:
        return None

    app.dependency_overrides[get_admin_user] = provide_admin
    monkeypatch.setattr(task_service_module, "publish_task", suppress_task_publication)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.pop(get_admin_user, None)


async def test_task_routes_require_admin(test_client, standard_user):
    """Non-admin users should be blocked from accessing task APIs."""
    headers = standard_user["headers"]

    list_response = await test_client.get("/api/tasks", headers=headers)
    assert list_response.status_code == 403

    detail_response = await test_client.get("/api/tasks/some-task", headers=headers)
    assert detail_response.status_code == 403

    cancel_response = await test_client.post("/api/tasks/some-task/cancel", headers=headers)
    assert cancel_response.status_code == 403


async def test_admin_can_list_tasks(test_client, admin_headers):
    """Admin should receive a well-formed task list payload."""
    response = await test_client.get("/api/tasks", headers=admin_headers)
    assert response.status_code == 200, response.text

    payload = response.json()
    assert "tasks" in payload
    assert isinstance(payload["tasks"], list)
    assert "summary" in payload
    assert isinstance(payload["summary"], dict)


async def test_cancel_unknown_task_returns_client_error(admin_client: httpx.AsyncClient):
    """Cancelling a non-existent task should surface a 404 response."""
    response = await admin_client.post("/api/tasks/not-real/cancel")
    assert response.status_code == 404, response.text


async def test_cancel_unsupported_task_returns_conflict_and_is_non_mutating(admin_client: httpx.AsyncClient):
    """Unsupported cancel capability must fail closed without touching task state."""
    task_id = uuid.uuid4().hex
    async with pg_manager.get_async_session_context() as session:
        session.add(
            TaskRecord(
                id=task_id,
                name="unsupported cancel",
                type="knowledge_parse",
                status="pending",
                message="waiting",
                handler_version=2,
                created_at=utc_now_naive(),
                updated_at=utc_now_naive(),
            )
        )

    try:
        response = await admin_client.post(f"/api/tasks/{task_id}/cancel")
        assert response.status_code == 409, response.text
        assert response.json()["detail"] == "Task cancellation is not supported for this handler version"

        detail = await admin_client.get(f"/api/tasks/{task_id}")
        assert detail.status_code == 200, detail.text
        payload = detail.json()["task"]
        assert payload["status"] == "pending"
        assert payload["cancel_requested"] is False

        async with pg_manager.get_async_session_context() as session:
            state = (
                await session.execute(
                    text("SELECT status, cancel_requested FROM tasks WHERE id = :task_id"),
                    {"task_id": task_id},
                )
            ).mappings().one()
        assert state["status"] == "pending"
        assert state["cancel_requested"] == 0
    finally:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(text("DELETE FROM tasks WHERE id = :task_id"), {"task_id": task_id})


async def test_enqueue_document_creates_task(
    test_client,
    admin_headers,
):
    """Trigger knowledge ingestion to ensure a task record is materialised."""
    create_response = await test_client.post(
        "/api/knowledge/databases",
        json={
            "database_name": f"pytest_task_router_{uuid.uuid4().hex[:8]}",
            "description": "Task router integration test",
            "embedding_model_spec": "siliconflow-cn:Pro/BAAI/bge-m3",
            "kb_type": "milvus",
            "additional_params": {},
        },
        headers=admin_headers,
    )
    assert create_response.status_code == 200, create_response.text
    kb_id = create_response.json()["kb_id"]

    try:
        upload_response = await test_client.post(
            "/api/knowledge/files/upload",
            params={"kb_id": kb_id},
            files={
                "file": (
                    f"pytest_task_{uuid.uuid4().hex[:8]}.txt",
                    b"task router integration test",
                    "text/plain",
                )
            },
            headers=admin_headers,
        )
        assert upload_response.status_code == 200, upload_response.text
        upload_payload = upload_response.json()
        file_path = upload_payload["file_path"]

        enqueue_response = await test_client.post(
            f"/api/knowledge/databases/{kb_id}/documents",
            json={
                "items": [file_path],
                "params": {
                    "content_type": "file",
                    "content_hashes": {file_path: upload_payload["content_hash"]},
                    "file_sizes": {file_path: upload_payload["size"]},
                },
            },
            headers=admin_headers,
        )
        assert enqueue_response.status_code == 200, enqueue_response.text

        enqueue_payload = enqueue_response.json()
        assert enqueue_payload.get("status") == "queued"
        task_id = enqueue_payload.get("task_id")
        assert task_id, "Knowledge ingestion did not return a task_id"

        # The task should be queryable immediately after enqueueing.
        detail_response = await test_client.get(f"/api/tasks/{task_id}", headers=admin_headers)
        assert detail_response.status_code == 200, detail_response.text
        detail_payload = detail_response.json().get("task", {})
        assert detail_payload.get("id") == task_id
        assert detail_payload.get("status") in {"queued", "pending", "running", "failed", "success", "cancelled"}

        # Ensure the task surfaces in the list endpoint within a short window.
        for _ in range(10):
            list_response = await test_client.get("/api/tasks", headers=admin_headers)
            assert list_response.status_code == 200, list_response.text
            all_tasks = list_response.json().get("tasks", [])
            if any(entry.get("id") == task_id for entry in all_tasks):
                break
            await asyncio.sleep(0.2)
        else:
            pytest.fail("Task did not appear in list endpoint within timeout window")

        # Poll for successful worker completion, then independently read the persisted file result.
        detail_payload = {}
        for _ in range(120):
            detail_response = await test_client.get(f"/api/tasks/{task_id}", headers=admin_headers)
            assert detail_response.status_code == 200, detail_response.text
            detail_payload = detail_response.json().get("task", {})
            task_status = detail_payload.get("status")
            if task_status in {"success", "failed", "cancelled"}:
                break
            await asyncio.sleep(0.5)
        else:
            pytest.fail("Task did not reach a terminal status within timeout window")

        assert task_status == "success", detail_payload
        result = detail_payload.get("result") or {}
        assert result.get("failed") == 0, result
        assert len(result.get("items") or []) == 1, result
        file_id = result["items"][0].get("file_id")
        assert file_id, result

        file_response = await test_client.get(
            f"/api/knowledge/databases/{kb_id}/documents/{file_id}/basic",
            headers=admin_headers,
        )
        assert file_response.status_code == 200, file_response.text
        file_payload = file_response.json()
        file_meta = file_payload.get("meta") or file_payload
        assert file_meta.get("file_id") == file_id
        assert file_meta.get("status") == "parsed", file_payload
        assert file_meta.get("markdown_file"), file_payload
    finally:
        await test_client.delete(f"/api/knowledge/databases/{kb_id}", headers=admin_headers)
