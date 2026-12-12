"""运行进程的 PostgreSQL schema 版本只读校验。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import text

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection

    from pisuan.infrastructure.postgres.manager import PostgresManager

BUSINESS_SCHEMA_VERSION = 12
KNOWLEDGE_SCHEMA_VERSION = 2
SCHEMA_VERSION_TABLE = "pisuan_schema_migrations"


async def get_schema_versions(manager: PostgresManager) -> dict[str, int]:
    """读取当前数据库已完成的 Pisuan Schema 版本。"""
    manager.require_initialized()
    async with manager.async_engine.connect() as conn:
        exists = await conn.scalar(
            text("SELECT to_regclass(:table_name) IS NOT NULL"),
            {"table_name": SCHEMA_VERSION_TABLE},
        )
        if not exists:
            return {}
        rows = await conn.execute(text(f"SELECT domain, version FROM {SCHEMA_VERSION_TABLE}"))
        return {str(row.domain): int(row.version) for row in rows}


async def require_current_schema(manager: PostgresManager) -> None:
    """只读校验运行进程需要的 Schema 域均为精确当前版本。"""
    versions = await get_schema_versions(manager)
    required = {
        "business": BUSINESS_SCHEMA_VERSION,
        "knowledge": KNOWLEDGE_SCHEMA_VERSION,
    }
    mismatches = [
        f"{domain}={versions.get(domain, 'missing')} (required {version})"
        for domain, version in required.items()
        if versions.get(domain) != version
    ]
    if "initializing" in versions:
        mismatches.append("fresh initialization is in progress")
    if mismatches:
        detail = ", ".join(mismatches)
        raise RuntimeError(f"Database schema initialization is incomplete or incompatible: {detail}")
    await require_workspace_schema(manager)
    await require_schedule_check_authorization(manager)


async def require_schedule_check_authorization(manager: PostgresManager) -> None:
    """核对运行进程依赖的调度复核函数已由 app-init 安装，欠账在启动时显式失败。"""
    # 延迟导入避免 infra→migrations 顶层反向依赖（manager.schema_migration_lock 同款先例）。
    from pisuan.migrations.sandbox_role import sandbox_check_authorization_required
    from pisuan.modules.schedules.script_check_authorization import SCHEDULE_CHECK_OWNER_FUNCTION

    if not sandbox_check_authorization_required():
        return
    async with manager.async_engine.connect() as conn:
        exists = await conn.scalar(
            text("SELECT to_regprocedure(:signature) IS NOT NULL"),
            {"signature": f"{SCHEDULE_CHECK_OWNER_FUNCTION}(text, text, text)"},
        )
    if not exists:
        raise RuntimeError(
            "Database schema initialization is incomplete or incompatible: "
            f"{SCHEDULE_CHECK_OWNER_FUNCTION} is missing; rerun app-init (pisuan.bootstrap.app) "
            "to install code-owned runtime objects"
        )


async def require_workspace_schema(manager: PostgresManager) -> None:
    """区分当前业务基线与其他同编号的开发库。"""
    async with manager.async_engine.connect() as conn:
        await require_schema_table(conn, "workspace_recent_files")
        await require_schema_table(conn, "workspace_usage")


async def require_schema_table(conn: AsyncConnection, table_name: str) -> None:
    """核对版本号所代表的实际表已经存在。"""
    exists = await conn.scalar(text("SELECT to_regclass(:table_name) IS NOT NULL"), {"table_name": table_name})
    if not exists:
        raise RuntimeError(f"Database schema initialization is incomplete or incompatible: {table_name} is missing")
