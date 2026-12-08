"""领域知识工厂的后台作业登记与终态钩子结果。

0.7 线用 `tasker.enqueue(...)` / `tasker.enqueue_unique_by_payload(...)`（登记与投递一步完成）。
上游 0.8 的 BackgroundJob 把两者拆开：先在事务内登记持久记录，**提交后**再显式投递；
只登记不投递的任务会留在 pending，永远不被执行。本模块把这两步封起来，供路由与 service 调用。

作业类型的注册在上游 `modules/background_jobs/registry.py` 的 JOB_DEFINITIONS 末尾
（与 0.7 线 task_registry.py 的注册逐项对应，含 success_function / failure_function）。
"""

from dataclasses import dataclass
from typing import Any, Literal

from pisuan.infrastructure.postgres.manager import pg_manager
from pisuan.modules.background_jobs.dispatch import dispatch_job, register_job_in_session


@dataclass(frozen=True)
class TaskHookOutcome:
    """终态钩子返回的作业终态修正；message 表达用户可观察的结果说明。

    上游 0.8 的成功钩子不返回值（`Awaitable[None]`），无法把一次「正常返回但业务失败」的执行
    改判为失败。领域工厂的入库流水线恰是如此：失败分支 `return {"error": ...}` 而不抛异常，
    没有它任务中心会把入库失败显示成「已完成」。上游 repository.finish_owned 已按结构读取
    本对象（见其中的 [pisuan-custom] 段），本层不 import 业务模块。
    """

    status: Literal["success", "failed", "cancelled"]
    message: str

    def __post_init__(self) -> None:
        if self.status not in {"success", "failed", "cancelled"}:
            raise ValueError(f"TaskHookOutcome.status 必须是 success/failed/cancelled: got {self.status!r}")


async def enqueue_domain_factory_job(
    *,
    name: str,
    job_type: str,
    payload: dict[str, Any],
    payload_match: dict[str, Any] | None = None,
) -> tuple[str, bool]:
    """登记一个领域工厂后台作业并在事务提交后投递。返回 (job_id, 是否新建)。

    payload_match 给定时，同一 job_type 下已有匹配的活跃作业则不新建、不重复投递。
    """
    async with pg_manager.get_async_session_context() as session:
        job, created = await register_job_in_session(
            session,
            name=name,
            job_type=job_type,
            payload=payload,
            payload_match=payload_match,
        )
    if created:
        await dispatch_job(job.id)
    return job.id, created
