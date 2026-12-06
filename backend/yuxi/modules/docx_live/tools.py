"""供 agent 使用的 docx 在线编辑工具。

松耦合要点：工具通过 @tool 装饰器自动注册进全局表，但只有当某个 Agent 的
context.tools 显式列出工具名、或某个 Skill 声明 tool_dependencies 时才会被装载
（见 toolkits/service.py 的 resolve_configured_runtime_tools 与
skills/runtime.py 的 resolve_skill_gated_tools）。因此默认对现有 Agent 零影响。

会话获取顺序（三级回退，模型不需要知道任何 id）：
1. configurable 里的 docx_live_session（上层显式注入，最精确）
2. 线程绑定表（前端已经开过这个文档，复用同一会话）
3. 都没有则按当前 Workdir 懒建一个新会话并绑定线程——这是「配了工具就自动能写」的关键：
   agent 第一次调用写作工具时文档会话自动就绪，前端凭 thread_id 即可打开编辑器。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

from langchain.tools import InjectedToolCallId
from langchain_core.messages import ToolMessage
from langgraph.prebuilt.tool_node import ToolRuntime
from langgraph.types import Command
from pydantic import BaseModel, Field

from yuxi.modules.docx_live import DocxLiveError, SessionService
from yuxi.modules.docx_live.store import SessionStore
from yuxi.modules.extensions.tools.registry import tool
from yuxi.infrastructure.observability.logging import logger

DEFAULT_DOC_FILENAME = os.getenv("DOCX_LIVE_DEFAULT_FILENAME", "报告.docx")


def _runtime_value(runtime: ToolRuntime, key: str) -> str:
    """从 configurable / context / state 三处取一个字符串配置。"""
    config = getattr(runtime, "config", None)
    configurable = config.get("configurable", {}) if isinstance(config, dict) else {}
    for source in (
        configurable if isinstance(configurable, dict) else {},
        getattr(runtime, "context", None),
    ):
        value = source.get(key) if isinstance(source, dict) else getattr(source, key, None)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _default_doc_path(runtime: ToolRuntime) -> Path:
    """新会话默认落在当前 Workdir 的 outputs/ 下，与交付物同目录便于预览。"""
    from yuxi.modules.workspace.paths import user_workdir_host_dir

    uid = _runtime_value(runtime, "uid")
    workdir_relative = _runtime_value(runtime, "workdir_relative_path")
    if not uid or not workdir_relative:
        raise DocxLiveError("当前运行时缺少工作目录，无法新建文档")
    outputs = user_workdir_host_dir(uid, workdir_relative) / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    return outputs / DEFAULT_DOC_FILENAME


def _ensure_session(runtime: ToolRuntime) -> str:
    """取（必要时新建）当前对话的编辑会话 id。"""
    from yuxi.modules.docx_live import threads as thread_index

    session_id = _runtime_value(runtime, "docx_live_session")
    if session_id:
        return session_id

    thread_id = _runtime_value(runtime, "thread_id")
    if not thread_id:
        raise DocxLiveError("当前对话没有绑定 docx 编辑会话")

    bound = thread_index.lookup(thread_id)
    if bound and SessionStore(bound["session_id"]).exists():
        return str(bound["session_id"])

    target = _default_doc_path(runtime)
    service = SessionService.open_document(
        source_path=target,
        title=target.stem,
        created_by=_runtime_value(runtime, "uid"),
        thread_id=thread_id,
    )
    logger.info(f"docx_live 为线程 {thread_id} 自动建立编辑会话：{service.session_id}（{target}）")
    return service.session_id


WRITE_SECTION_DESCRIPTION = """
把一节正文写入用户正在看的 Word 文档，覆盖该节原有内容。

用途：报告写作时把产出的章节正文同步呈现到编辑器里，用户随写随看。

参数：
- heading：节标题全文，必须与文档中已有标题一致（如「1.1 项目背景」）
- body：正文纯文本，用空行分段；不要带 markdown 标记

返回受影响的段落索引；失败会返回错误说明而不会改动文档。
"""


class WriteSectionInput(BaseModel):
    """write_section 的入参。"""

    heading: str = Field(description="节标题全文，需与文档中已有标题一致")
    body: str = Field(description="该节正文，空行分段，不带 markdown 标记")


@tool(
    category="builtin",
    tags=["文档", "写作"],
    display_name="写入文档章节",
    description=WRITE_SECTION_DESCRIPTION,
    args_schema=WriteSectionInput,
)
def docx_write_section(
    heading: str,
    body: str,
    runtime: ToolRuntime,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """把一节正文写入当前编辑会话的 Word 文档。"""
    try:
        session_id = _ensure_session(runtime)
        result = SessionService(session_id).apply("write_section", {"heading": heading, "body": body})
    except DocxLiveError as exc:
        return Command(update={"messages": [ToolMessage(content=f"写入失败：{exc}", tool_call_id=tool_call_id)]})
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"docx_write_section failed: {exc}")
        return Command(update={"messages": [ToolMessage(content=f"写入失败：{exc}", tool_call_id=tool_call_id)]})

    return Command(
        update={
            "messages": [
                ToolMessage(
                    content=f"已写入「{heading}」，影响 {len(result['touched'])} 段，文档现 {result['paragraphs']} 段",
                    tool_call_id=tool_call_id,
                )
            ]
        }
    )


READ_OUTLINE_DESCRIPTION = """
读取用户正在看的 Word 文档的标题结构，返回每级标题及其段落索引。

写章节前先调用它确认标题原文，避免标题对不上导致写入失败。
"""


class ReadOutlineInput(BaseModel):
    """read_outline 无需业务入参，只留一个占位字段。

    不能用空 schema：langchain 的 BaseTool._to_args_and_kwargs 对「空 BaseModel」
    有特判（StructuredTool with no args），会直接返回空参数，导致 ToolNode 注入的
    runtime 被整体丢弃——工具能跑但永远拿不到会话，只能返回「缺少运行时上下文」。
    保留一个模型可忽略的占位字段即可走正常解析分支，注入的 runtime 随之保留。
    与 list_kbs 的处理方式一致。
    """

    dummy: str = Field(default="", description="占位参数，无需填写")


@tool(
    category="builtin",
    tags=["文档", "写作"],
    display_name="读取文档大纲",
    description=READ_OUTLINE_DESCRIPTION,
    args_schema=ReadOutlineInput,
)
def docx_read_outline(dummy: str = "", runtime: ToolRuntime = None) -> dict:
    """返回当前编辑会话文档的标题大纲。"""
    if runtime is None:
        return {"error": "缺少运行时上下文，无法定位当前编辑文档"}
    try:
        session_id = _ensure_session(runtime)
        service = SessionService(session_id)
        state = service.state()
        return {
            "title": state["title"],
            "paragraphs": state["paragraphs"],
            "outline": state["outline"],
        }
    except DocxLiveError as exc:
        return {"error": str(exc)}


PATCH_PARAGRAPH_DESCRIPTION = """
精确修改文档的某一段（按段落索引），用于局部修订而非整节重写。

参数：
- index：段落索引，从 docx_read_outline 或上次写入的返回值获得
- text：新的整段文字
"""


class PatchParagraphInput(BaseModel):
    """replace_paragraph 的入参。"""

    index: int = Field(description="段落索引")
    text: str = Field(description="新的整段文字")


@tool(
    category="builtin",
    tags=["文档", "写作"],
    display_name="替换文档段落",
    description=PATCH_PARAGRAPH_DESCRIPTION,
    args_schema=PatchParagraphInput,
)
def docx_replace_paragraph(
    index: int,
    text: str,
    runtime: ToolRuntime,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """按段落索引替换整段文字。"""
    try:
        session_id = _ensure_session(runtime)
        result = SessionService(session_id).apply("replace_paragraph", {"index": index, "text": text})
    except DocxLiveError as exc:
        return Command(update={"messages": [ToolMessage(content=f"替换失败：{exc}", tool_call_id=tool_call_id)]})
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"docx_replace_paragraph failed: {exc}")
        return Command(update={"messages": [ToolMessage(content=f"替换失败：{exc}", tool_call_id=tool_call_id)]})

    return Command(
        update={
            "messages": [
                ToolMessage(content=f"已替换第 {index} 段", tool_call_id=tool_call_id)
            ]
        }
    )


APPEND_SECTION_DESCRIPTION = """
在文档末尾按顺序追加内容，用于从零构建报告章节（先追加章标题，再追加正文段）。

与 docx_write_section 的区别：
- docx_write_section：文档里已有该标题，覆盖其下正文（改稿场景）
- docx_append_section：文档里还没有该标题，往末尾续写（新写场景）

参数：
- text：要追加的文字
- heading_level：0 表示普通正文段（默认）；1/2/3 表示追加一级/二级/三级标题

建议每次调用只做一件事，便于用户逐段看到内容浮现。
"""


class AppendSectionInput(BaseModel):
    """append_section 的入参。"""

    text: str = Field(description="要追加的文字，不带 markdown 标记")
    heading_level: int = Field(
        default=0,
        ge=0,
        le=9,
        description="0=正文段落；1/2/3=对应层级标题",
    )


@tool(
    category="builtin",
    tags=["文档", "写作"],
    display_name="追加文档内容",
    description=APPEND_SECTION_DESCRIPTION,
    args_schema=AppendSectionInput,
)
def docx_append_section(
    text: str,
    heading_level: int,
    runtime: ToolRuntime,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """在文档末尾追加段落或标题。"""
    try:
        session_id = _ensure_session(runtime)
        result = SessionService(session_id).apply(
            "append_paragraph", {"text": text, "heading_level": int(heading_level or 0)}
        )
    except DocxLiveError as exc:
        return Command(update={"messages": [ToolMessage(content=f"追加失败：{exc}", tool_call_id=tool_call_id)]})
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"docx_append_section failed: {exc}")
        return Command(update={"messages": [ToolMessage(content=f"追加失败：{exc}", tool_call_id=tool_call_id)]})

    kind = f"第 {heading_level} 级标题" if heading_level else "正文段"
    return Command(
        update={
            "messages": [
                ToolMessage(
                    content=f"已追加{kind}（第 {result['touched'][0]} 段）：{text[:30]}",
                    tool_call_id=tool_call_id,
                )
            ]
        }
    )
