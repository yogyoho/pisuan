"""Durable Task 行为单元测试：持久提交、Handler 重建、lease 与终态。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from pisuan.services import task_queue_service, task_service
from pisuan.services.task_service import TaskContext, Tasker, process_task
from pisuan.utils.datetime_utils import format_utc_datetime, utc_now_naive


@pytest.fixture(autouse=True)
def disable_pending_publication(monkeypatch: pytest.MonkeyPatch) -> None:
    """默认隔离任务完成后的下一批发布，专项测试再覆盖它。"""

    async def no_pending_tasks(*, limit: int = 200) -> list[str]:
        return []

    monkeypatch.setattr(task_service, "publish_pending_tasks", no_pending_tasks)


@pytest.fixture(autouse=True)
def isolate_task_cancel_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    """默认让 Redis watcher 保持等待，避免单测访问真实 Redis。"""

    async def wait_forever(_task_id: str, poll_interval_seconds: float = 0.5) -> bool:
        await asyncio.Event().wait()
        return True

    async def noop(_task_id: str) -> None:
        return None

    monkeypatch.setattr(task_service, "wait_for_task_cancel_signal", wait_forever)
    monkeypatch.setattr(task_service, "publish_task_cancel_signal", noop)
    monkeypatch.setattr(task_service, "clear_task_cancel_signal", noop)


class FakeRecord(SimpleNamespace):
    def to_dict(self) -> dict[str, Any]:
        data = vars(self).copy()
        for key in ("created_at", "updated_at", "started_at", "completed_at", "heartbeat_at", "lease_expires_at"):
            data[key] = format_utc_datetime(data.get(key))
        return data


def make_record(**overrides) -> FakeRecord:
    now = utc_now_naive()
    data = {
        "id": "task-1",
        "name": "demo",
        "type": "demo",
        "status": "pending",
        "progress": 0.0,
        "message": "等待执行",
        "payload": {},
        "result": None,
        "error": None,
        "cancel_requested": 0,
        "handler_version": 1,
        "dedupe_key": None,
        "attempt_count": 0,
        "worker_id": None,
        "heartbeat_at": None,
        "lease_expires_at": None,
        "timeout_seconds": 60.0,
        "created_at": now,
        "updated_at": now,
        "started_at": None,
        "completed_at": None,
    }
    data.update(overrides)
    return FakeRecord(**data)


class FakeRepo:
    """实现 Task Service 单元测试所需的持久边界。"""

    def __init__(self, record: FakeRecord | None = None):
        self.record = record
        self.events: list[str] = []
        self.updates: list[dict[str, Any]] = []
        self.finish_calls: list[dict[str, Any]] = []
        self.claim_allowed = True
        self.live_owner = True
        self.renew_error: Exception | None = None
        self.release_calls: list[str] = []

    async def create(self, task_id: str, data: dict[str, Any]):
        self.events.append("persist")
        if self.record is not None and self.record.dedupe_key == data.get("dedupe_key"):
            return self.record, False
        self.record = make_record(id=task_id, **data)
        return self.record, True

    async def get_by_id(self, task_id: str):
        return self.record if self.record and self.record.id == task_id else None

    async def list(self, status=None, limit=100):
        if self.record is None or (status and self.record.status != status):
            return []
        return [self.record]

    async def claim(self, task_id: str, *, worker_id: str, lease_seconds: float, max_running: int | None = None):
        if not self.claim_allowed or self.record is None or self.record.status != "pending":
            return self.record, False
        now = utc_now_naive()
        self.record.status = "running"
        self.record.worker_id = worker_id
        self.record.lease_expires_at = now + timedelta(seconds=lease_seconds)
        self.record.heartbeat_at = now
        self.record.attempt_count += 1
        return self.record, True

    async def check_control(self, task_id: str, *, worker_id: str):
        return self.live_owner, bool(self.record.cancel_requested if self.record else False)

    async def renew_lease(self, task_id: str, *, worker_id: str, lease_seconds: float):
        if self.renew_error is not None:
            raise self.renew_error
        return self.live_owner, bool(self.record.cancel_requested if self.record else False)

    async def update_owned(self, task_id: str, *, worker_id: str, data: dict[str, Any]):
        if not self.live_owner or self.record is None or self.record.worker_id != worker_id:
            return False
        self.updates.append(data)
        for key, value in data.items():
            setattr(self.record, key, value)
        return True

    async def finish_owned(self, task_id: str, *, worker_id: str, **data):
        if not self.live_owner or self.record is None or self.record.worker_id != worker_id:
            return False
        self.finish_calls.append(data)
        self.record.status = data["status"]
        self.record.message = data["message"]
        if "result" in data:
            self.record.result = data["result"]
        self.record.error = data.get("error")
        self.record.worker_id = None
        if data.get("before_finish") is not None:
            await data["before_finish"](None, self.record)
        return True

    async def release_interrupted_owner(self, task_id: str, *, worker_id: str, error: str, before_fail=None):
        self.release_calls.append(error)
        self.record.status = "failed"
        self.record.error = error
        return self.record.status

    async def request_cancel(self, task_id: str, *, before_cancel=None):
        if self.record is None or self.record.status in {"success", "failed", "cancelled"}:
            return None
        self.record.cancel_requested = 1
        if self.record.status == "pending":
            if before_cancel is not None:
                await before_cancel(None, self.record)
            self.record.status = "cancelled"
        return self.record

    async def delete_terminal(self, task_id: str):
        if self.record and self.record.status in {"success", "failed", "cancelled"}:
            self.record = None
            return True
        return False


@dataclass
class FakeDefinition:
    handler: Any
    cancel_handler: Any = None
    version: int = 1

    def load_handler(self):
        return self.handler

    def load_success_handler(self):
        return None

    def load_failure_handler(self):
        return None

    def load_cancel_handler(self):
        return self.cancel_handler


async def test_arq_publication_uses_fresh_messages_instead_of_stale_job_lock(monkeypatch):
    calls = []

    class Pool:
        async def enqueue_job(self, *args, **kwargs):
            calls.append((args, kwargs))

    async def pool():
        return Pool()

    monkeypatch.setattr(task_queue_service, "get_arq_pool", pool)

    await task_queue_service.publish_task("task-1")

    assert calls == [(("process_task", "task-1"), {})]


async def test_task_cancel_publication_failure_keeps_redis_best_effort(monkeypatch):
    async def unavailable_client():
        raise ConnectionError("redis unavailable")

    monkeypatch.setattr(task_queue_service, "get_redis_client", unavailable_client)

    await task_queue_service.publish_task_cancel_signal("task-1")


async def test_task_cancel_wait_returns_on_redis_signal(monkeypatch):
    async def signal_present(_task_id: str):
        return True

    monkeypatch.setattr(task_queue_service, "_read_task_cancel_signal", signal_present)

    assert await task_queue_service.wait_for_task_cancel_signal("task-1", poll_interval_seconds=0) is True


async def test_cancel_task_publishes_signal_after_postgres_cancel(monkeypatch):
    """PG 取消提交后才发布 Redis 唤醒信号，避免 watcher 读到未落库的取消。"""
    record = make_record(status="running", worker_id="worker-1")
    repo = FakeRepo(record)
    tasker = Tasker()
    tasker._repo = repo
    observed: list[tuple[str, int]] = []

    async def publish(task_id: str) -> None:
        observed.append((task_id, repo.record.cancel_requested))

    monkeypatch.setattr(task_service, "get_failure_task_definition", lambda *_args: FakeDefinition(None))
    monkeypatch.setattr(task_service, "publish_task_cancel_signal", publish)

    cancelled = await tasker.cancel_task(record.id)

    assert cancelled is not None
    assert observed == [(record.id, 1)]


async def test_pending_cancel_uses_dedicated_hook_without_failure_hook(monkeypatch):
    """取消是显式生命周期边界，不得复用业务失败 hook 推导领域终态。"""
    record = make_record(type="regulation_enrich")
    repo = FakeRepo(record)
    original_request_cancel = repo.request_cancel
    cancel_calls = []
    failure_calls = []
    captured_hooks = []

    async def cancel_hook(_session, _record):
        cancel_calls.append("canceled")

    async def failure_hook(_session, _record, _error):
        failure_calls.append("failed")

    async def request_cancel(task_id, *, before_cancel=None):
        captured_hooks.append(before_cancel)
        result = await original_request_cancel(task_id, before_cancel=before_cancel)
        return result

    repo.request_cancel = request_cancel
    tasker = Tasker()
    tasker._repo = repo
    monkeypatch.setattr(
        task_service,
        "get_failure_task_definition",
        lambda *_args: FakeDefinition(None, cancel_handler=cancel_hook),
    )
    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(
        task_service,
        "get_task_definition",
        lambda *_args: FakeDefinition(failure_hook),
    )

    definition = task_service.get_failure_task_definition(record.type, record.handler_version)
    assert definition.load_cancel_handler() is cancel_hook
    assert definition.load_failure_handler() is None

    cancelled = await tasker.cancel_task(record.id)

    assert cancelled is not None
    assert cancelled.status == "cancelled"
    assert captured_hooks == [cancel_hook]
    assert cancel_calls == ["canceled"]
    assert failure_calls == []


async def test_cancel_task_preserves_legacy_v0_definition_entry(monkeypatch):
    """v0 record 必须继续走既有 legacy definition 兼容入口，cancel hook 仍可生效。"""
    record = make_record(type="regulation_enrich", handler_version=0)
    repo = FakeRepo(record)
    original_request_cancel = repo.request_cancel
    cancel_calls = []

    async def cancel_hook(_session, _record):
        cancel_calls.append("canceled")

    async def request_cancel(task_id, *, before_cancel=None):
        result = await original_request_cancel(task_id, before_cancel=before_cancel)
        return result

    repo.request_cancel = request_cancel
    tasker = Tasker()
    tasker._repo = repo

    def require_legacy_entry(task_type: str, handler_version: int):
        assert (task_type, handler_version) == ("regulation_enrich", 0)
        return FakeDefinition(None, cancel_handler=cancel_hook)

    def get_task_definition_must_not_own_cancel(_task_type, _handler_version):
        raise AssertionError("cancel path must use legacy v0 definition entry")

    monkeypatch.setattr(task_service, "get_failure_task_definition", require_legacy_entry)
    monkeypatch.setattr(task_service, "get_task_definition", get_task_definition_must_not_own_cancel)

    cancelled = await tasker.cancel_task(record.id)

    assert cancelled is not None
    assert cancelled.status == "cancelled"
    assert cancel_calls == ["canceled"]


async def test_cancel_task_unknown_type_raises_unsupported_without_hook(monkeypatch):
    record = make_record(type="missing_task")
    repo = FakeRepo(record)
    tasker = Tasker()
    tasker._repo = repo
    monkeypatch.setattr(
        task_service,
        "get_failure_task_definition",
        lambda *_args: (_ for _ in ()).throw(ValueError("Unknown task type")),
    )

    with pytest.raises(task_service.TaskCancellationUnsupportedError) as caught:
        await tasker.cancel_task(record.id)

    assert caught.value.reason == "unknown_task_type"
    assert repo.record.status == "pending"
    assert repo.record.cancel_requested == 0


async def test_cancel_task_unsupported_version_raises_unsupported_without_hook(monkeypatch):
    record = make_record(type="regulation_enrich", handler_version=2)
    repo = FakeRepo(record)
    tasker = Tasker()
    tasker._repo = repo
    monkeypatch.setattr(
        task_service,
        "get_failure_task_definition",
        lambda *_args: (_ for _ in ()).throw(ValueError("Unsupported handler version")),
    )

    with pytest.raises(task_service.TaskCancellationUnsupportedError) as caught:
        await tasker.cancel_task(record.id)

    assert caught.value.reason == "unsupported_handler_version"
    assert repo.record.status == "pending"
    assert repo.record.cancel_requested == 0


async def test_cancel_watcher_interrupts_blocked_handler_and_marks_cancelled(monkeypatch):
    """Redis 信号到达后不再等下一次心跳，阻塞 handler 立即进入 cancelled 终态。"""
    record = make_record()
    repo = FakeRepo(record)
    started = asyncio.Event()
    stopped = asyncio.Event()
    cancel_calls = []
    failure_calls = []

    async def handler(_context: TaskContext):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    async def cancel_hook(_session, _record):
        cancel_calls.append("canceled")

    async def failure_hook(_session, _record, _error):
        failure_calls.append("failed")

    async def wait_for_started(_task_id: str, poll_interval_seconds: float = 0.5) -> bool:
        await started.wait()
        return True

    monkeypatch.setattr(task_service, "wait_for_task_cancel_signal", wait_for_started)
    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(
        task_service,
        "get_task_definition",
        lambda *_args: FakeDefinition(handler, cancel_handler=cancel_hook),
    )
    monkeypatch.setattr(
        task_service,
        "get_failure_task_definition",
        lambda *_args: FakeDefinition(failure_hook, cancel_handler=cancel_hook),
    )

    await process_task({"worker_id": "worker-1"}, record.id)

    assert stopped.is_set()
    assert repo.record.status == "cancelled"
    assert repo.finish_calls[-1]["status"] == "cancelled"
    assert cancel_calls == ["canceled"]
    assert failure_calls == []


async def test_submit_persists_before_arq_publication(monkeypatch):
    repo = FakeRepo()
    tasker = Tasker()
    tasker._repo = repo

    async def publish(task_id: str):
        assert repo.record is not None
        repo.events.append("publish")
        return True

    monkeypatch.setattr(task_service, "get_task_definition", lambda _task_type: FakeDefinition(None))
    monkeypatch.setattr(task_service, "publish_task", publish)

    task = await tasker.enqueue(name="demo", task_type="demo", payload={"value": 1})

    assert repo.events == ["persist", "publish"]
    assert task.payload == {"value": 1}
    assert task.status == "pending"


async def test_publication_failure_keeps_persisted_pending_intent(monkeypatch):
    repo = FakeRepo()
    tasker = Tasker()
    tasker._repo = repo

    async def fail_publication(*_args):
        raise ConnectionError("redis unavailable")

    monkeypatch.setattr(task_service, "get_task_definition", lambda _task_type: FakeDefinition(None))
    monkeypatch.setattr(task_service, "publish_task", fail_publication)

    task = await tasker.enqueue(name="demo", task_type="demo", payload={"value": 1})

    assert task.status == "pending"
    assert repo.record is not None
    assert repo.record.payload == {"value": 1}


async def test_unique_submit_uses_database_dedupe_and_does_not_republish(monkeypatch):
    repo = FakeRepo()
    tasker = Tasker()
    tasker._repo = repo
    published: list[str] = []

    async def publish(task_id: str):
        published.append(task_id)
        return True

    monkeypatch.setattr(task_service, "get_task_definition", lambda _task_type: FakeDefinition(None))
    monkeypatch.setattr(task_service, "publish_task", publish)

    first, first_created = await tasker.enqueue_unique_by_payload(
        name="demo",
        task_type="demo",
        payload={"kb_id": "kb-1"},
        payload_match={"kb_id": "kb-1"},
    )
    second, second_created = await tasker.enqueue_unique_by_payload(
        name="demo",
        task_type="demo",
        payload={"kb_id": "kb-1"},
        payload_match={"kb_id": "kb-1"},
    )

    assert first_created is True
    assert second_created is False
    assert second.id == first.id
    assert published == [first.id]


async def test_task_context_throttles_progress_and_rejects_lost_lease(monkeypatch):
    record = make_record(status="running", worker_id="owner")
    record.lease_expires_at = utc_now_naive() + timedelta(seconds=30)
    repo = FakeRepo(record)
    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    context = TaskContext(record.id, "owner", {"value": 1})

    await context.set_progress(10)
    await context.set_progress(11, "第二步")
    await context.set_progress(12)

    assert context.payload == {"value": 1}
    assert [update["progress"] for update in repo.updates] == [10, 11]
    assert repo.updates[-1]["message"] == "第二步"

    repo.live_owner = False
    with pytest.raises(asyncio.CancelledError, match="lease was lost"):
        await context.set_message("迟到更新")


async def test_task_context_tracks_messages_written_outside_progress_updates(monkeypatch):
    record = make_record(status="running", worker_id="owner")
    repo = FakeRepo(record)
    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    context = TaskContext(record.id, "owner")

    await context.set_progress(10, "A")
    await context.set_message("B")
    await context.set_progress(11, "A")

    assert repo.updates == [
        {"progress": 10.0, "message": "A"},
        {"message": "B"},
        {"progress": 11.0, "message": "A"},
    ]


async def test_process_task_rebuilds_handler_and_persists_success(monkeypatch):
    record = make_record(payload={"value": 7})
    repo = FakeRepo(record)
    seen: list[int] = []

    async def handler(context: TaskContext):
        seen.append(context.payload["value"])
        await context.set_progress(50, "执行中")
        return {"ok": True}

    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(task_service, "get_task_definition", lambda *_args: FakeDefinition(handler))

    await process_task({"worker_id": "worker-1"}, record.id)

    assert seen == [7]
    assert repo.record.status == "success"
    assert repo.finish_calls[-1]["result"] == {"ok": True}
    assert repo.record.attempt_count == 1


async def test_process_task_terminal_hook_error_does_not_retry_failure_hook(monkeypatch):
    """进入 owned 终态化后，外层不得再次调用 failure hook。"""
    record = make_record()
    repo = FakeRepo(record)
    success_calls = []
    failure_calls = []

    async def handler(_context: TaskContext):
        return {"ok": True}

    async def actual_success_hook(_session, _record, **_kwargs):
        success_calls.append("success")
        raise RuntimeError("success hook exploded")

    async def failure_hook(_session, _record, _error):
        failure_calls.append("failure")

    class FailureFakeDefinition(FakeDefinition):
        def load_success_handler(self):
            return actual_success_hook

        def load_failure_handler(self):
            return failure_hook

    async def finish_owned(task_id, *, worker_id, **data):
        assert data["before_finish"] is not None
        try:
            await data["before_finish"](None, record, result={"ok": True})
        except RuntimeError as exc:
            record.status = "failed"
            record.error = str(exc)
            raise RuntimeError("owned terminalization reported hook failure") from exc
        record.status = "failed"
        record.error = "success hook exploded"
        raise RuntimeError("owned terminalization reported hook failure")

    repo.finish_owned = finish_owned
    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(
        task_service,
        "get_task_definition",
        lambda *_args: FailureFakeDefinition(handler),
    )

    await process_task({"worker_id": "worker-1"}, record.id)

    assert success_calls == ["success"]
    assert failure_calls == []
    assert record.status == "failed"
    assert record.error == "success hook exploded"


async def test_process_task_uses_failure_hook_when_success_hook_cannot_load(monkeypatch):
    record = make_record(type="dataset_generation")
    repo = FakeRepo(record)
    failure_calls: list[str] = []

    async def failure_hook(_session, _record, error: str):
        failure_calls.append(error)

    class BrokenSuccessDefinition(FakeDefinition):
        def load_success_handler(self):
            raise ImportError("success hook missing")

        def load_failure_handler(self):
            return failure_hook

    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(task_service, "get_task_definition", lambda *_args: BrokenSuccessDefinition(None))

    await process_task({"worker_id": "worker-1"}, record.id)

    assert repo.record.status == "failed"
    assert repo.finish_calls[-1]["message"] == "任务 Handler 无法加载"
    before_finish = repo.finish_calls[-1]["before_finish"]
    assert before_finish is not None
    assert failure_calls == ["success hook missing"]


async def test_process_task_republishes_pending_tasks_after_slot_release(monkeypatch):
    record = make_record()
    repo = FakeRepo(record)
    publication_limits: list[int] = []

    async def handler(_context: TaskContext):
        return {"ok": True}

    async def publish_pending(*, limit: int = 200) -> list[str]:
        publication_limits.append(limit)
        return []

    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(task_service, "get_task_definition", lambda *_args: FakeDefinition(handler))
    monkeypatch.setattr(task_service, "publish_pending_tasks", publish_pending)

    await process_task({"worker_id": "worker-1"}, record.id)

    assert publication_limits == [task_service.DURABLE_TASK_MAX_RUNNING]


async def test_duplicate_delivery_cannot_execute_without_claim(monkeypatch):
    record = make_record(status="running", worker_id="other-owner")
    repo = FakeRepo(record)
    repo.claim_allowed = False
    called = False

    async def handler(context: TaskContext):
        nonlocal called
        called = True

    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(task_service, "get_task_definition", lambda *_args: FakeDefinition(handler))

    await process_task({"worker_id": "worker-1"}, record.id)

    assert called is False
    assert repo.finish_calls == []


async def test_heartbeat_error_cancels_handler_as_lost_lease(monkeypatch):
    record = make_record(timeout_seconds=1)
    repo = FakeRepo(record)
    repo.renew_error = ConnectionError("database unavailable")
    observed_reason: list[str | None] = []

    async def handler(context: TaskContext):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            observed_reason.append(context.cancellation_reason)
            raise

    monkeypatch.setattr(task_service, "TASK_HEARTBEAT_SECONDS", 0)
    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(task_service, "get_task_definition", lambda *_args: FakeDefinition(handler))

    await process_task({"worker_id": "worker-1"}, record.id)

    assert observed_reason == ["lease_lost"]
    assert repo.finish_calls == []


async def test_parent_job_cancellation_waits_for_handler_exit(monkeypatch):
    record = make_record()
    repo = FakeRepo(record)
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def handler(context: TaskContext):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(task_service, "get_task_definition", lambda *_args: FakeDefinition(handler))

    job = asyncio.create_task(process_task({"worker_id": "worker-1"}, record.id))
    await started.wait()
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job

    assert stopped.is_set()
    assert repo.release_calls == ["worker_shutdown: worker 停止时任务中断"]


async def test_process_task_timeout_persists_failed_terminal(monkeypatch):
    record = make_record(timeout_seconds=0.01)
    repo = FakeRepo(record)

    observed_reason: list[str | None] = []

    async def handler(context: TaskContext):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            observed_reason.append(context.cancellation_reason)
            raise

    monkeypatch.setattr(task_service, "TaskRepository", lambda: repo)
    monkeypatch.setattr(task_service, "get_task_definition", lambda *_args: FakeDefinition(handler))

    await process_task({"worker_id": "worker-1"}, record.id)

    assert repo.record.status == "failed"
    assert observed_reason == ["timeout"]
    assert repo.finish_calls[-1]["message"] == "任务执行超时"
    assert "0.01-second" in repo.finish_calls[-1]["error"]


async def test_pending_cancel_becomes_terminal_without_worker(monkeypatch):
    repo = FakeRepo(make_record())
    tasker = Tasker()
    tasker._repo = repo

    monkeypatch.setattr(task_service, "get_failure_task_definition", lambda *_args: FakeDefinition(None))
    task = await tasker.cancel_task("task-1")

    assert task is not None
    assert task.status == "cancelled"
    assert task.cancel_requested is True
    assert await tasker.delete_task("task-1") is True


async def test_unknown_nonlegacy_handler_version_does_not_run_current_failure_hook(monkeypatch):
    record = make_record(type="knowledge_parse", handler_version=2)
    repo = FakeRepo(record)
    tasker = Tasker()
    tasker._repo = repo
    cancel_calls: list[str] = []

    async def cancel_hook(_record):
        cancel_calls.append("called")

    def get_failure_definition(_task_type: str, handler_version: int):
        if handler_version != 1:
            raise ValueError("unsupported version")
        return FakeDefinition(None)

    monkeypatch.setattr(task_service, "get_task_definition", get_failure_definition)
    monkeypatch.setattr(FakeDefinition, "load_failure_handler", lambda _self: cancel_hook)

    with pytest.raises(task_service.TaskCancellationUnsupportedError) as caught:
        await tasker.cancel_task(record.id)

    assert caught.value.reason == "unsupported_handler_version"
    assert cancel_calls == []
    assert record.cancel_requested == 0


def test_task_timeout_accepts_existing_values_above_24_hours():
    assert Tasker(default_timeout_seconds=172800.0)._resolve_timeout_seconds(None) == 172800.0


def test_task_timeout_override_cannot_exceed_worker_default():
    tasker = Tasker(default_timeout_seconds=60.0)

    assert tasker._resolve_timeout_seconds(30.0) == 30.0
    with pytest.raises(ValueError, match="cannot exceed the worker default"):
        tasker._resolve_timeout_seconds(61.0)
