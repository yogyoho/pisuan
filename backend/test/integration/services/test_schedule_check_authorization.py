"""启动校验对调度复核函数在场的集成测试（真实 PostgreSQL）。"""

from __future__ import annotations

import os
import uuid
from unittest.mock import AsyncMock

import pytest
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from test.integration.support.postgres_schema import (
    drop_isolated_schema as _drop_isolated_schema,
)
from pisuan.infrastructure.postgres.connection import postgres_conninfo
from pisuan.infrastructure.postgres.schema import require_current_schema
from pisuan.migrations import main as schema_bootstrap
from pisuan.modules.schedules.script_check_authorization import SCHEDULE_CHECK_OWNER_FUNCTION

pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.self_managed_resources]


async def _fresh_isolated_manager(monkeypatch, prefix: str):
    """按 fresh baseline 先例装配隔离 manager（checkpointer 池指向隔离 Schema）。"""
    from test.integration.support.postgres_schema import scoped_manager

    schema = f"{prefix}_{uuid.uuid4().hex[:16]}"
    admin = create_async_engine(os.environ["POSTGRES_URL"], pool_pre_ping=True)
    async with admin.begin() as conn:
        await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_async_engine(
        os.environ["POSTGRES_URL"],
        pool_pre_ping=True,
        connect_args={"server_settings": {"search_path": schema}},
    )
    manager = scoped_manager(engine)
    manager.AsyncSession = async_sessionmaker(engine, expire_on_commit=False)
    pool = AsyncConnectionPool(
        conninfo=postgres_conninfo(os.environ["POSTGRES_URL"]),
        kwargs={"autocommit": True, "options": f"-c search_path={schema}"},
        open=False,
    )
    manager.langgraph_pool = pool
    monkeypatch.setattr(manager, "initialize", lambda: None)
    monkeypatch.setattr(manager, "close", AsyncMock())
    await pool.open()
    return schema, admin, engine, manager


async def test_missing_schedule_check_function_fails_startup_verify(monkeypatch):
    """代码拥有的复核函数缺席时，运行进程启动校验必须显式失败（欠账不得静默）。"""
    monkeypatch.setenv("SANDBOX_BACKEND", "container")
    monkeypatch.delenv("SANDBOX_POSTGRES_PASSWORD", raising=False)
    schema, admin, engine, manager = await _fresh_isolated_manager(monkeypatch, "pytest_sched_check")
    try:
        # fresh baseline 不安装复核函数（安装器在 app-init 后续阶段）。
        await schema_bootstrap.initialize_schema(manager)
        with pytest.raises(RuntimeError, match=SCHEDULE_CHECK_OWNER_FUNCTION):
            await require_current_schema(manager)
    finally:
        await _drop_isolated_schema(schema, admin, engine)


async def test_present_schedule_check_function_passes_startup_verify(monkeypatch):
    """复核函数在场时启动校验放行，与 app-init 安装后的正常运行一致。"""
    monkeypatch.setenv("SANDBOX_BACKEND", "container")
    schema, admin, engine, manager = await _fresh_isolated_manager(monkeypatch, "pytest_sched_check")
    try:
        await schema_bootstrap.initialize_schema(manager)
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    f"CREATE FUNCTION {SCHEDULE_CHECK_OWNER_FUNCTION}(text, text, text) RETURNS text LANGUAGE sql STABLE AS $$ SELECT $1 $$"
                )
            )
        await require_current_schema(manager)
    finally:
        await _drop_isolated_schema(schema, admin, engine)


async def test_schedule_check_function_not_required_without_container_backend(monkeypatch):
    """非 container 且非内置角色的部署不依赖该函数，启动校验不得误报。"""
    monkeypatch.setenv("SANDBOX_BACKEND", "cube")
    monkeypatch.delenv("SANDBOX_POSTGRES_PASSWORD", raising=False)
    schema, admin, engine, manager = await _fresh_isolated_manager(monkeypatch, "pytest_sched_check")
    try:
        await schema_bootstrap.initialize_schema(manager)
        await require_current_schema(manager)
    finally:
        await _drop_isolated_schema(schema, admin, engine)


async def test_schedule_check_not_required_when_backend_undeclared(monkeypatch):
    """未显式声明 SANDBOX_BACKEND 时启动校验不 enforcement，既有隔离库场景不受影响。"""
    monkeypatch.delenv("SANDBOX_BACKEND", raising=False)
    monkeypatch.delenv("SANDBOX_POSTGRES_PASSWORD", raising=False)
    schema, admin, engine, manager = await _fresh_isolated_manager(monkeypatch, "pytest_sched_check")
    try:
        await schema_bootstrap.initialize_schema(manager)
        await require_current_schema(manager)
    finally:
        await _drop_isolated_schema(schema, admin, engine)
