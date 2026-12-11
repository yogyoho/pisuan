"""显式加载内置工具并执行注册。"""

# [pisuan-custom] 领域知识工厂的通用工具（知识查询 / 报告写作 / 计算）：与下面的内置工具同一方式注册，
# 任何智能体都可以按需选用；不属于所有 Agent 共有的基础工具，不进 BASE_TOOL_NAMES。
# [pisuan-custom] docx 在线编辑工具（文档写入 / 大纲读取 / 段落替换与追加），同为通用工具。
from pisuan.modules.docx_live import tools as docx_live_tools  # noqa: F401
from pisuan.modules.extensions.tools import domain_factory_tools  # noqa: F401
from pisuan.modules.extensions.tools.builtin import web_search  # noqa: F401
from pisuan.modules.extensions.tools.builtin.ask_user_question import ask_user_question
from pisuan.modules.extensions.tools.builtin.mark_for_improvement import mark_for_improvement
from pisuan.modules.extensions.tools.builtin.ocr_parse_file import ocr_parse_file
from pisuan.modules.extensions.tools.builtin.present_artifacts import present_artifacts

# 所有 Agent 的基础工具；注册、授权和 Skill 门控共享此集合。
BASE_TOOL_NAMES = ("ask_user_question", "mark_for_improvement")

__all__ = [
    "BASE_TOOL_NAMES",
    "ask_user_question",
    "mark_for_improvement",
    "ocr_parse_file",
    "present_artifacts",
]
