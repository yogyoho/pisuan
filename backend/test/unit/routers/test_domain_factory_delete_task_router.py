"""删除任务路由的状态码契约。"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from server.routers import domain_factory_router

pytestmark = [pytest.mark.asyncio, pytest.mark.unit]


class _RunningTaskService:
    async def delete_task(self, _task_id: str) -> bool:
        raise ValueError("任务正在执行中（INGESTING），请稍后再删除")


async def test_delete_running_task_returns_409(monkeypatch):
    """执行中的任务不能被删除，路由把业务拒绝映射为 409 而不是 500。"""
    monkeypatch.setattr(
        domain_factory_router,
        "get_domain_factory_service",
        lambda: _RunningTaskService(),
    )

    with pytest.raises(HTTPException) as exc_info:
        await domain_factory_router.delete_task("task-1", current_user=None)

    assert exc_info.value.status_code == 409
    assert "任务正在执行中" in exc_info.value.detail
