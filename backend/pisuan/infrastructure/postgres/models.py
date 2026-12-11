"""显式注册业务和知识 ORM 映射，供 Schema 初始化与测试独立装配。"""

from importlib import import_module

from pisuan.infrastructure.postgres.base import BusinessBase, KnowledgeBase

MODEL_MODULES = (
    "pisuan.modules.agents.models.definitions",
    "pisuan.modules.agents.models.sessions",
    "pisuan.modules.agents.models.cooperation",
    "pisuan.modules.agents.models.inputs",
    "pisuan.modules.agents.models.attachments",
    "pisuan.modules.agents.models.turns",
    "pisuan.modules.agents.models.runs",
    "pisuan.modules.sandbox.models",
    "pisuan.modules.agents.models.session_commands",
    "pisuan.modules.agents.models.messages",
    "pisuan.modules.agents.models.feedback",
    "pisuan.modules.agents.models.scheduled_tasks",
    "pisuan.modules.workspace.models",
    "pisuan.modules.identity.models",
    "pisuan.modules.extensions.skills.models",
    "pisuan.modules.extensions.mcp.models",
    "pisuan.modules.models.tables",
    "pisuan.modules.system.models",
    "pisuan.modules.background_jobs.models",
    "pisuan.modules.knowledge.models",
    # [pisuan-custom] 领域知识工厂 / 环评业务域（29 张表）
    "pisuan.modules.domain_factory.models.domain_factory",
    "pisuan.modules.domain_factory.models.domain_entity",
    # [pisuan-custom] 法规库（标准规范库加工，13 张表）
    "pisuan.modules.domain_factory.models.regulation_library",
)


def load_models() -> tuple:
    """加载全部映射并返回两个独立 metadata。"""
    for module in MODEL_MODULES:
        import_module(module)
    return BusinessBase.metadata, KnowledgeBase.metadata
