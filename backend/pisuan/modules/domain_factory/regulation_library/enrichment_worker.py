"""规范富化 durable task 的编排与失败收敛。"""

from __future__ import annotations

import asyncio
from typing import Any

from pisuan.infrastructure.observability.logging import logger
from pisuan.modules.domain_factory.jobs import TaskHookOutcome
from pisuan.modules.domain_factory.regulation_library import enrichment_service
from pisuan.modules.domain_factory.regulation_library.enrichment_service import (
    EnrichRunStateError,
    cancel_enrich_run,
    enrich_regulation_file,
    finish_enrich_run,
    replace_regulation_extract_tables,
    resolve_run_status,
    update_enrich_run_progress,
)


async def get_enrich_run_by_task_id(task_id: str) -> dict[str, Any] | None:
    """按后台作业 ID 委托查询规范加工运行。"""
    return await enrichment_service.get_enrich_run_by_task_id(task_id)


async def _report_run_progress(
    run_id: str,
    *,
    progress: int,
    processed_tables: int,
    expected_task_id: str,
) -> None:
    """best-effort 落库运行进度；可观测写失败不改变加工业务结果。"""
    try:
        await update_enrich_run_progress(
            run_id,
            stage="enrich",
            progress=progress,
            processed_tables=processed_tables,
            expected_task_id=expected_task_id,
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("规范加工运行进度落库未完成")


async def run_regulation_enrich(context) -> dict[str, Any]:
    """校验 queued 运行、执行富化，并把最终结果写回 PostgreSQL。"""
    requested_run_id = context.payload.get("run_id")
    if not requested_run_id:
        raise ValueError("加工运行 ID 缺失")
    run = await get_enrich_run_by_task_id(context.job_id)
    if run is None:
        raise ValueError(f"加工运行不存在: task_id={context.job_id}")
    if run["run_id"] != requested_run_id:
        raise ValueError(f"任务绑定的加工运行不匹配: task_id={context.job_id}")
    if run["status"] != "queued":
        raise ValueError(f"加工运行不是 queued 状态: run_id={requested_run_id}")

    try:
        await context.raise_if_cancelled()
    except asyncio.CancelledError:
        await _converge_cancelled_run(run["run_id"], context.job_id)
        raise

    await _report_run_progress(
        run["run_id"],
        progress=5,
        processed_tables=0,
        expected_task_id=context.job_id,
    )
    await context.set_progress(5.0, "开始规范富化")
    try:
        result = await enrich_regulation_file(
            run["kb_id"],
            run["file_id"],
            run["doc_code"],
            run["doc_name"],
            run["doc_type"],
        )
    except asyncio.CancelledError:
        await _converge_cancelled_run(run["run_id"], context.job_id)
        raise
    except Exception as exc:
        await _converge_failed_run(run["run_id"], str(exc), context.job_id)
        raise

    try:
        await context.raise_if_cancelled()
    except asyncio.CancelledError:
        await _converge_cancelled_run(run["run_id"], context.job_id)
        raise

    await _report_run_progress(
        run["run_id"],
        progress=90,
        processed_tables=int(result.get("tables") or 0),
        expected_task_id=context.job_id,
    )
    partial_summary = await replace_regulation_extract_tables(
        run_id=run["run_id"],
        kb_id=run["kb_id"],
        file_id=run["file_id"],
        executions=result.get("table_executions") or [],
    )
    await finish_enrich_run(
        run["run_id"],
        resolve_run_status(partial_summary),
        result=result,
        expected_task_id=context.job_id,
    )
    await context.set_progress(100.0, "规范富化完成")
    await context.set_result(result)
    return result


async def fail_regulation_enrich(session, task_record, error: str) -> TaskHookOutcome | None:
    """作业收尾时，在作业记录所在的事务内把绑定的运行与作业收敛为一致的终态。

    上游 0.8 没有独立的取消钩子，取消路径也调用本函数：排队中的作业被取消时 handler 根本不会运行，
    运行的取消收敛只能在这里完成，所以先按作业记录上的取消标记分流，再走失败收敛。
    """
    if getattr(task_record, "cancel_requested", 0):
        return await cancel_regulation_enrich(session, task_record)
    payload = getattr(task_record, "payload", None)
    run_id = payload.get("run_id") if isinstance(payload, dict) else None
    if not run_id:
        run_id = getattr(task_record, "run_id", None)
    if not run_id:
        return
    try:
        await enrichment_service.finish_enrich_run_in_session(
            session,
            run_id,
            "failed",
            error_message=error,
            expected_task_id=task_record.id,
        )
        return TaskHookOutcome(status="failed", message="任务执行失败")
    except EnrichRunStateError:
        run = await enrichment_service.get_enrich_run_hook_alignment_in_session(
            session,
            run_id,
            expected_task_id=task_record.id,
        )
        if run is None:
            return None
        if run["status"] in {"success", "partial"}:
            return TaskHookOutcome(status="success", message="任务已完成")
        if run["status"] in {"partial", "failed", "conflict"}:
            return TaskHookOutcome(status="failed", message="任务执行失败")
        return None


async def cancel_regulation_enrich(session, task_record) -> TaskHookOutcome | None:
    """在作业记录所在的事务内把运行收敛为 canceled，并返回作业应对齐的终态。"""
    payload = getattr(task_record, "payload", None)
    run_id = payload.get("run_id") if isinstance(payload, dict) else None
    if not run_id:
        run_id = getattr(task_record, "run_id", None)
    if not run_id:
        return
    if await enrichment_service.cancel_superseded_by_success_in_session(
        session,
        run_id,
        expected_task_id=task_record.id,
    ):
        return TaskHookOutcome(status="success", message="任务已完成")
    try:
        await enrichment_service.finish_enrich_run_in_session(
            session,
            run_id,
            "canceled",
            cancel_reason="cancelled",
            expected_task_id=task_record.id,
        )
        return TaskHookOutcome(status="cancelled", message="任务已取消")
    except EnrichRunStateError:
        run = await enrichment_service.get_enrich_run_hook_alignment_in_session(
            session,
            run_id,
            expected_task_id=task_record.id,
        )
        if run is None:
            return None
        if run["status"] in {"success", "partial"}:
            return TaskHookOutcome(status="success", message="任务已完成")
        if run["status"] in {"partial", "failed", "conflict"}:
            return TaskHookOutcome(status="failed", message="任务执行失败")
        return None


async def _converge_cancelled_run(run_id: str, task_id: str) -> None:
    """best-effort 收敛取消运行；未完成时记录异常并继续传播取消。"""
    try:
        await cancel_enrich_run(
            run_id,
            cancel_reason="cancelled",
            expected_task_id=task_id,
        )
    except EnrichRunStateError:
        return
    except Exception:
        logger.exception("规范加工运行取消收敛失败；继续传播取消")


async def _converge_failed_run(run_id: str, error: str, task_id: str) -> None:
    """best-effort 收敛失败运行；未完成时记录异常并保留原始异常。"""
    try:
        await finish_enrich_run(
            run_id,
            "failed",
            error_message=error,
            expected_task_id=task_id,
        )
    except EnrichRunStateError:
        return
    except Exception:
        logger.exception("规范加工运行失败收敛未完成；继续传播原始异常")
