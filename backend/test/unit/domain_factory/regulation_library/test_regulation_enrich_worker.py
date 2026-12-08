"""regulation_enrich worker 的编排契约与失败收敛单元测试。"""

from __future__ import annotations

import asyncio
import inspect
from types import SimpleNamespace

import pytest

import pisuan.modules.domain_factory.regulation_library.enrichment_service as enrichment_service
import pisuan.modules.domain_factory.regulation_library.enrichment_worker as worker
from pisuan.modules.background_jobs.registry import get_job_definition
from pisuan.modules.domain_factory.jobs import TaskHookOutcome
from pisuan.modules.domain_factory.regulation_library.enrichment_service import EnrichRunStateError

RUN = {
    "run_id": "run-1",
    "task_id": "task-1",
    "status": "queued",
    "kb_id": "kb-1",
    "file_id": "file-1",
    "doc_code": "GB X-2020",
    "doc_name": "测试标准",
    "doc_type": "technical_standard",
}


class FakeContext:
    """模拟 durable task 的取消与结果边界。"""

    def __init__(self, *, cancel_before=False, cancel_after=False):
        self.job_id = RUN["task_id"]
        self.payload = {"run_id": RUN["run_id"]}
        self.cancel_before = cancel_before
        self.cancel_after = cancel_after
        self.progress = []
        self.result = None

    async def set_progress(self, progress, message=None):
        self.progress.append((progress, message))

    async def set_result(self, result):
        self.result = result

    async def raise_if_cancelled(self):
        if (self.cancel_before and not self.progress) or (self.cancel_after and len(self.progress) >= 1):
            raise asyncio.CancelledError("Task was cancelled")


class FakeSession:
    """验证 owning transaction 中单条 guard update 的最小 session。"""

    def __init__(self, *, rowcount=1):
        self.rowcount = rowcount
        self.statements = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return None

    async def execute(self, statement, params=None):
        self.statements.append((str(statement), params))
        return SimpleNamespace(rowcount=self.rowcount)


def _install_worker_mocks(
    monkeypatch,
    *,
    run,
    result=None,
    replace_summary=None,
    enrich_error=None,
    finish_error=None,
    cancel_error=None,
    run_progress_error=None,
    fail_run_progress_after_first=False,
):
    calls = {"get": [], "enrich": [], "finish": [], "cancel": [], "run_progress": []}
    calls["replace"] = []

    async def get_enrich_run_by_task_id(task_id):
        calls["get"].append(task_id)
        return run

    async def enrich_regulation_file(kb_id, file_id, doc_code, doc_name, doc_type):
        calls["enrich"].append((kb_id, file_id, doc_code, doc_name, doc_type))
        if enrich_error is not None:
            raise enrich_error
        return result

    async def finish_enrich_run(run_id, status, **kwargs):
        calls["finish"].append({"run_id": run_id, "status": status, **kwargs})
        if finish_error is not None:
            raise finish_error

    async def cancel_enrich_run(run_id, *, cancel_reason, expected_task_id):
        calls["cancel"].append(
            {
                "run_id": run_id,
                "cancel_reason": cancel_reason,
                "expected_task_id": expected_task_id,
            }
        )
        if cancel_error is not None:
            raise cancel_error

    async def update_enrich_run_progress(run_id, *, stage, progress, processed_tables, expected_task_id=None):
        calls["run_progress"].append(
            {
                "run_id": run_id,
                "stage": stage,
                "progress": progress,
                "processed_tables": processed_tables,
                "expected_task_id": expected_task_id,
            }
        )
        if run_progress_error is not None and (not fail_run_progress_after_first or len(calls["run_progress"]) > 1):
            raise run_progress_error

    monkeypatch.setattr(worker, "get_enrich_run_by_task_id", get_enrich_run_by_task_id)
    monkeypatch.setattr(worker, "enrich_regulation_file", enrich_regulation_file)
    monkeypatch.setattr(worker, "finish_enrich_run", finish_enrich_run)
    monkeypatch.setattr(worker, "cancel_enrich_run", cancel_enrich_run)
    monkeypatch.setattr(worker, "update_enrich_run_progress", update_enrich_run_progress)

    async def replace_regulation_extract_tables(*, run_id, kb_id, file_id, executions):
        calls["replace"].append({"run_id": run_id, "kb_id": kb_id, "file_id": file_id, "executions": executions})
        return replace_summary or {
            "success": 0,
            "failed": 0,
            "skipped": 0,
            "conflict": 0,
        }

    monkeypatch.setattr(
        worker,
        "replace_regulation_extract_tables",
        replace_regulation_extract_tables,
    )
    return calls


async def _noop():
    return None


@pytest.mark.asyncio
async def test_worker_success_enriches_and_finishes_run(monkeypatch):
    enrichment_result = {"tables": 2, "indicators": 5}
    calls = _install_worker_mocks(monkeypatch, run=RUN, result=enrichment_result)
    context = FakeContext()

    returned = await worker.run_regulation_enrich(context)

    assert returned == enrichment_result
    assert context.result == enrichment_result
    assert calls["get"] == [context.job_id]
    assert calls["enrich"] == [("kb-1", "file-1", "GB X-2020", "测试标准", "technical_standard")]
    assert calls["replace"] == [
        {
            "run_id": "run-1",
            "kb_id": "kb-1",
            "file_id": "file-1",
            "executions": [],
        }
    ]
    assert calls["finish"] == [
        {
            "run_id": "run-1",
            "status": "success",
            "result": enrichment_result,
            "expected_task_id": "task-1",
        }
    ]
    assert calls["cancel"] == []
    assert context.progress[0][0] < context.progress[-1][0]
    assert calls["run_progress"] == [
        {
            "run_id": "run-1",
            "stage": "enrich",
            "progress": 5,
            "processed_tables": 0,
            "expected_task_id": "task-1",
        },
        {
            "run_id": "run-1",
            "stage": "enrich",
            "progress": 90,
            "processed_tables": 2,
            "expected_task_id": "task-1",
        },
    ]


@pytest.mark.asyncio
async def test_worker_rejects_missing_run_without_enrichment(monkeypatch):
    calls = _install_worker_mocks(monkeypatch, run=None)
    context = FakeContext()

    with pytest.raises(ValueError, match="加工运行不存在"):
        await worker.run_regulation_enrich(context)

    assert calls["enrich"] == []
    assert calls["finish"] == []
    assert calls["cancel"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["success", "failed", "conflict", "canceled"])
async def test_worker_rejects_non_queued_run_without_enrichment(monkeypatch, status):
    calls = _install_worker_mocks(monkeypatch, run={**RUN, "status": status})
    context = FakeContext()

    with pytest.raises(ValueError, match="不是 queued 状态"):
        await worker.run_regulation_enrich(context)

    assert calls["enrich"] == []
    assert calls["finish"] == []
    assert calls["cancel"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cancel_point",
    ["before", "during", "after"],
)
async def test_worker_cancelled_converges_run_canceled(monkeypatch, cancel_point):
    enrich_error = asyncio.CancelledError("enrichment cancelled") if cancel_point == "during" else None
    calls = _install_worker_mocks(monkeypatch, run=RUN, enrich_error=enrich_error)
    context = FakeContext(
        cancel_before=cancel_point == "before",
        cancel_after=cancel_point == "after",
    )

    with pytest.raises(asyncio.CancelledError):
        await worker.run_regulation_enrich(context)

    expected_enrichments = [] if cancel_point == "before" else [("kb-1", "file-1", "GB X-2020", "测试标准", "technical_standard")]
    assert calls["enrich"] == expected_enrichments
    assert calls["cancel"] == [
        {
            "run_id": "run-1",
            "cancel_reason": "cancelled",
            "expected_task_id": "task-1",
        }
    ]
    assert calls["finish"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cancel_point",
    ["before", "during", "after"],
)
async def test_worker_cancel_convergence_state_error_preserves_cancellation(monkeypatch, cancel_point):
    enrich_error = asyncio.CancelledError("enrichment cancelled") if cancel_point == "during" else None
    calls = _install_worker_mocks(
        monkeypatch,
        run=RUN,
        enrich_error=enrich_error,
        cancel_error=EnrichRunStateError("加工运行已是终态"),
    )
    context = FakeContext(
        cancel_before=cancel_point == "before",
        cancel_after=cancel_point == "after",
    )

    with pytest.raises(asyncio.CancelledError):
        await worker.run_regulation_enrich(context)

    assert len(calls["cancel"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cancel_point",
    ["before", "during", "after"],
)
async def test_worker_cancel_convergence_unexpected_error_is_logged(monkeypatch, cancel_point):
    enrich_error = asyncio.CancelledError("enrichment cancelled") if cancel_point == "during" else None
    calls = _install_worker_mocks(
        monkeypatch,
        run=RUN,
        enrich_error=enrich_error,
        cancel_error=RuntimeError("cancel database unavailable"),
    )
    logged = []
    monkeypatch.setattr(
        worker,
        "logger",
        SimpleNamespace(exception=lambda message, **kwargs: logged.append(message)),
    )
    context = FakeContext(
        cancel_before=cancel_point == "before",
        cancel_after=cancel_point == "after",
    )

    with pytest.raises(asyncio.CancelledError):
        await worker.run_regulation_enrich(context)

    assert len(calls["cancel"]) == 1
    assert logged == ["规范加工运行取消收敛失败；继续传播取消"]


@pytest.mark.asyncio
async def test_worker_exception_finishes_run_failed_and_propagates(monkeypatch):
    error = RuntimeError("enrichment failed")
    calls = _install_worker_mocks(monkeypatch, run=RUN, enrich_error=error)
    context = FakeContext()

    with pytest.raises(RuntimeError, match="enrichment failed"):
        await worker.run_regulation_enrich(context)

    assert calls["finish"] == [
        {
            "run_id": "run-1",
            "status": "failed",
            "error_message": "enrichment failed",
            "expected_task_id": "task-1",
        }
    ]


@pytest.mark.asyncio
async def test_worker_progress_error_does_not_block_enrichment(monkeypatch):
    error = EnrichRunStateError("加工运行不在 queued/running 状态")
    enrichment_result = {"tables": 2}
    calls = _install_worker_mocks(
        monkeypatch,
        run=RUN,
        result=enrichment_result,
        run_progress_error=error,
    )
    context = FakeContext()
    logged = []
    monkeypatch.setattr(
        worker,
        "logger",
        SimpleNamespace(exception=lambda message, **kwargs: logged.append(message)),
    )

    returned = await worker.run_regulation_enrich(context)

    assert returned == enrichment_result
    assert logged == [
        "规范加工运行进度落库未完成",
        "规范加工运行进度落库未完成",
    ]

    assert calls["run_progress"] == [
        {
            "run_id": "run-1",
            "stage": "enrich",
            "progress": 5,
            "processed_tables": 0,
            "expected_task_id": "task-1",
        },
        {
            "run_id": "run-1",
            "stage": "enrich",
            "progress": 90,
            "processed_tables": 2,
            "expected_task_id": "task-1",
        },
    ]
    assert calls["enrich"] == [("kb-1", "file-1", "GB X-2020", "测试标准", "technical_standard")]
    assert calls["finish"] == [
        {
            "run_id": "run-1",
            "status": "success",
            "result": enrichment_result,
            "expected_task_id": "task-1",
        }
    ]


@pytest.mark.asyncio
async def test_worker_post_enrich_progress_error_preserves_success(monkeypatch):
    error = EnrichRunStateError("加工运行已被取消")
    enrichment_result = {"tables": 3, "indicators": 4}
    calls = _install_worker_mocks(
        monkeypatch,
        run=RUN,
        result=enrichment_result,
        run_progress_error=error,
        fail_run_progress_after_first=True,
    )
    context = FakeContext()

    returned = await worker.run_regulation_enrich(context)

    assert calls["run_progress"][0]["progress"] == 5
    assert returned == enrichment_result
    assert calls["finish"] == [
        {
            "run_id": "run-1",
            "status": "success",
            "result": enrichment_result,
            "expected_task_id": "task-1",
        }
    ]


@pytest.mark.asyncio
async def test_worker_enrich_failure_preserved_when_progress_write_fails(monkeypatch):
    enrich_error = RuntimeError("enrichment failed")
    progress_error = RuntimeError("progress database unavailable")
    calls = _install_worker_mocks(
        monkeypatch,
        run=RUN,
        enrich_error=enrich_error,
        run_progress_error=progress_error,
    )
    logged = []
    monkeypatch.setattr(
        worker,
        "logger",
        SimpleNamespace(exception=lambda message, **kwargs: logged.append(message)),
    )

    with pytest.raises(RuntimeError, match="enrichment failed"):
        await worker.run_regulation_enrich(FakeContext())

    assert calls["run_progress"] == [
        {
            "run_id": "run-1",
            "stage": "enrich",
            "progress": 5,
            "processed_tables": 0,
            "expected_task_id": "task-1",
        }
    ]
    assert calls["finish"] == [
        {
            "run_id": "run-1",
            "status": "failed",
            "error_message": "enrichment failed",
            "expected_task_id": "task-1",
        }
    ]
    assert logged == ["规范加工运行进度落库未完成"]


@pytest.mark.asyncio
async def test_worker_progress_cancelled_error_propagates_without_finishing_run(monkeypatch):
    calls = _install_worker_mocks(monkeypatch, run=RUN, result={"tables": 1})

    async def cancelled_progress(*_args, **_kwargs):
        raise asyncio.CancelledError("progress write cancelled")

    monkeypatch.setattr(worker, "_report_run_progress", cancelled_progress)

    with pytest.raises(asyncio.CancelledError, match="progress write cancelled"):
        await worker.run_regulation_enrich(FakeContext())

    assert calls["enrich"] == []
    assert calls["finish"] == []
    assert calls["cancel"] == []


@pytest.mark.asyncio
async def test_cancel_hook_uses_injected_session_and_does_not_open_session_context(monkeypatch):
    """Tasker cancel hook 必须只在 owning transaction session 内操作。"""

    class InjectedSession:
        async def execute(self, _statement, _params=None):
            return SimpleNamespace(mappings=lambda: SimpleNamespace(first=lambda: None))

    injected_session = InjectedSession()
    service_calls = []
    context_calls = []

    async def finish_enrich_run_in_session(session, run_id, status, **kwargs):
        service_calls.append((session, run_id, status, kwargs))

    def fail_if_session_context_opens():
        context_calls.append("opened")
        raise AssertionError("cancel hook must not open another session context")

    monkeypatch.setattr(
        enrichment_service,
        "finish_enrich_run_in_session",
        finish_enrich_run_in_session,
    )
    monkeypatch.setattr(
        enrichment_service.pg_manager,
        "get_async_session_context",
        fail_if_session_context_opens,
    )
    task_record = SimpleNamespace(id="task-1", payload={"run_id": "run-1"})

    await worker.cancel_regulation_enrich(injected_session, task_record)

    assert context_calls == []
    assert service_calls == [
        (
            injected_session,
            "run-1",
            "canceled",
            {"cancel_reason": "cancelled", "expected_task_id": "task-1"},
        )
    ]


@pytest.mark.asyncio
async def test_worker_failure_convergence_state_error_preserves_original(monkeypatch):
    error = RuntimeError("enrichment failed")
    calls = _install_worker_mocks(
        monkeypatch,
        run=RUN,
        enrich_error=error,
        finish_error=EnrichRunStateError("加工运行已是终态"),
    )

    with pytest.raises(RuntimeError, match="enrichment failed"):
        await worker.run_regulation_enrich(FakeContext())

    assert len(calls["finish"]) == 1


@pytest.mark.asyncio
async def test_worker_failure_convergence_unexpected_error_is_logged(monkeypatch):
    error = RuntimeError("enrichment failed")
    calls = _install_worker_mocks(
        monkeypatch,
        run=RUN,
        enrich_error=error,
        finish_error=RuntimeError("failed database unavailable"),
    )
    logged = []
    monkeypatch.setattr(
        worker,
        "logger",
        SimpleNamespace(exception=lambda message, **kwargs: logged.append(message)),
    )

    with pytest.raises(RuntimeError, match="enrichment failed"):
        await worker.run_regulation_enrich(FakeContext())

    assert len(calls["finish"]) == 1
    assert logged == ["规范加工运行失败收敛未完成；继续传播原始异常"]


@pytest.mark.asyncio
async def test_failure_hook_uses_real_tasker_signature(monkeypatch):
    session_calls = []

    async def finish_enrich_run_in_session(session, run_id, status, **kwargs):
        session_calls.append((session, run_id, status, kwargs))

    monkeypatch.setattr(
        enrichment_service,
        "finish_enrich_run_in_session",
        finish_enrich_run_in_session,
    )
    session = object()
    task_record = SimpleNamespace(id="task-1", payload={"run_id": "run-1"})

    await worker.fail_regulation_enrich(session, task_record, "worker stopped")

    assert inspect.signature(worker.fail_regulation_enrich).parameters.keys() == {
        "session",
        "task_record",
        "error",
    }
    assert session_calls == [
        (
            session,
            "run-1",
            "failed",
            {
                "error_message": "worker stopped",
                "expected_task_id": "task-1",
            },
        )
    ]


@pytest.mark.asyncio
async def test_failure_hook_falls_back_to_task_record_run_id(monkeypatch):
    session_calls = []

    async def finish_enrich_run_in_session(session, run_id, status, **kwargs):
        session_calls.append(run_id)

    monkeypatch.setattr(
        enrichment_service,
        "finish_enrich_run_in_session",
        finish_enrich_run_in_session,
    )
    task_record = SimpleNamespace(id="task-1", run_id="run-fallback")

    await worker.fail_regulation_enrich(object(), task_record, "worker stopped")

    assert session_calls == ["run-fallback"]


@pytest.mark.asyncio
async def test_failure_hook_ignores_already_terminal_run(monkeypatch):
    async def finish_enrich_run_in_session(*args, **kwargs):
        raise EnrichRunStateError("加工运行不存在或已是终态")

    monkeypatch.setattr(
        enrichment_service,
        "finish_enrich_run_in_session",
        finish_enrich_run_in_session,
    )
    task_record = SimpleNamespace(id="task-1", payload={"run_id": "run-1"})

    class InjectedSession:
        async def execute(self, _statement, _params=None):
            return SimpleNamespace(mappings=lambda: SimpleNamespace(first=lambda: None))

    outcome = await worker.fail_regulation_enrich(InjectedSession(), task_record, "worker stopped")

    assert outcome is None


@pytest.mark.asyncio
async def test_terminal_finish_is_guarded_to_active_run(monkeypatch):
    session = FakeSession(rowcount=1)
    monkeypatch.setattr(
        enrichment_service.pg_manager,
        "get_async_session_context",
        lambda: session,
    )

    await enrichment_service.finish_enrich_run(
        "run-1",
        "success",
        result={"tables": 1},
        expected_task_id="task-1",
    )

    sql, params = session.statements[0]
    assert "stage = CAST(:stage AS VARCHAR)" in sql
    assert "progress = :progress" in sql
    assert "processed_tables = CASE" in sql
    assert "total_tables = CASE" in sql
    assert "status IN ('queued', 'running')" in sql
    assert "task_id = CAST(:expected_task_id AS VARCHAR)" in sql
    assert params["expected_task_id"] == "task-1"
    assert params["stage"] == "completed"
    assert params["progress"] == 100
    assert params["table_count"] == 1


@pytest.mark.parametrize(
    ("status", "expected_stage"),
    [
        ("success", "completed"),
        ("failed", "failed"),
        ("conflict", "conflict"),
        ("canceled", "canceled"),
    ],
)
def test_terminal_finish_stage_mapping(status, expected_stage):
    assert enrichment_service._ENRICH_TERMINAL_STAGES[status] == expected_stage


@pytest.mark.asyncio
async def test_terminal_finish_raises_when_guard_matches_no_row(monkeypatch):
    session = FakeSession(rowcount=0)
    monkeypatch.setattr(
        enrichment_service.pg_manager,
        "get_async_session_context",
        lambda: session,
    )

    with pytest.raises(EnrichRunStateError, match="不存在或已是终态"):
        await enrichment_service.finish_enrich_run(
            "run-1",
            "failed",
            error_message="failed",
            expected_task_id="task-1",
        )


@pytest.mark.asyncio
async def test_cancel_finish_is_guarded_to_active_run(monkeypatch):
    session = FakeSession(rowcount=1)
    monkeypatch.setattr(
        enrichment_service.pg_manager,
        "get_async_session_context",
        lambda: session,
    )

    await enrichment_service.cancel_enrich_run(
        "run-1",
        cancel_reason="task-1:cancelled",
        expected_task_id="task-1",
    )

    sql, params = session.statements[0]
    assert "SET status = CAST(:status AS VARCHAR)" in sql
    assert "status IN ('queued', 'running')" in sql
    assert params["cancel_reason"] == "task-1:cancelled"
    assert params["expected_task_id"] == "task-1"


def test_regulation_enrich_task_is_registered():
    definition = get_job_definition("regulation_enrich")
    assert definition.module == "pisuan.modules.domain_factory.regulation_library.enrichment_worker"
    assert definition.function == "run_regulation_enrich"
    # 上游 0.8 没有独立的取消钩子：取消路径复用失败钩子（见下方分流用例）
    assert definition.failure_function == "fail_regulation_enrich"
    assert callable(definition.load_failure_handler())


@pytest.mark.asyncio
async def test_failure_hook_routes_cancelled_job_to_cancel_convergence(monkeypatch):
    """上游 0.8 的取消路径复用失败钩子：作业记录带取消标记时，必须走取消收敛而不是失败收敛。

    排队中的作业被取消时 handler 根本不会运行，运行的取消收敛只能在这里完成。
    """
    task = SimpleNamespace(id=RUN["task_id"], payload={"run_id": RUN["run_id"]}, cancel_requested=1)
    seen = []

    async def fake_cancel(session, record):
        seen.append(record)
        return TaskHookOutcome(status="cancelled", message="任务已取消")

    monkeypatch.setattr(worker, "cancel_regulation_enrich", fake_cancel)
    out = await worker.fail_regulation_enrich(FakeSession(), task, "任务已取消")
    assert seen == [task]
    assert (out.status, out.message) == ("cancelled", "任务已取消")


@pytest.mark.asyncio
async def test_failure_hook_without_cancel_flag_runs_failure_convergence(monkeypatch):
    """没有取消标记的失败不走取消收敛。"""

    async def fail_in_session(session, run_id, status, **kwargs):
        calls.append((run_id, status))
        return TaskHookOutcome(status="failed", message="任务执行失败")

    calls = []
    task = SimpleNamespace(id=RUN["task_id"], payload={"run_id": RUN["run_id"]}, cancel_requested=0)
    monkeypatch.setattr(enrichment_service, "finish_enrich_run_in_session", fail_in_session)

    async def unexpected(session, record):
        raise AssertionError("失败路径不应调用取消收敛")

    monkeypatch.setattr(worker, "cancel_regulation_enrich", unexpected)
    out = await worker.fail_regulation_enrich(FakeSession(), task, "boom")
    assert calls == [(RUN["run_id"], "failed")]
    assert out.status == "failed"
