"""regulation_enrich_runs worker 字段的真实 PostgreSQL 集成测试。"""

import uuid

import pytest
from sqlalchemy import text

from pisuan.extensions.regulation_library import enrichment_service
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture
def _cleanup_state():
    return {"run_id": None, "task_id": None}


@pytest.fixture
async def _test_id():
    return f"task1-{uuid.uuid4().hex}"


@pytest.fixture(autouse=True)
async def _cleanup_test_runs(_test_id, _cleanup_state):
    await ensure_schema()
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                "DELETE FROM regulation_enrich_runs "
                "WHERE task_id = :test_id OR doc_code = :test_id"
            ),
            {"test_id": _test_id},
        )
        await session.commit()
    yield
    try:
        async with pg_manager.get_async_session_context() as session:
            if _cleanup_state.get("task_id"):
                await session.execute(
                    text("DELETE FROM tasks WHERE id = :task_id"),
                    {"task_id": _cleanup_state["task_id"]},
                )
        run_id = _cleanup_state.get("run_id")
        if run_id is not None:
            await enrichment_service.delete_enrich_run(run_id)
    finally:
        await pg_manager.close()
        pg_manager._initialized = False


async def test_enrich_run_supports_worker_task_fields(_test_id, _cleanup_state):
    """验证运行任务状态字段落库、进度更新、任务反查和清理。"""
    run_id = await enrichment_service.start_enrich_run(
        kb_id=_test_id,
        file_id=_test_id,
        doc_code=_test_id,
        doc_name="Task 1 集成测试",
        doc_type="technical_standard",
        operator="tester",
    )
    _cleanup_state["run_id"] = run_id

    await enrichment_service.attach_enrich_run_task(
        run_id,
        task_id=_test_id,
        stage="parse",
        total_tables=7,
        input_hash=f"hash-{_test_id}",
    )
    async with pg_manager.get_async_session_context() as session:
        row = (
            await session.execute(
                text(
                    """
                    SELECT task_id, status, stage, progress, processed_tables,
                           total_tables, input_hash, canceled_at, cancel_reason,
                           partial_summary
                      FROM regulation_enrich_runs
                     WHERE run_id = :run_id
                    """
                ),
                {"run_id": run_id},
            )
        ).mappings().one()
    unique_index = (
        await session.execute(
            text(
                """
                SELECT indexdef
                  FROM pg_indexes
                 WHERE schemaname = 'public'
                   AND tablename = 'regulation_enrich_runs'
                   AND indexname = 'ux_rer_task_id'
                """
            )
        )
    ).scalar_one()
    assert "CREATE UNIQUE INDEX" in unique_index
    assert row["task_id"] == _test_id
    assert row["status"] == "queued"
    assert row["stage"] == "parse"
    assert row["progress"] == 0
    assert row["processed_tables"] == 0
    assert row["total_tables"] == 7
    assert row["input_hash"] == f"hash-{_test_id}"
    assert row["canceled_at"] is None
    assert row["cancel_reason"] is None
    assert row["partial_summary"] is None

    await enrichment_service.update_enrich_run_progress(
        run_id,
        stage="extract",
        progress=40,
        processed_tables=3,
        expected_task_id=_test_id,
    )
    loaded_run = await enrichment_service.get_enrich_run_by_task_id(_test_id)
    assert loaded_run is not None
    assert loaded_run["run_id"] == run_id
    assert loaded_run["stage"] == "extract"
    assert loaded_run["progress"] == 40
    assert loaded_run["processed_tables"] == 3


@pytest.mark.parametrize("status", ["success", "failed", "conflict", "canceled"])
async def test_terminal_enrich_run_advances_metadata_and_rejects_task_updates(
    _test_id, _cleanup_state, status
):
    """终态运行推进执行元数据后不得再被任务绑定或进度更新修改。"""
    run_id = await enrichment_service.start_enrich_run(
        kb_id=_test_id,
        file_id=_test_id,
        doc_code=_test_id,
        doc_name="终态保护集成测试",
        doc_type="technical_standard",
        operator="tester",
    )
    _cleanup_state["run_id"] = run_id
    await enrichment_service.attach_enrich_run_task(
        run_id,
        task_id=_test_id,
        stage="parse",
        total_tables=2,
        input_hash=f"hash-{_test_id}",
    )
    result = {"tables": 3} if status == "success" else None
    await enrichment_service.finish_enrich_run(
        run_id,
        status,
        result=result,
        expected_task_id=_test_id,
    )
    async with pg_manager.get_async_session_context() as session:
        before = (
            await session.execute(
                text(
                    """
                    SELECT task_id, stage, progress, processed_tables, total_tables
                      FROM regulation_enrich_runs
                     WHERE run_id = :run_id
                    """
                ),
                {"run_id": run_id},
            )
        ).mappings().one()
    expected_stage = {
        "success": "completed",
        "failed": "failed",
        "conflict": "conflict",
        "canceled": "canceled",
    }[status]
    assert before["stage"] == expected_stage
    assert before["progress"] == 100
    assert before["processed_tables"] == (3 if status == "success" else 0)
    assert before["total_tables"] == (3 if status == "success" else 2)
    with pytest.raises(enrichment_service.EnrichRunStateError):
        await enrichment_service.attach_enrich_run_task(
            run_id,
            task_id=f"{_test_id}-changed",
            stage="extract",
            total_tables=3,
            input_hash="changed",
        )
    with pytest.raises(enrichment_service.EnrichRunStateError):
        await enrichment_service.update_enrich_run_progress(
            run_id,
            stage="extract",
            progress=50,
            processed_tables=1,
        )
    async with pg_manager.get_async_session_context() as session:
        after = (
            await session.execute(
                text(
                    """
                    SELECT task_id, stage, progress, processed_tables, total_tables
                      FROM regulation_enrich_runs
                     WHERE run_id = :run_id
                    """
                ),
            {"run_id": run_id},
        )
        ).mappings().one()
    assert dict(after) == dict(before)


async def test_active_run_rejects_expected_task_mismatch(_test_id, _cleanup_state):
    """活跃运行只能由绑定 task 推进；其他 task 不能 attach、progress 或 finish。"""
    run_id = await enrichment_service.start_enrich_run(
        kb_id=_test_id,
        file_id=_test_id,
        doc_code=_test_id,
        doc_name="Expected task guard",
        doc_type="technical_standard",
        operator="tester",
    )
    _cleanup_state["run_id"] = run_id
    await enrichment_service.attach_enrich_run_task(
        run_id,
        task_id=_test_id,
        stage="queued",
        total_tables=2,
    )
    other_task_id = f"{_test_id}-other"

    with pytest.raises(enrichment_service.EnrichRunStateError):
        await enrichment_service.attach_enrich_run_task(
            run_id,
            task_id=other_task_id,
            stage="parse",
            total_tables=1,
        )
    with pytest.raises(enrichment_service.EnrichRunStateError):
        await enrichment_service.update_enrich_run_progress(
            run_id,
            stage="extract",
            progress=40,
            processed_tables=1,
            expected_task_id=other_task_id,
        )
    with pytest.raises(enrichment_service.EnrichRunStateError):
        await enrichment_service.finish_enrich_run(
            run_id,
            "success",
            result={"tables": 1},
            expected_task_id=other_task_id,
        )

    loaded = await enrichment_service.get_enrich_run_by_task_id(_test_id)
    assert loaded is not None
    assert loaded["run_id"] == run_id
    assert loaded["task_id"] == _test_id
    assert loaded["status"] == "queued"
    assert loaded["stage"] == "queued"
    assert loaded["progress"] == 0
    assert loaded["processed_tables"] == 0
    assert loaded["total_tables"] == 2


async def test_attached_run_rejects_omitted_expected_task(_test_id, _cleanup_state):
    """已绑定 durable task 的 run 不允许无 owner guard 的 progress/finish。"""
    run_id = await enrichment_service.start_enrich_run(
        kb_id=_test_id,
        file_id=_test_id,
        doc_code=_test_id,
        doc_name="Attached no-guard reject",
        doc_type="technical_standard",
        operator="tester",
    )
    _cleanup_state["run_id"] = run_id
    await enrichment_service.attach_enrich_run_task(
        run_id,
        task_id=_test_id,
        stage="queued",
        total_tables=2,
    )

    with pytest.raises(enrichment_service.EnrichRunStateError):
        await enrichment_service.update_enrich_run_progress(
            run_id,
            stage="extract",
            progress=40,
            processed_tables=1,
        )
    with pytest.raises(enrichment_service.EnrichRunStateError):
        await enrichment_service.finish_enrich_run(
            run_id,
            "success",
            result={"tables": 1},
        )

    loaded = await enrichment_service.get_enrich_run_by_task_id(_test_id)
    assert loaded is not None
    assert loaded["status"] == "queued"
    assert loaded["stage"] == "queued"
    assert loaded["progress"] == 0
    assert loaded["processed_tables"] == 0
    assert loaded["total_tables"] == 2


async def test_legacy_unattached_run_allows_unguarded_progress_and_finish(_test_id, _cleanup_state):
    """历史同步 run 的 task_id 为空时保留无 explicit owner 的 legacy 进度/终态能力。"""
    run_id = await enrichment_service.start_enrich_run(
        kb_id=_test_id,
        file_id=_test_id,
        doc_code=_test_id,
        doc_name="Legacy unattached allow",
        doc_type="technical_standard",
        operator="tester",
    )
    _cleanup_state["run_id"] = run_id

    await enrichment_service.update_enrich_run_progress(
        run_id,
        stage="extract",
        progress=40,
        processed_tables=2,
    )
    loaded = await enrichment_service.get_enrich_run_by_task_id("missing-task")
    async with pg_manager.get_async_session_context() as session:
        row = (
            await session.execute(
                text(
                    "SELECT task_id, stage, progress, processed_tables "
                    "FROM regulation_enrich_runs WHERE run_id = :run_id"
                ),
                {"run_id": run_id},
            )
        ).mappings().one()
    assert row["task_id"] is None
    assert row["stage"] == "extract"
    assert row["progress"] == 40
    assert row["processed_tables"] == 2

    await enrichment_service.finish_enrich_run(run_id, "success", result={"tables": 2})
    async with pg_manager.get_async_session_context() as session:
        row = (
            await session.execute(
                text(
                    "SELECT task_id, status, stage, progress, processed_tables, total_tables "
                    "FROM regulation_enrich_runs WHERE run_id = :run_id"
                ),
                {"run_id": run_id},
            )
        ).mappings().one()
    assert row["task_id"] is None
    assert row["status"] == "success"
    assert row["stage"] == "completed"
    assert row["progress"] == 100
    assert row["processed_tables"] == 2
    assert row["total_tables"] == 2


async def test_success_wins_cancel_race_without_contradictory_view(_test_id, _cleanup_state):
    """run success 已提交时，取消竞态必须让 task 与 run 一致收敛 success。"""
    run_id = await enrichment_service.start_enrich_run(
        kb_id=_test_id,
        file_id=_test_id,
        doc_code=_test_id,
        doc_name="Cancel race terminal priority",
        doc_type="technical_standard",
        operator="tester",
    )
    _cleanup_state["run_id"] = run_id
    from datetime import timedelta

    from pisuan.storage.postgres.models_business import TaskRecord
    from pisuan.utils.datetime_utils import utc_now_naive

    task_id = uuid.uuid4().hex
    async with pg_manager.get_async_session_context() as session:
        session.add(
            TaskRecord(
                id=task_id,
                name="cancel race",
                type="regulation_enrich",
                status="running",
                progress=5,
                message="running",
                payload={"run_id": run_id},
                cancel_requested=1,
                handler_version=1,
                worker_id="worker-1",
                lease_expires_at=utc_now_naive() + timedelta(minutes=1),
                started_at=utc_now_naive(),
            )
        )

    await enrichment_service.attach_enrich_run_task(
        run_id,
        task_id=task_id,
        stage="enrich",
        total_tables=1,
    )
    _cleanup_state["task_id"] = task_id

    async def cancel_hook(session, record):
        # 模拟 worker 已在 owning transaction 前提交 run success。
        await enrichment_service.finish_enrich_run_in_session(
            session,
            run_id,
            "success",
            result={"tables": 1},
            expected_task_id=task_id,
        )
        if await enrichment_service.cancel_superseded_by_success_in_session(
            session,
            run_id,
            expected_task_id=task_id,
        ):
            from pisuan.services.task_registry import TaskHookOutcome

            return TaskHookOutcome(status="success", message="任务已完成")
        return None

    from pisuan.repositories.task_repository import TaskRepository

    completed = await TaskRepository().finish_owned(
        task_id,
        worker_id="worker-1",
        status="success",
        message="任务已完成",
        result={"tables": 1},
        before_cancel=cancel_hook,
    )

    assert completed is True
    loaded = await enrichment_service.get_enrich_run_by_task_id(task_id)
    assert loaded is not None
    assert loaded["status"] == "success"
    assert loaded["stage"] == "completed"
    assert loaded["progress"] == 100
    assert loaded["processed_tables"] == 1
    assert loaded["total_tables"] == 1


async def test_cancel_race_with_run_failed_aligns_task_to_failed(_test_id, _cleanup_state):
    """cancel_requested 竞态中 run failed 时，task 必须收敛 failed。"""
    from datetime import timedelta

    from pisuan.repositories.task_repository import TaskRepository
    from pisuan.services.task_registry import TaskHookOutcome
    from pisuan.storage.postgres.models_business import TaskRecord
    from pisuan.utils.datetime_utils import utc_now_naive

    run_id = await enrichment_service.start_enrich_run(
        kb_id=_test_id,
        file_id=_test_id,
        doc_code=_test_id,
        doc_name="Cancel race failed",
        doc_type="technical_standard",
        operator="tester",
    )
    task_id = uuid.uuid4().hex
    _cleanup_state["run_id"] = run_id
    _cleanup_state["task_id"] = task_id
    async with pg_manager.get_async_session_context() as session:
        session.add(
            TaskRecord(
                id=task_id,
                name="cancel race failed",
                type="regulation_enrich",
                status="running",
                progress=5,
                message="running",
                payload={"run_id": run_id},
                cancel_requested=1,
                handler_version=1,
                worker_id="worker-1",
                lease_expires_at=utc_now_naive() + timedelta(minutes=1),
                started_at=utc_now_naive(),
            )
        )
    await enrichment_service.attach_enrich_run_task(
        run_id,
        task_id=task_id,
        stage="enrich",
        total_tables=1,
    )

    async def failure_hook(session, record):
        await enrichment_service.finish_enrich_run_in_session(
            session,
            run_id,
            "failed",
            error_message="enrichment failed",
            expected_task_id=task_id,
        )
        return TaskHookOutcome(status="failed", message="任务执行失败")

    completed = await TaskRepository().finish_owned(
        task_id,
        worker_id="worker-1",
        status="failed",
        message="任务执行失败",
        error="enrichment failed",
        before_finish=failure_hook,
    )

    assert completed is True
    async with pg_manager.get_async_session_context() as session:
        task = (
            await session.execute(text("SELECT status FROM tasks WHERE id = :id"), {"id": task_id})
        ).mappings().one()
        run = (
            await session.execute(
                text("SELECT status, stage, progress FROM regulation_enrich_runs WHERE run_id = :id"),
                {"id": run_id},
            )
        ).mappings().one()
    assert task["status"] == "failed"
    assert run["status"] == "failed"
    assert run["stage"] == "failed"
    assert run["progress"] == 100


async def test_cancel_race_with_run_conflict_aligns_task_to_failed(_test_id, _cleanup_state):
    """cancel_requested 竞态中 run conflict 时，task 必须收敛 failed。"""
    from datetime import timedelta

    from pisuan.repositories.task_repository import TaskRepository
    from pisuan.services.task_registry import TaskHookOutcome
    from pisuan.storage.postgres.models_business import TaskRecord
    from pisuan.utils.datetime_utils import utc_now_naive

    run_id = await enrichment_service.start_enrich_run(
        kb_id=_test_id,
        file_id=_test_id,
        doc_code=_test_id,
        doc_name="Cancel race conflict",
        doc_type="technical_standard",
        operator="tester",
    )
    task_id = uuid.uuid4().hex
    _cleanup_state["run_id"] = run_id
    _cleanup_state["task_id"] = task_id
    async with pg_manager.get_async_session_context() as session:
        session.add(
            TaskRecord(
                id=task_id,
                name="cancel race conflict",
                type="regulation_enrich",
                status="running",
                progress=5,
                message="running",
                payload={"run_id": run_id},
                cancel_requested=1,
                handler_version=1,
                worker_id="worker-1",
                lease_expires_at=utc_now_naive() + timedelta(minutes=1),
                started_at=utc_now_naive(),
            )
        )
    await enrichment_service.attach_enrich_run_task(
        run_id,
        task_id=task_id,
        stage="enrich",
        total_tables=1,
    )

    async def conflict_hook(session, record):
        await enrichment_service.finish_enrich_run_in_session(
            session,
            run_id,
            "conflict",
            error_message="expert rows conflict",
            expected_task_id=task_id,
        )
        # durable task 没有独立 conflict 终态；冲突通过 failed 对齐。
        return TaskHookOutcome(status="failed", message="规范加工运行冲突")

    completed = await TaskRepository().finish_owned(
        task_id,
        worker_id="worker-1",
        status="failed",
        message="规范加工运行冲突",
        error="expert rows conflict",
        before_finish=conflict_hook,
    )

    assert completed is True
    async with pg_manager.get_async_session_context() as session:
        task = (
            await session.execute(text("SELECT status FROM tasks WHERE id = :id"), {"id": task_id})
        ).mappings().one()
        run = (
            await session.execute(
                text("SELECT status, stage, progress FROM regulation_enrich_runs WHERE run_id = :id"),
                {"id": run_id},
            )
        ).mappings().one()
    assert task["status"] == "failed"
    assert run["status"] == "conflict"
    assert run["stage"] == "conflict"
    assert run["progress"] == 100


async def test_legacy_unattached_run_rejects_any_expected_task(_test_id, _cleanup_state):
    """历史 unattached run 仅允许省略 owner guard；任意 expected task 都拒绝。"""
    run_id = await enrichment_service.start_enrich_run(
        kb_id=_test_id,
        file_id=_test_id,
        doc_code=_test_id,
        doc_name="Legacy expected reject",
        doc_type="technical_standard",
        operator="tester",
    )
    _cleanup_state["run_id"] = run_id
    expected_task_id = uuid.uuid4().hex

    with pytest.raises(enrichment_service.EnrichRunStateError):
        await enrichment_service.update_enrich_run_progress(
            run_id,
            stage="extract",
            progress=40,
            processed_tables=1,
            expected_task_id=expected_task_id,
        )
    with pytest.raises(enrichment_service.EnrichRunStateError):
        await enrichment_service.finish_enrich_run(
            run_id,
            "success",
            result={"tables": 1},
            expected_task_id=expected_task_id,
        )

    async with pg_manager.get_async_session_context() as session:
        row = (
            await session.execute(
                text(
                    "SELECT task_id, status, stage, progress FROM regulation_enrich_runs "
                    "WHERE run_id = :run_id"
                ),
                {"run_id": run_id},
            )
        ).mappings().one()
    assert row["task_id"] is None
    assert row["status"] == "queued"
    assert row["stage"] == "queued"
    assert row["progress"] == 0
