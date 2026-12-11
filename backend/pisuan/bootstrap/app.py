# ruff: noqa: E402  # 入口必须先加载环境。
"""部署时统一初始化 Schema 与代码拥有的共享持久内容。"""

import asyncio

from pisuan.bootstrap.environment import load_environment

load_environment()

from pisuan.bootstrap.options import ensure_options_in_db
from pisuan.infrastructure.observability.logging import logger
from pisuan.infrastructure.postgres.manager import pg_manager
from pisuan.infrastructure.postgres.models import load_models
from pisuan.migrations.main import initialize_schema
from pisuan.migrations.sandbox_role import ensure_sandbox_role
from pisuan.migrations.schema import schema_migration_lock
from pisuan.modules.agents.services.configuration import initialize_agent_presets
from pisuan.modules.domain_factory.seeds import seed_domain_factory_builtin_data
from pisuan.modules.extensions.mcp.service import ensure_builtin_mcp_servers_in_db
from pisuan.modules.extensions.plugins.registry import get_plugins
from pisuan.modules.extensions.skills.builtin.sync import init_builtin_skills
from pisuan.modules.models.providers.service import ensure_builtin_model_providers_in_db
from pisuan.modules.sandbox.environment import validate_sandbox_configuration


async def main() -> None:
    """串行准备共享内容；部分阶段失败保留已提交数据，修正后幂等重跑。"""
    backend = validate_sandbox_configuration()
    get_plugins()
    load_models()
    pg_manager.initialize()
    try:
        async with schema_migration_lock(pg_manager):
            logger.info("app-init: schema")
            await initialize_schema(pg_manager)
            await ensure_sandbox_role(backend)
            logger.info("app-init: options and model providers")
            async with pg_manager.get_async_session_context() as session:
                await ensure_options_in_db(session)
                await ensure_builtin_model_providers_in_db(session)
            logger.info("app-init: agent presets")
            async with pg_manager.get_async_session_context() as session:
                await initialize_agent_presets(session)
            logger.info("app-init: builtin MCP definitions")
            await ensure_builtin_mcp_servers_in_db()
            logger.info("app-init: builtin Skills")
            async with pg_manager.get_async_session_context() as session:
                await init_builtin_skills(session)
            # [pisuan-custom] 领域知识工厂内置种子（五阶段文件夹 / 词表改名裁决 / 实体六分类）
            logger.info("app-init: domain factory seeds")
            async with pg_manager.get_async_session_context() as session:
                await seed_domain_factory_builtin_data(session)
            logger.info("app-init: complete")
    finally:
        await pg_manager.close()


if __name__ == "__main__":
    asyncio.run(main())
