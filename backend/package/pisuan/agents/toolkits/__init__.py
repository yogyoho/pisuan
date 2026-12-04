# toolkits 包

# 触发各模块的 @tool 装饰器执行，自动注册工具
from . import buildin, debug
from .kbs import get_common_kb_tools

# 工具获取函数
from .registry import (
    ToolExtraMetadata,
    get_all_extra_metadata,
    get_all_tool_instances,
    get_extra_metadata,
    tool,
)

# [pisuan-custom] docx 在线编辑工具（可选扩展）。
# 只是让 @tool 装饰器把工具登记进全局表，好让 Agent 配置的「工具」列表里能勾选它；
# 是否装载到某个 Agent 仍由 context.tools / Skill 的 tool_dependencies 决定，
# 未勾选时对现有 Agent 完全无影响。装载失败不阻断主流程。
try:
    from pisuan.extensions.docx_live import bootstrap as _docx_live_bootstrap

    _docx_live_bootstrap.ensure_tools_registered()
except Exception:  # noqa: BLE001
    import logging

    logging.getLogger(__name__).warning("docx_live 工具注册失败，编辑器写入能力不可用", exc_info=True)

__all__ = [
    "get_extra_metadata",
    "get_all_extra_metadata",
    "get_all_tool_instances",
    "ToolExtraMetadata",
    "tool",
    "get_common_kb_tools",
    # 触发各模块的 @tool 装饰器执行，自动注册工具
    "buildin",
    "debug",
]
