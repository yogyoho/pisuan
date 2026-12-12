"""为 Compose 自带 PostgreSQL 准备独立执行器身份。"""

import os

import psycopg
from psycopg import sql

from pisuan.infrastructure.postgres.connection import postgres_conninfo
from pisuan.modules.schedules.script_check_authorization import SCHEDULE_CHECK_OWNER_FUNCTION, scheduled_check_owner_query


def sandbox_check_authorization_required() -> bool:
    """判断当前部署是否要求调度复核函数在场；仅在部署显式声明 container 或内置角色时生效。

    与 ensure_sandbox_role 的安装条件同源，但未设 SANDBOX_BACKEND 时不视作 container：
    启动校验只在部署声明意图处 enforcement，避免对未声明环境（含测试隔离库）误报。
    """
    builtin_role = bool(os.getenv("SANDBOX_POSTGRES_PASSWORD")) and not os.getenv("SANDBOX_POSTGRES_URL")
    backend = os.environ.get("SANDBOX_BACKEND")
    return builtin_role or (backend is not None and backend.strip().lower() == "container")


async def ensure_sandbox_role(backend: str) -> None:
    """安装 Runner 授权入口。内置库自动授权，外部库由部署方管理角色。"""
    password = os.getenv("SANDBOX_POSTGRES_PASSWORD")
    builtin_role = bool(password) and not os.getenv("SANDBOX_POSTGRES_URL")
    if not builtin_role and backend != "container":
        return
    async with await psycopg.AsyncConnection.connect(postgres_conninfo(os.environ["POSTGRES_URL"])) as conn:
        if not builtin_role:
            await sync_schedule_check_authorization(conn, runner_role=None, enabled=True)
            return
        role = await conn.execute("SELECT 1 FROM pg_roles WHERE rolname='pisuan_sandbox'")
        if not await role.fetchone():
            await conn.execute(sql.SQL("CREATE ROLE pisuan_sandbox LOGIN PASSWORD {}").format(sql.Literal(password)))
        await sync_schedule_check_authorization(conn, runner_role="pisuan_sandbox", enabled=backend == "container")
        # 切回 Container 后撤回 Cube 专用的资源权限。
        if backend != "cube":
            await conn.execute("REVOKE ALL ON user_sandboxes, sandbox_commands FROM pisuan_sandbox")
        await conn.execute("GRANT SELECT (uid, env) ON agent_envs TO pisuan_sandbox")
        await conn.execute(
            "GRANT SELECT, UPDATE (status, claimed_at, executor_id, observed_at, process_ref, cleanup_pending, "
            "output, output_position, output_incomplete, truncated, exit_code) ON session_commands TO pisuan_sandbox"
        )
        if backend == "cube":
            await conn.execute("GRANT SELECT, INSERT, UPDATE ON user_sandboxes TO pisuan_sandbox")
            await conn.execute("GRANT SELECT, DELETE ON sandbox_commands TO pisuan_sandbox")


async def sync_schedule_check_authorization(conn: psycopg.AsyncConnection, *, runner_role: str | None, enabled: bool) -> None:
    """限定 Runner 只能复核检查归属，函数使用安装时的业务 Schema。"""
    (schema,) = await (await conn.execute("SELECT current_schema()")).fetchone()
    function = sql.SQL("{}(text, text, text)").format(sql.Identifier(schema, SCHEDULE_CHECK_OWNER_FUNCTION))
    body = sql.Literal(scheduled_check_owner_query(schema=schema).as_string(conn))
    await conn.execute(
        sql.SQL(
            "CREATE OR REPLACE FUNCTION {} RETURNS text LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO pg_catalog, pg_temp AS {}"
        ).format(function, body)
    )
    await conn.execute(sql.SQL("REVOKE ALL ON FUNCTION {} FROM PUBLIC").format(function))
    if runner_role is not None:
        if enabled:
            await conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(function, sql.Identifier(runner_role)))
        else:
            await conn.execute(sql.SQL("REVOKE EXECUTE ON FUNCTION {} FROM {}").format(function, sql.Identifier(runner_role)))
