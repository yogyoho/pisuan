"""领域工厂删除守卫与模板图谱路由的真实 HTTP 契约。"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete, select

from pisuan.storage.postgres.manager import pg_manager
from pisuan.storage.postgres.models_domain_factory import DomainFactoryDomain, DomainFactoryTask

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture(autouse=True)
async def _dispose_engine_after():
    """测试进程的 pg_manager 单例绑定本事件循环，结束前释放连接池。"""
    yield
    await pg_manager.close()
    pg_manager.async_engine = None
    pg_manager.AsyncSession = None
    pg_manager._initialized = False


async def _create_running_task(task_id: str) -> None:
    """在真实 PostgreSQL 中创建一个执行中任务，供 HTTP 删除守卫使用。"""
    async with pg_manager.get_async_session_context() as session:
        domain_id = await session.scalar(select(DomainFactoryDomain.id).limit(1))
        if domain_id is None:
            domain = DomainFactoryDomain(code="delete_guard_test", name="删除守卫测试")
            session.add(domain)
            await session.flush()
            domain_id = domain.id
        session.add(
            DomainFactoryTask(
                id=task_id,
                domain_id=domain_id,
                file_name="delete-guard.docx",
                storage_path="/tmp/delete-guard.docx",
                status="PARSING",
            )
        )
        await session.commit()


async def _task_status(task_id: str) -> str | None:
    async with pg_manager.get_async_session_context() as session:
        return await session.scalar(select(DomainFactoryTask.status).where(DomainFactoryTask.id == task_id))


async def test_delete_running_task_returns_409_and_keeps_row(test_client, admin_headers):
    """执行中任务经真实 HTTP 删除时返回 409，PostgreSQL task 行保留。"""
    task_id = f"task_delete_guard_{uuid.uuid4().hex[:10]}"
    await _create_running_task(task_id)
    try:
        res = await test_client.delete(f"/api/domain-factory/tasks/{task_id}", headers=admin_headers)
        assert res.status_code == 409, res.text
        assert "任务正在执行中" in res.text
        assert await _task_status(task_id) == "PARSING"
    finally:
        async with pg_manager.get_async_session_context() as session:
            await session.execute(delete(DomainFactoryTask).where(DomainFactoryTask.id == task_id))
            await session.commit()


async def test_template_graph_requires_admin(test_client, admin_headers, standard_user):
    """模板图谱路由由 admin 依赖执行最终授权，未认证和普通用户都被拒绝。"""
    unauthenticated = await test_client.get("/api/domain-factory/template-graph")
    assert unauthenticated.status_code in (401, 403), unauthenticated.text

    standard = await test_client.get("/api/domain-factory/template-graph", headers=standard_user["headers"])
    assert standard.status_code in (401, 403), standard.text

    admin = await test_client.get("/api/domain-factory/template-graph?scope=std", headers=admin_headers)
    assert admin.status_code == 200, admin.text
    payload = admin.json()
    assert payload["scope"] == "std"
    assert isinstance(payload["nodes"], list)
    assert isinstance(payload["edges"], list)


async def test_template_graph_unknown_scope_returns_400(test_client, admin_headers):
    """未知 scope 由服务显式拒绝，路由映射为 400 而不是 500。"""
    res = await test_client.get("/api/domain-factory/template-graph?scope=bad", headers=admin_headers)
    assert res.status_code == 400, res.text
    assert "scope" in res.text
