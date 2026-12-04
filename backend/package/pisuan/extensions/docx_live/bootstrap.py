"""docx_live 工具的启用开关。

三种启用方式，任选其一（默认全关，对现有 Agent 零影响）：

1. Agent 配置显式列出工具名：
   context.tools += ["docx_write_section", "docx_read_outline"]

2. Skill 声明依赖：
   SKILL.md frontmatter 写 tool_dependencies: ["docx_write_section"]

3. 进程级自动装载（最省事，但会影响所有 Agent 的工具表）：
   设置环境变量 DOCX_LIVE_AUTOLOAD=1，startup 时调用 ensure_tools_registered()

前两种是推荐路径：工具只在需要的 Agent/Skill 上出现，不改全局行为。
"""

from __future__ import annotations

import os

_registered = False


def ensure_tools_registered() -> bool:
    """导入 tools 模块以触发 @tool 自动注册；重复调用安全。"""
    global _registered
    if _registered:
        return True
    try:
        from pisuan.extensions.docx_live import tools as _tools  # noqa: F401
    except Exception:  # noqa: BLE001 - 工具装载失败不能阻断主流程
        from pisuan.utils import logger

        logger.warning("docx_live 工具装载失败，编辑器写入能力不可用", exc_info=True)
        return False
    _registered = True
    return True


def autoload_enabled() -> bool:
    return os.getenv("DOCX_LIVE_AUTOLOAD", "").strip().lower() in {"1", "true", "yes", "on"}
