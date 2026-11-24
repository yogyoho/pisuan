"""Batch regulation enrichment API contract against real PostgreSQL and HTTP routing."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from pisuan.config.options import invalidate_option_cache, system_options, update_option_value
from pisuan.extensions.regulation_library import enrichment_service
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.services import task_service
from pisuan.services.task_service import Tasker
from pisuan.storage.postgres.manager import pg_manager
from pisuan.storage.postgres.models_knowledge import KnowledgeFile
from server.main import app
from server.utils.auth_middleware import get_admin_user

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture
async def admin_client(monkeypatch: pytest.MonkeyPatch):
    """Expose the real API with only authentication replaced by a deterministic admin."""

    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        admin_operator_id = (
            await session.execute(text("SELECT id FROM users WHERE role = 'superadmin' ORDER BY id LIMIT 1"))
        ).scalar_one()

    async def provide_admin() -> Any:
        return SimpleNamespace(
            username="batch-api-tester",
            uid="batch-api-tester",
            id=admin_operator_id,
            department_id="batch-api-test-department",
            role="superadmin",
        )

    async def suppress_task_publication(task_id: str) -> None:
        return None

    async def suppress_pending_republish(*, limit: int = 200) -> list[str]:
        return []

    app.dependency_overrides[get_admin_user] = provide_admin
    monkeypatch.setattr(task_service, "publish_task", suppress_task_publication)
    monkeypatch.setattr(task_service, "publish_pending_tasks", suppress_pending_republish)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.pop(get_admin_user, None)


@pytest.fixture
async def batch_environment(admin_client: httpx.AsyncClient):
    """Bind an isolated knowledge base and restore the deployment's previous binding."""
    await ensure_schema()
    previous_kb_id = await enrichment_service.get_bound_kb_id()
    database_name = f"pytest_regulation_batch_{uuid.uuid4().hex[:12]}"
    response = await admin_client.post(
        "/api/knowledge/databases",
        json={
            "database_name": database_name,
            "description": "Batch regulation API integration",
            "embedding_model_spec": "siliconflow-cn:Pro/BAAI/bge-m3",
            "kb_type": "milvus",
            "additional_params": {},
        },
    )
    assert response.status_code == 200, response.text
    knowledge_base = response.json()
    kb_id = knowledge_base["kb_id"]
    await enrichment_service.bind_kb(kb_id, "batch-api-tester")

    async def add_file(filename: str) -> str:
        file_id = uuid.uuid4().hex
        async with pg_manager.get_async_session_context() as session:
            session.add(
                KnowledgeFile(
                    file_id=file_id,
                    kb_id=kb_id,
                    filename=filename,
                    original_filename=filename,
                    file_type="txt",
                    status="indexed",
                    is_folder=False,
                    created_by="batch-api-tester",
                )
            )
            await session.commit()
        return file_id

    try:
        environment = {
            "kb_id": kb_id,
            "add_file": add_file,
            "task_ids": [],
            "run_ids": [],
            "attempted_task_ids": [],
        }
        yield environment
    finally:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(
                text("DELETE FROM regulation_pdf_extract_jobs WHERE kb_id = :kb_id"),
                {"kb_id": kb_id},
            )
            if environment["task_ids"] or environment["attempted_task_ids"]:
                await session.execute(
                    text("DELETE FROM tasks WHERE id = ANY(:task_ids)"),
                    {"task_ids": [*environment["task_ids"], *environment["attempted_task_ids"]]},
                )
                await session.commit()
            await session.execute(
                text("DELETE FROM regulation_enrich_runs WHERE kb_id = :kb_id"),
                {"kb_id": kb_id},
            )
            await session.commit()
        if previous_kb_id:
            await enrichment_service.bind_kb(previous_kb_id, "batch-api-tester")
        else:
            async with pg_manager.get_async_session_context() as session:
                await update_option_value(
                    session,
                    system_options.key,
                    {"regulation_library_kb_id": ""},
                    "batch-api-tester",
                )
                await session.commit()
            await invalidate_option_cache(system_options.key)
        response = await admin_client.delete(f"/api/knowledge/databases/{kb_id}")
        assert response.status_code == 200, response.text


async def test_batch_jobs_unauthenticated_request_returns_401(admin_client: httpx.AsyncClient):
    """The batch endpoint inherits the admin dependency without route-level bypass."""
    previous_override = app.dependency_overrides.pop(get_admin_user)
    try:
        response = await admin_client.post(
            "/api/regulation-library/jobs",
            json={"file_ids": [uuid.uuid4().hex]},
        )
    finally:
        app.dependency_overrides[get_admin_user] = previous_override
    assert response.status_code == 401


async def test_batch_job_routes_require_admin(admin_client: httpx.AsyncClient):
    """A real authenticated non-admin token is rejected on every job route."""
    username = f"pytest_b_{uuid.uuid4().hex[:8]}"
    password = f"Pw!{uuid.uuid4().hex[:8]}"
    department_response = await admin_client.get("/api/departments")
    assert department_response.status_code == 200, department_response.text
    departments = department_response.json()
    assert departments

    create_response = await admin_client.post(
        "/api/auth/users",
        json={
            "username": username,
            "password": password,
            "role": "user",
            "department_id": departments[0]["id"],
        },
    )
    assert create_response.status_code == 200, create_response.text
    user = create_response.json()
    login_response = await admin_client.post(
        "/api/auth/token",
        data={"username": user["uid"], "password": password},
    )
    assert login_response.status_code == 200, login_response.text
    headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
    previous_override = app.dependency_overrides.pop(get_admin_user)
    try:
        create_job = await admin_client.post(
            "/api/regulation-library/jobs",
            json={"file_ids": [uuid.uuid4().hex]},
            headers=headers,
        )
        list_jobs = await admin_client.get("/api/regulation-library/jobs", headers=headers)
        cancel_job = await admin_client.post(
            f"/api/regulation-library/jobs/{uuid.uuid4().hex}/cancel",
            headers=headers,
        )
    finally:
        app.dependency_overrides[get_admin_user] = previous_override

    assert create_job.status_code == 403
    assert list_jobs.status_code == 403
    assert cancel_job.status_code == 403

    delete_response = await admin_client.delete(f"/api/auth/users/{user['id']}")
    assert delete_response.status_code in {200, 404}


async def test_batch_jobs_rejects_unused_options(admin_client: httpx.AsyncClient):
    """The worker has no options contract, so the API must not silently ignore input."""
    response = await admin_client.post(
        "/api/regulation-library/jobs",
        json={"file_ids": [uuid.uuid4().hex], "options": {"skip_expert_conflict": True}},
    )
    assert response.status_code == 400


async def test_batch_jobs_rejects_empty_file_ids(admin_client: httpx.AsyncClient):
    """Empty input is rejected before resolving files or creating side effects."""
    response = await admin_client.post("/api/regulation-library/jobs", json={"file_ids": []})
    assert response.status_code == 400


async def test_batch_jobs_rejects_explicit_wrong_kb(admin_client: httpx.AsyncClient, batch_environment):
    """An explicit KB must match the single globally bound regulation library."""
    response = await admin_client.post(
        "/api/regulation-library/jobs",
        json={"kb_id": uuid.uuid4().hex, "file_ids": [uuid.uuid4().hex]},
    )
    assert response.status_code == 400


async def test_batch_jobs_rejects_file_without_doc_code(admin_client: httpx.AsyncClient, batch_environment):
    """Both filename and chunk tags must yield a deterministic standard code."""
    file_id = await batch_environment["add_file"]("manual-without-standard-code.txt")
    response = await admin_client.post(
        "/api/regulation-library/jobs",
        json={"file_ids": [file_id]},
    )
    assert response.status_code == 400


async def test_batch_jobs_creates_runs_and_tasks(admin_client: httpx.AsyncClient, batch_environment):
    """Each accepted file gets a queued run and a durable task bound by run_id."""
    file_ids = [
        await batch_environment["add_file"]("gb 12345-2026.txt"),
        await batch_environment["add_file"]("gb 12346-2026.txt"),
    ]
    response = await admin_client.post(
        "/api/regulation-library/jobs",
        json={
            "kb_id": batch_environment["kb_id"],
            "file_ids": file_ids,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["job_id"]
    assert [item["file_id"] for item in payload["tasks"]] == file_ids
    batch_environment["task_ids"].extend(item["task_id"] for item in payload["tasks"])
    batch_environment["run_ids"].extend(item["run_id"] for item in payload["tasks"])

    async with pg_manager.get_async_session_context() as session:
        persisted_count = int(
            await session.scalar(
                text(
                    "SELECT count(*) FROM regulation_enrich_runs "
                    "WHERE kb_id = :kb_id AND task_id = ANY(:task_ids)"
                ),
                {"kb_id": batch_environment["kb_id"], "task_ids": batch_environment["task_ids"]},
            )
            or 0
        )
    assert persisted_count == 2

    jobs = await admin_client.get(
        "/api/regulation-library/jobs",
        params={"kb_id": batch_environment["kb_id"], "status": "pending", "limit": 50},
    )
    assert jobs.status_code == 200, jobs.text
    job_payload = jobs.json()
    assert job_payload["total"] >= 2
    items_by_id = {item["id"]: item for item in job_payload["items"]}
    for created in payload["tasks"]:
        item = items_by_id[created["task_id"]]
        assert item["type"] == "regulation_enrich"
        assert item["status"] == "pending"
        assert item["payload"] == {"run_id": created["run_id"]}
        assert item["run_id"] == created["run_id"]
        assert item["file_id"] == created["file_id"]
        assert item["stage"] == "queued"
        assert item["progress"] == 0
        assert item["processed_tables"] == 0
        assert item["total_tables"] == 0
        assert item["run_status"] == "queued"
        assert item["run_started_at"] is not None
        assert item["run_finished_at"] is None
        assert item["run_error_message"] is None


async def test_document_list_uses_canonical_status_and_filters(admin_client, batch_environment):
    """Document status directly exposes the direct-extraction lifecycle."""
    success_id = await batch_environment["add_file"]("gb 12353-2026.txt")
    queued_id = await batch_environment["add_file"]("gb 12354-2026.txt")
    never_id = await batch_environment["add_file"]("gb 12355-2026.txt")

    success_job_id = uuid.uuid4().hex
    queued_job_id = uuid.uuid4().hex
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_jobs
                    (job_id, task_id, kb_id, file_id, doc_code, doc_name,
                     engine_id, status, total_pages, total_tables, total_clauses,
                     started_at, finished_at, started_by)
                VALUES
                    (:job_id, :task_id, :kb_id, :file_id, 'GB12353-2026', '批量审核测试',
                     'deepseek_ocr', 'success', 6, 2, 11, now(), now(), 'batch-api-tester')
                """
            ),
            {"job_id": success_job_id, "task_id": uuid.uuid4().hex,
             "kb_id": batch_environment["kb_id"], "file_id": success_id},
        )
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_jobs
                    (job_id, task_id, kb_id, file_id, doc_code, doc_name,
                     engine_id, status, started_by)
                VALUES
                    (:job_id, :task_id, :kb_id, :file_id, 'GB12354-2026', '排队测试标准',
                     'deepseek_ocr', 'queued', 'batch-api-tester')
                """
            ),
            {"job_id": queued_job_id, "task_id": uuid.uuid4().hex,
             "kb_id": batch_environment["kb_id"], "file_id": queued_id},
        )
        await session.commit()

    response = await admin_client.get("/api/regulation-library/documents")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert set(payload["summary"]["status_counts"]) == {
        "not_extracted",
        "queued",
        "running",
        "success",
        "partial",
        "failed",
        "conflict",
        "canceled",
    }
    assert payload["summary"]["status_counts"]["queued"] == 1
    assert payload["summary"]["status_counts"]["success"] == 1
    assert payload["summary"]["status_counts"]["not_extracted"] == 1

    by_id = {item["file_id"]: item for item in payload["items"]}
    assert by_id[queued_id]["run_status"] == "queued"
    assert by_id[success_id]["run_status"] == "success"
    assert by_id[success_id]["metrics"] == {"pages": 6, "tables": 2, "indicators": 0, "clauses": 11}
    assert by_id[never_id]["run_status"] == "not_extracted"

    filtered = await admin_client.get(
        "/api/regulation-library/documents", params={"status": "queued"}
    )
    assert filtered.status_code == 200, filtered.text
    assert {item["file_id"] for item in filtered.json()["items"]} == {queued_id}

    filtered = await admin_client.get(
        "/api/regulation-library/documents",
        params={"status": "queued"},
    )
    assert filtered.status_code == 200
    assert [item["file_id"] for item in filtered.json()["items"]] == [queued_id]


async def test_pdf_direct_extract_job_lifecycle(admin_client, batch_environment):
    """Direct PDF extraction gets a durable task and canonical job state."""
    file_id = await batch_environment["add_file"]("gb 12355-2026.txt")
    response = await admin_client.post(
        "/api/regulation-library/pdf-extract/jobs",
        json={"file_ids": [file_id], "doc_codes": {file_id: "GB12355-2026"}},
    )
    assert response.status_code == 200, response.text
    created = response.json()["jobs"][0]
    assert created["status"] == "queued"
    assert created["engine_id"] == "deepseek_ocr"
    batch_environment["task_ids"].append(created["task_id"])

    listed = await admin_client.get("/api/regulation-library/pdf-extract/jobs")
    assert listed.status_code == 200
    assert [item["job_id"] for item in listed.json()["items"]] == [created["job_id"]]

    cancelled = await admin_client.post(
        f"/api/regulation-library/pdf-extract/jobs/{created['job_id']}/cancel"
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["job"]["status"] == "canceled"

    wrong_kb = await admin_client.get(
        "/api/regulation-library/jobs",
        params={"kb_id": uuid.uuid4().hex},
    )
    assert wrong_kb.status_code == 400


async def test_pdf_extract_jobs_roll_back_all_pairs_on_later_failure(
    admin_client: httpx.AsyncClient,
    batch_environment,
    monkeypatch: pytest.MonkeyPatch,
):
    """直连抽取批次中途失败时，已创建的 job 与 durable task 一并回滚，不留已投递孤儿任务。"""
    valid_file_id = await batch_environment["add_file"]("gb 12356-2026.txt")
    invalid_file_id = await batch_environment["add_file"]("manual-without-standard-code.txt")
    attempted_task_ids: list[str] = []
    original_create_in_session = Tasker.create_in_session

    async def record_create_in_session(self, session, **kwargs):
        task = await original_create_in_session(self, session, **kwargs)
        attempted_task_ids.append(task.id)
        return task

    monkeypatch.setattr(Tasker, "create_in_session", record_create_in_session)
    response = await admin_client.post(
        "/api/regulation-library/pdf-extract/jobs",
        json={"file_ids": [valid_file_id, invalid_file_id]},
    )

    assert response.status_code == 400, response.text
    assert attempted_task_ids
    async with pg_manager.get_async_session_context() as session:
        task_count = int(
            await session.scalar(
                text("SELECT count(*) FROM tasks WHERE id = ANY(:task_ids)"),
                {"task_ids": attempted_task_ids},
            )
            or 0
        )
        job_count = int(
            await session.scalar(
                text("SELECT count(*) FROM regulation_pdf_extract_jobs WHERE kb_id = :kb_id"),
                {"kb_id": batch_environment["kb_id"]},
            )
            or 0
        )
    assert task_count == 0
    assert job_count == 0


async def test_batch_jobs_roll_back_all_pairs_on_later_failure(
    admin_client: httpx.AsyncClient,
    batch_environment,
    monkeypatch: pytest.MonkeyPatch,
):
    """A failure after an earlier valid file leaves no committed task/run pair."""
    valid_file_id = await batch_environment["add_file"]("gb 12350-2026.txt")
    invalid_file_id = await batch_environment["add_file"]("manual-without-standard-code.txt")
    original_create = Tasker.create_in_session

    async def record_create_in_session(self, session, **kwargs):
        task = await original_create(self, session, **kwargs)
        batch_environment["attempted_task_ids"].append(task.id)
        return task

    monkeypatch.setattr(Tasker, "create_in_session", record_create_in_session)
    response = await admin_client.post(
        "/api/regulation-library/jobs",
        json={"file_ids": [valid_file_id, invalid_file_id]},
    )

    assert response.status_code == 400
    async with pg_manager.get_async_session_context() as session:
        task_count = int(
            await session.scalar(
                text("SELECT count(*) FROM tasks WHERE id = ANY(:task_ids)"),
                {"task_ids": batch_environment["attempted_task_ids"]},
            )
            or 0
        )
        run_count = int(
            await session.scalar(
                text("SELECT count(*) FROM regulation_enrich_runs WHERE kb_id = :kb_id"),
                {"kb_id": batch_environment["kb_id"]},
            )
            or 0
        )
    assert batch_environment["attempted_task_ids"]
    assert task_count == 0
    assert run_count == 0


async def test_batch_job_cancel_converges_task_and_run(admin_client: httpx.AsyncClient, batch_environment):
    """Pending cancellation uses the dedicated hook to converge the attached run, not the failure path."""
    file_id = await batch_environment["add_file"]("gb 12347-2026.txt")
    response = await admin_client.post(
        "/api/regulation-library/jobs",
        json={"file_ids": [file_id]},
    )
    assert response.status_code == 200, response.text
    created = response.json()["tasks"][0]
    batch_environment["task_ids"].append(created["task_id"])
    batch_environment["run_ids"].append(created["run_id"])

    cancelled = await admin_client.post(f"/api/regulation-library/jobs/{created['task_id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    payload = cancelled.json()
    assert payload["success"] is True
    assert payload["task"]["id"] == created["task_id"]
    assert payload["task"]["status"] == "cancelled"

    run = await enrichment_service.get_enrich_run_by_task_id(created["task_id"])
    assert run is not None
    assert run["run_id"] == created["run_id"]
    assert run["status"] == "canceled"
    assert run["stage"] == "canceled"
    assert run["progress"] == 100
    assert run["cancel_reason"] == "cancelled"


async def test_batch_job_cancel_rejects_non_regulation_and_out_of_kb(
    admin_client: httpx.AsyncClient,
    batch_environment,
):
    """Cancellation is scoped to regulation tasks whose run belongs to the bound KB."""
    missing = await admin_client.post(f"/api/regulation-library/jobs/{uuid.uuid4().hex}/cancel")
    non_regulation_task = await Tasker().enqueue(
        name="pytest non-regulation",
        task_type="domain_factory",
        payload={"not": "regulation"},
    )
    batch_environment["attempted_task_ids"].append(non_regulation_task.id)
    non_regulation = await admin_client.post(
        f"/api/regulation-library/jobs/{non_regulation_task.id}/cancel"
    )

    out_of_kb_run_id = await enrichment_service.start_enrich_run(
        f"outside-{uuid.uuid4().hex}",
        uuid.uuid4().hex,
        "GB 12351-2026",
        "Out of KB",
        "technical_standard",
        "batch-api-tester",
    )
    batch_environment["run_ids"].append(out_of_kb_run_id)
    out_of_kb_task = await Tasker().enqueue(
        name="pytest out-of-kb regulation",
        task_type="regulation_enrich",
        payload={"run_id": out_of_kb_run_id},
    )
    batch_environment["attempted_task_ids"].append(out_of_kb_task.id)
    await enrichment_service.attach_enrich_run_task(
        out_of_kb_run_id,
        task_id=out_of_kb_task.id,
        stage="queued",
        total_tables=0,
    )
    out_of_kb = await admin_client.post(
        f"/api/regulation-library/jobs/{out_of_kb_task.id}/cancel"
    )

    assert missing.status_code == 404
    assert non_regulation.status_code == 404
    assert out_of_kb.status_code == 404


async def test_batch_job_cancel_rejects_unsupported_version_without_state_change(
    admin_client: httpx.AsyncClient,
    batch_environment,
):
    """Unsupported cancel capability is a 409 conflict and must not mutate task/run."""
    file_id = await batch_environment["add_file"]("gb 12352-2026.txt")
    run_id = await enrichment_service.start_enrich_run(
        batch_environment["kb_id"],
        file_id,
        "GB12352-2026",
        "Unsupported cancel",
        "technical_standard",
        "batch-api-tester",
    )
    batch_environment["run_ids"].append(run_id)
    task = await Tasker().enqueue(
        name="unsupported regulation cancel",
        task_type="regulation_enrich",
        payload={"run_id": run_id},
    )
    batch_environment["task_ids"].append(task.id)
    await enrichment_service.attach_enrich_run_task(
        run_id,
        task_id=task.id,
        stage="queued",
        total_tables=0,
    )
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("UPDATE tasks SET handler_version = 2 WHERE id = :task_id"),
            {"task_id": task.id},
        )

    response = await admin_client.post(f"/api/regulation-library/jobs/{task.id}/cancel")
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Task cancellation is not supported for this handler version"

    async with pg_manager.get_async_session_context() as session:
        task_state = (
            await session.execute(
                text("SELECT status, cancel_requested, handler_version FROM tasks WHERE id = :task_id"),
                {"task_id": task.id},
            )
        ).mappings().one()
        run_state = (
            await session.execute(
                text("SELECT status, stage, progress FROM regulation_enrich_runs WHERE run_id = :run_id"),
                {"run_id": run_id},
            )
        ).mappings().one()

    assert task_state["status"] == "pending"
    assert task_state["cancel_requested"] == 0
    assert task_state["handler_version"] == 2
    assert run_state["status"] == "queued"
    assert run_state["stage"] == "queued"
    assert run_state["progress"] == 0


async def test_retry_pdf_extract_failed_pages_creates_page_scoped_job(admin_client, batch_environment):
    """失败页重试：新 queued 任务仅携带失败页,result 记录 retry_of,源任务终态不变。"""
    file_id = await batch_environment["add_file"]("gb 12357-2026.txt")
    source_job_id = uuid.uuid4().hex
    source_task_id = uuid.uuid4().hex
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_jobs
                    (job_id, task_id, kb_id, file_id, doc_code, doc_name, engine_id,
                     status, candidate_pages, result, started_by)
                VALUES
                    (:job_id, :task_id, :kb_id, :file_id, 'GB12357-2026', '重试测试标准',
                     'deepseek_ocr', 'partial', '[1, 2, 3]'::jsonb,
                     '{"failed_pages": [2, 3], "errors": ["第 2 页候选抽取失败"]}'::jsonb,
                     'retry-t')
                """
            ),
            {"job_id": source_job_id, "task_id": source_task_id,
             "kb_id": batch_environment["kb_id"], "file_id": file_id},
        )
        await session.commit()

    response = await admin_client.post(
        f"/api/regulation-library/pdf-extract/jobs/{source_job_id}/retry", json={}
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["retry_pages"] == [2, 3]
    assert payload["source_job_id"] == source_job_id
    assert payload["status"] == "queued"

    async with pg_manager.get_async_session_context() as session:
        new_job = (
            await session.execute(
                text("SELECT * FROM regulation_pdf_extract_jobs WHERE job_id = :job_id"),
                {"job_id": payload["job_id"]},
            )
        ).mappings().one()
        assert new_job["status"] == "queued"
        assert new_job["candidate_pages"] == [2, 3]
        assert new_job["result"]["retry_of"] == source_job_id
        source = (
            await session.execute(
                text("SELECT status FROM regulation_pdf_extract_jobs WHERE job_id = :job_id"),
                {"job_id": source_job_id},
            )
        ).scalar_one()
        assert source == "partial"


async def test_retry_pdf_extract_rejects_success_job(admin_client, batch_environment):
    """成功任务没有失败页可重试：400。"""
    file_id = await batch_environment["add_file"]("gb 12358-2026.txt")
    job_id = uuid.uuid4().hex
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_jobs
                    (job_id, task_id, kb_id, file_id, doc_code, doc_name, engine_id,
                     status, started_by)
                VALUES
                    (:job_id, :task_id, :kb_id, :file_id, 'GB12358-2026', '成功任务',
                     'deepseek_ocr', 'success', 'retry-t')
                """
            ),
            {"job_id": job_id, "task_id": uuid.uuid4().hex,
             "kb_id": batch_environment["kb_id"], "file_id": file_id},
        )
        await session.commit()

    response = await admin_client.post(
        f"/api/regulation-library/pdf-extract/jobs/{job_id}/retry", json={}
    )
    assert response.status_code == 400, response.text
    assert "可重试" in response.text
