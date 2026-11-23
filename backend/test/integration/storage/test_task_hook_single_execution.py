"""finish_owned 终态 hook 的单次执行与异常收敛合同。"""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library import enrichment_service
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.repositories.task_repository import TaskRepository
from pisuan.services import task_service
from pisuan.services.task_registry import TaskHookOutcome
from pisuan.storage.postgres.manager import pg_manager
from pisuan.storage.postgres.models_business import TaskRecord
from pisuan.utils.datetime_utils import utc_now_naive

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture
async def _hook_task():
    await ensure_schema()
    task_id = uuid.uuid4().hex
    yield task_id
    async with pg_manager.get_async_session_context() as session:
        await session.execute(text("DELETE FROM tasks WHERE id = :task_id"), {"task_id": task_id})


async def _create_task(task_id: str, *, status: str = "running", cancel_requested: bool = False):
    async with pg_manager.get_async_session_context() as session:
        session.add(
            TaskRecord(
                id=task_id,
                name="hook contract",
                type="regulation_enrich",
                status=status,
                progress=10,
                message="running",
                payload={"run_id": task_id},
                cancel_requested=1 if cancel_requested else 0,
                handler_version=1,
                worker_id="hook-worker" if status == "running" else None,
                lease_expires_at=utc_now_naive() + timedelta(minutes=1) if status == "running" else None,
                started_at=utc_now_naive() if status == "running" else None,
            )
        )


async def _create_run(task_id: str):
    run_id = await enrichment_service.start_enrich_run(
        kb_id=task_id,
        file_id=task_id,
        doc_code=task_id,
        doc_name="hook contract",
        doc_type="technical_standard",
        operator="hook-tester",
    )
    await enrichment_service.attach_enrich_run_task(
        run_id,
        task_id=task_id,
        stage="enrich",
        total_tables=0,
    )
    return run_id


async def test_finish_hook_exception_executes_once_and_converges_task_failed(_hook_task):
    """hook 只能进入 finish_owned 一次；异常由 owner 捕获并收敛 failed。"""
    await _create_task(_hook_task)
    calls = []

    async def throwing_hook(_session, _record):
        calls.append("hook")
        raise RuntimeError("terminal hook exploded")

    completed = await TaskRepository().finish_owned(
        _hook_task,
        worker_id="hook-worker",
        status="success",
        message="任务已完成",
        before_finish=throwing_hook,
    )

    assert completed is True
    assert calls == ["hook"]
    async with pg_manager.get_async_session_context() as session:
        task = (
            await session.execute(
                text("SELECT status, message, error FROM tasks WHERE id = :id"),
                {"id": _hook_task},
            )
        ).mappings().one()
    assert task["status"] == "failed"
    assert task["message"] == "终态 hook 执行失败"
    assert "terminal hook exploded" in task["error"]


async def test_invalid_hook_outcome_is_rejected_before_projection(_hook_task):
    """非法 TaskHookOutcome 在写入前显式失败。"""
    await _create_task(_hook_task)

    async def invalid_hook(_session, _record):
        class InvalidTaskHookOutcome(TaskHookOutcome):
            def __init__(self):
                object.__setattr__(self, "status", "conflict")
                object.__setattr__(self, "message", "invalid projection")

        return InvalidTaskHookOutcome()

    with pytest.raises(ValueError, match="TaskHookOutcome.status 必须是"):
        await TaskRepository().finish_owned(
            _hook_task,
            worker_id="hook-worker",
            status="success",
            message="任务已完成",
            before_finish=invalid_hook,
        )

    async with pg_manager.get_async_session_context() as session:
        task = (
            await session.execute(
                text("SELECT status, progress, worker_id FROM tasks WHERE id = :id"),
                {"id": _hook_task},
            )
        ).mappings().one()
    assert task["status"] == "running"
    assert task["progress"] == 10
    assert task["worker_id"] == "hook-worker"


async def test_process_task_handler_exception_runs_failure_hook_once(_hook_task, monkeypatch):
    """普通 handler 异常进入终态化前保持 false；failure hook 只执行一次。"""
    run_id = await _create_run(_hook_task)
    await _create_task(_hook_task, status="pending")
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("UPDATE regulation_enrich_runs SET task_id = :task_id WHERE run_id = :run_id"),
            {"task_id": _hook_task, "run_id": run_id},
        )

    async def failing_handler(_context):
        raise RuntimeError("handler exploded")

    failure_calls = []

    async def failure_hook(_session, _record, error):
        failure_calls.append(error)
        await enrichment_service.finish_enrich_run_in_session(
            _session,
            run_id,
            "failed",
            error_message=error,
            expected_task_id=_hook_task,
        )
        return TaskHookOutcome(status="failed", message="任务执行失败")

    class FakeProcessDefinition:
        def load_handler(self):
            return failing_handler

        def load_success_handler(self):
            return None

        def load_failure_handler(self):
            return failure_hook

    async def owned_claim(self, task_id, *, worker_id, lease_seconds, max_running, now=None):
        async with pg_manager.get_async_session_context() as session:
            record = await self._lock_task(session, task_id)
            record.status = "running"
            record.worker_id = worker_id
            record.lease_expires_at = utc_now_naive() + timedelta(minutes=10)
            record.started_at = utc_now_naive()
            await session.flush()
        return record, True

    monkeypatch.setattr(task_service.TaskRepository, "claim", owned_claim)
    monkeypatch.setattr(task_service, "get_task_definition", lambda *_args: FakeProcessDefinition())
    await task_service.process_task({"worker_id": "hook-worker"}, _hook_task)

    assert failure_calls == ["handler exploded"]
    async with pg_manager.get_async_session_context() as session:
        task = (
            await session.execute(
                text("SELECT status, error FROM tasks WHERE id = :id"),
                {"id": _hook_task},
            )
        ).mappings().one()
        run = (
            await session.execute(
                text("SELECT status, stage, progress FROM regulation_enrich_runs WHERE run_id = :id"),
                {"id": run_id},
            )
        ).mappings().one()
    assert task["status"] == "failed"
    assert "handler exploded" in task["error"]
    assert run["status"] == "failed"
    assert run["stage"] == "failed"
    assert run["progress"] == 100


async def test_process_task_terminal_hook_exception_runs_once_without_failure_retry(_hook_task, monkeypatch):
    """终态 hook 异常只执行一次；外层不得再调用 failure hook。"""
    run_id = await _create_run(_hook_task)
    await _create_task(_hook_task, status="pending")
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("UPDATE regulation_enrich_runs SET task_id = :task_id WHERE run_id = :run_id"),
            {"task_id": _hook_task, "run_id": run_id},
        )

    async def successful_handler(_context):
        return {"ok": True}

    success_calls = []
    failure_calls = []

    async def success_hook(_session, _record, **_kwargs):
        success_calls.append("success")
        raise RuntimeError("terminal hook exploded")

    async def failure_hook(_session, _record, _error):
        failure_calls.append("failure")

    class FakeTerminalDefinition:
        def load_handler(self):
            return successful_handler

        def load_success_handler(self):
            return success_hook

        def load_failure_handler(self):
            return failure_hook

    async def owned_claim(self, task_id, *, worker_id, lease_seconds, max_running, now=None):
        async with pg_manager.get_async_session_context() as session:
            record = await self._lock_task(session, task_id)
            record.status = "running"
            record.worker_id = worker_id
            record.lease_expires_at = utc_now_naive() + timedelta(minutes=10)
            record.started_at = utc_now_naive()
            await session.flush()
        return record, True

    monkeypatch.setattr(task_service.TaskRepository, "claim", owned_claim)
    monkeypatch.setattr(task_service, "get_task_definition", lambda *_args: FakeTerminalDefinition())
    await task_service.process_task({"worker_id": "hook-worker"}, _hook_task)

    assert success_calls == ["success"]
    assert failure_calls == []
    async with pg_manager.get_async_session_context() as session:
        task = (
            await session.execute(
                text("SELECT status, message, error FROM tasks WHERE id = :id"),
                {"id": _hook_task},
            )
        ).mappings().one()
    assert task["status"] == "failed"
    assert task["message"] == "终态 hook 执行失败"
    assert "terminal hook exploded" in task["error"]
