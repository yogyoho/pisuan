import asyncio
import os
import re
import tempfile
import unicodedata
from contextlib import suppress
from pathlib import Path, PurePosixPath
from typing import Annotated

import httpx
from langchain.tools import InjectedToolCallId
from langchain_core.messages import ToolMessage
from langchain_core.tools import InjectedToolArg, tool as langchain_tool
from langgraph.prebuilt.tool_node import ToolRuntime
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field, field_validator

from pisuan.agents.backends.paths import (
    VIRTUAL_PATH_PREFIX,
    VIRTUAL_SKILLS_PATH,
)
from pisuan.agents.backends.sandbox import ProvisionerSandboxBackend
from pisuan.agents.toolkits.registry import ToolExtraMetadata, _all_tool_instances, _extra_registry, tool
from pisuan.config.options import system_options
from pisuan.repositories.domain_factory_repository import (
    GENERAL_DOMAIN_CODE,
    DomainFactoryRepository,
    _normalize_report_type,
)
from pisuan.utils import logger
from pisuan.utils.question_utils import normalize_questions

# [pisuan-custom] W0 取用率埋点：工厂产物读取类工具的取用留痕（fire-and-forget，
# 埋点失败绝不阻断工具主流程）。台账表 domain_factory_tool_usage，只增不改。
_tracking_tasks: set = set()


class ChapterOutlineInput(BaseModel):
    domain: str
    report_type: str
    canonical_chapter_key: str
    kb_id: str | None = None


class ChapterKeysInput(BaseModel):
    domain: str
    report_type: str
    kb_id: str | None = None


class LeafSectionsInput(BaseModel):
    domain: str
    report_type: str
    kb_id: str | None = None


class TemplatesInput(BaseModel):
    domain: str
    report_type: str
    canonical_chapter_key: str | None = None
    section_key: str | None = None
    chapter_no: str | None = None
    include_descendants: bool = False
    kb_id: str | None = None

    @field_validator("canonical_chapter_key", "section_key", "chapter_no", mode="before")
    @classmethod
    def _coerce_text(cls, value):
        """整数章号转字符串；非整数浮点拒绝，避免 3.10 被解析成 3.1 后静默查错节。"""
        if isinstance(value, bool):
            return value
        if isinstance(value, int):
            return str(value)
        if isinstance(value, float):
            if value.is_integer():
                return str(int(value))
            raise ValueError('模板范围参数请用字符串传入，例如 "3.1"；数字 3.10 会被解析成 3.1')
        return value


class RegionalFactInput(BaseModel):
    fact_type: str
    region_key: str | None = None
    q: str | None = None
    kb_id: str | None = None


def _track_usage(
    tool_name: str,
    *,
    domain: str | None = None,
    report_type: str | None = None,
    args_summary: dict | None = None,
    result_count: int = 0,
    source: str | None = None,
) -> None:
    async def _run():
        try:
            repo = DomainFactoryRepository()
            await repo.record_tool_usage(
                tool_name=tool_name,
                domain=domain,
                report_type=report_type,
                args_summary=args_summary,
                result_count=result_count,
                source=source,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"[tool-usage] 埋点失败(忽略): {tool_name} - {exc}")

    task = asyncio.create_task(_run())
    _tracking_tasks.add(task)
    task.add_done_callback(_tracking_tasks.discard)


async def _resolve_graph_scope(
    kb_id: str | None, runtime: ToolRuntime | None
) -> tuple[str, str]:
    """解析并校验图谱查询边界；零库、多库、不可见库、混合归属都必须显式拒绝。"""
    resolved = str(kb_id or "").strip()
    context = getattr(runtime, "context", None) if runtime is not None else None
    enabled = getattr(context, "knowledges", None) if context is not None else None
    enabled_ids = [str(value).strip() for value in (enabled or []) if str(value).strip()]
    if resolved:
        if not enabled_ids:
            raise ValueError("无法确认知识库会话可见性，已拒绝查询")
        if resolved not in enabled_ids:
            raise ValueError(f"知识库不在当前会话可见范围内: {resolved}")
    if not resolved:
        if len(enabled_ids) == 1:
            resolved = enabled_ids[0]
        elif not enabled_ids:
            raise ValueError("未指定 kb_id，且当前会话没有启用知识库")
        else:
            raise ValueError("当前会话启用了多个知识库，必须显式指定 kb_id")
    if not resolved:
        raise ValueError("无法解析图谱查询归属，请显式指定 kb_id")
    info = await DomainFactoryRepository().get_kb_attribution(resolved)
    if info.get("mixed"):
        raise ValueError(f"知识库存在混合归属，已拒绝查询: {resolved}")
    if not info.get("bound"):
        raise ValueError(f"知识库尚未绑定知识工厂入库归属，已拒绝查询: {resolved}")
    return resolved, str(info.get("attribution") or "")


_OCR_OUTPUT_DIR_NAME = "ocr"
_OCR_PREVIEW_LIMIT = 1200
_SAFE_OUTPUT_STEM_RE = re.compile(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+")


_DOUBAO_SEARCH_URL = "https://open.feedcoopapi.com/search_api/web_search"

DOUBAO_SEARCH_DESCRIPTION = """执行网络网页搜索，通过豆包联网搜索获取实时高质量互联网网页内容、新闻和站点资料。

适用场景：
1. 获取最新的时事新闻、即时信息或最新科技动态
2. 检索特定网站的内容（通过 sites 参数指定）
3. 查找指定时间范围内发布的新闻或文章（通过 time_range 参数过滤）

参数使用建议：
- query: 输入简短清晰的搜索关键词或简短提问
- count: 默认 10 条，深度调研可适当调大（最多 50 条）
- time_range: 需要最新消息或时效性强的资讯时建议传入 'OneDay'、'OneWeek' 或 'OneMonth'
- sites: 仅需特定站点（如官媒、平台）时传入站点域名
"""


class DoubaoSearchInput(BaseModel):
    query: str = Field(description="搜索查询词，1-100字符，必须精准描述检索需求")
    count: int = Field(default=10, ge=1, le=50, description="返回搜索结果数量，支持 1-50 条，默认 10 条")
    time_range: str | None = Field(
        default=None,
        description=(
            "按发文时间筛选结果。可选枚举值:\n"
            "- 'OneDay': 近24小时内\n"
            "- 'OneWeek': 近1周内\n"
            "- 'OneMonth': 近1个月内\n"
            "- 'OneYear': 近1年内\n"
            "- 'YYYY-MM-DD..YYYY-MM-DD': 自定义日期范围区间 (如 '2025-01-01..2025-12-31')"
        ),
    )
    sites: list[str] | None = Field(
        default=None, description="指定限定搜索的完整域名列表 (如 ['sohu.com', '163.com'])，最多支持 20 个站点"
    )
    block_hosts: list[str] | None = Field(
        default=None, description="指定屏蔽的搜索域名列表 (如 ['example.com'])，最多支持 5 个站点"
    )
    content_format: str = Field(
        default="text", description="正文返回格式，支持 'text' (纯文本) 或 'markdown' (Markdown 格式)，默认 'text'"
    )


def _build_doubao_search_payload(
    query: str,
    count: int,
    time_range: str | None,
    sites: list[str] | None,
    block_hosts: list[str] | None,
    content_format: str,
) -> dict:
    filter_obj: dict[str, str | bool] = {"NeedUrl": True}
    if sites:
        filter_obj["Sites"] = "|".join(sites[:20])
    if block_hosts:
        filter_obj["BlockHosts"] = "|".join(block_hosts[:5])

    payload = {
        "Query": query[:100],
        "SearchType": "web",
        "Count": min(max(1, count), 50),
        "Filter": filter_obj,
        "ContentFormats": "markdown" if content_format.lower() == "markdown" else "text",
    }
    if time_range:
        payload["TimeRange"] = time_range
    return payload


def _parse_doubao_search_response(query: str, data: dict) -> dict:
    error_info = data.get("ResponseMetadata", {}).get("Error")
    if error_info:
        logger.error(f"Doubao search API returned error: {error_info}")
        return {"query": query, "results": [], "error": error_info.get("Message", "Unknown error")}

    result_data = data.get("Result") or {}
    results = []
    for item in result_data.get("WebResults") or []:
        res_item = {
            "title": item.get("Title") or "",
            "url": item.get("Url") or "",
            "content": item.get("Summary") or item.get("Snippet") or item.get("Content") or "",
            "score": item.get("RankScore"),
        }
        if item.get("SiteName"):
            res_item["site_name"] = item["SiteName"]
        if item.get("PublishTime"):
            res_item["publish_time"] = item["PublishTime"]
        results.append(res_item)

    return {
        "query": query,
        "results": results,
        "response_time": result_data.get("TimeCost", 0) / 1000.0,
    }


@langchain_tool("web_search", args_schema=DoubaoSearchInput, description=DOUBAO_SEARCH_DESCRIPTION)
def _doubao_search(
    query: str,
    count: int = 10,
    time_range: str | None = None,
    sites: list[str] | None = None,
    block_hosts: list[str] | None = None,
    content_format: str = "text",
) -> dict:
    api_key = os.getenv("DOUBAO_SEARCH_API_KEY")
    if not api_key:
        return {"query": query, "results": [], "error": "DOUBAO_SEARCH_API_KEY 未配置"}

    payload = _build_doubao_search_payload(query, count, time_range, sites, block_hosts, content_format)
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(_DOUBAO_SEARCH_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.error(f"Doubao search failed: {exc}")
        return {"query": query, "results": [], "error": str(exc)}

    return _parse_doubao_search_response(query, data)


def _create_doubao_search():
    """Create the Doubao web search tool instance."""
    return _doubao_search


def _create_tavily_search():
    """Create the Tavily web search tool instance with tool name web_search."""
    from langchain_tavily import TavilySearch

    return TavilySearch(name="web_search")


# provider -> (required env var, factory, display name)
_WEB_SEARCH_PROVIDERS = {
    "doubao": ("DOUBAO_SEARCH_API_KEY", _create_doubao_search, "豆包 网页搜索"),
    "tavily": ("TAVILY_API_KEY", _create_tavily_search, "Tavily 网页搜索"),
}


def _resolve_web_search_provider() -> str | None:
    """Resolve the web search provider to use from WEB_SEARCH_PROVIDER, or auto-detect by API key."""
    configured = os.getenv("WEB_SEARCH_PROVIDER", "").strip().lower()
    if configured:
        if configured not in _WEB_SEARCH_PROVIDERS:
            logger.warning(f"Unknown WEB_SEARCH_PROVIDER '{configured}', ignoring.")
            return None
        env_key, _, _ = _WEB_SEARCH_PROVIDERS[configured]
        if not os.getenv(env_key):
            logger.warning(f"WEB_SEARCH_PROVIDER is set to '{configured}', but {env_key} is not configured.")
            return None
        return configured

    return next(
        (provider for provider, (env_key, _, _) in _WEB_SEARCH_PROVIDERS.items() if os.getenv(env_key)),
        None,
    )


def _register_web_search_tool() -> None:
    """Register the web search tool selected via WEB_SEARCH_PROVIDER (or auto-detection)."""
    provider = _resolve_web_search_provider()
    if provider is None:
        return

    _, create_tool, display_name = _WEB_SEARCH_PROVIDERS[provider]
    _extra_registry["web_search"] = ToolExtraMetadata(category="buildin", tags=["搜索"], display_name=display_name)
    _all_tool_instances.append(create_tool())


# 模块加载时注册网络搜索工具
try:
    _register_web_search_tool()
except Exception as e:
    logger.warning(f"Failed to register web search tool: {e}")


class PresentArtifactsInput(BaseModel):
    """Expose artifact files to the frontend after the agent finishes."""

    filepaths: list[str] = Field(description="需要展示给用户的文件绝对路径列表；建议把交付物放在 Project outputs/ 下")


def _normalize_presented_artifact_path(filepath: str, runtime: ToolRuntime) -> str:
    from pisuan.agents.backends.sandbox.backend import ProvisionerSandboxBackend

    runtime_context = runtime.context
    runtime_scope_id, uid, workdir_relative_path = _resolve_runtime_sandbox_scope(runtime)

    normalized_input = str(filepath or "").strip()
    if not normalized_input:
        raise ValueError("文件路径不能为空")

    normalized_path = str(
        PurePosixPath(normalized_input if normalized_input.startswith("/") else f"/{normalized_input}")
    )
    workdir_path = str(getattr(runtime_context, "workdir_path", "") or "").rstrip("/")
    allowed = normalized_path.startswith(f"{workdir_path}/") or normalized_path.startswith(
        f"{VIRTUAL_PATH_PREFIX.rstrip('/')}/"
    )
    allowed = allowed or normalized_path.startswith(f"{VIRTUAL_SKILLS_PATH}/")
    if not workdir_path or not allowed:
        raise ValueError(f"文件不在当前用户可见范围内: {normalized_input}")
    backend = ProvisionerSandboxBackend(
        thread_id=runtime_scope_id,
        uid=str(uid),
        workdir_path=workdir_relative_path,
        create_if_missing=True,
    )
    if not backend.regular_file_exists(normalized_path):
        raise ValueError(f"文件不存在或不是普通文件: {normalized_input}")
    return normalized_path


PRESENT_ARTIFACTS_DESCRIPTION = """
将已经生成好的结果文件展示给用户。

使用场景：
1. 你已经写好了最终结果文件；建议放在当前 Project Workdir 的 `outputs/` 下
2. 你希望前端在对话结束后显示这些结果文件卡片
3. 这些文件需要支持下载或预览

注意事项：
1. 可以传入当前 Project Workdir、User Data 或已授权 Skills 中的普通文件
2. 不要传入中间过程文件，只有真正需要给用户看的结果文件才调用
3. 可以一次传多个文件
"""


@tool(
    category="buildin",
    tags=["文件", "交付物"],
    display_name="展示交付物",
    description=PRESENT_ARTIFACTS_DESCRIPTION,
    args_schema=PresentArtifactsInput,
)
def present_artifacts(
    filepaths: list[str],
    runtime: ToolRuntime,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """登记当前用户可见的普通文件，使前端展示给用户。"""
    try:
        normalized_paths = [_normalize_presented_artifact_path(filepath, runtime) for filepath in filepaths]
    except ValueError as exc:
        return Command(update={"messages": [ToolMessage(content=f"Error: {exc}", tool_call_id=tool_call_id)]})

    return Command(
        update={
            "artifacts": normalized_paths,
            "messages": [ToolMessage(content="已将交付物展示给用户", tool_call_id=tool_call_id)],
        }
    )


class OcrParseFileInput(BaseModel):
    """Parse a sandbox file with OCR and save the Markdown result."""

    file_path: str = Field(description="需要 OCR 解析的 Project、User Data 或已授权 Skill 文件绝对路径")
    ocr_engine: str | None = Field(default=None, description="可选 OCR 引擎；省略时使用系统默认 OCR 引擎")


OCR_PARSE_FILE_DESCRIPTION = """
将沙盒中的 PDF、Office 文档或图片文件解析为 Markdown 文本，并把结果保存为文件。

使用场景：
1. 用户上传了 PDF、Office 文档或图片附件，需要提取其中的文字内容
2. Project Workdir、User Data 或 Skills 下已有文件，需要转成可读取的 Markdown
3. 解析结果较长，后续应使用 read_file 读取保存后的 Markdown 文件

注意事项：
1. file_path 必须位于当前用户可见范围
2. 解析结果会写入当前 Project Workdir 的 outputs/ocr/ 下
4. 工具只返回结果文件路径和短预览，不直接返回完整 OCR 文本
5. 如需在前端展示结果文件，请再调用 present_artifacts
"""


@tool(
    category="buildin",
    tags=["文件", "OCR"],
    display_name="OCR 解析文件",
    description=OCR_PARSE_FILE_DESCRIPTION,
    args_schema=OcrParseFileInput,
)
async def ocr_parse_file(file_path: str, runtime: ToolRuntime, ocr_engine: str | None = None) -> dict:
    """Parse a sandbox file with OCR, persist Markdown output, and return only a short result summary."""
    from pisuan.services.ocr_service import parse_document

    runtime_scope_id, uid, workdir_relative_path = _resolve_runtime_sandbox_scope(runtime)
    source_virtual_path = _resolve_ocr_source_path(file_path, runtime)
    backend = ProvisionerSandboxBackend(
        thread_id=runtime_scope_id,
        uid=uid,
        workdir_path=workdir_relative_path,
        create_if_missing=True,
    )
    from pisuan.services.ocr_service import resolve_ocr_engine_id

    engine = resolve_ocr_engine_id(ocr_engine, (await system_options.get())["default_ocr_engine"])
    source_temp = ""
    output_temp = ""
    try:
        suffix = PurePosixPath(source_virtual_path).suffix
        with tempfile.NamedTemporaryFile(prefix="pisuan-ocr-source-", suffix=suffix, delete=False) as temp_file:
            source_temp = temp_file.name
        try:
            await asyncio.to_thread(
                backend.download_authorized_file_to_path,
                source_virtual_path,
                source_temp,
                100 * 1024 * 1024,
            )
        except ValueError as exc:
            raise ValueError(f"文件不存在或不是普通文件: {source_virtual_path}") from exc
        markdown = await parse_document(source_temp, params={"ocr_engine": engine})
        workdir_path = str(_runtime_scope_value(runtime, "workdir_path") or "").rstrip("/")
        parsed_path = _next_ocr_output_path(backend, workdir_path, PurePosixPath(source_virtual_path))
        with tempfile.NamedTemporaryFile(prefix="pisuan-ocr-output-", delete=False) as temp_file:
            output_temp = temp_file.name
            temp_file.write(markdown.encode("utf-8"))
        await asyncio.to_thread(backend.upload_authorized_file_from_path, parsed_path, output_temp)
    finally:
        for temp_path in (source_temp, output_temp):
            if temp_path:
                with suppress(FileNotFoundError):
                    await asyncio.to_thread(os.unlink, temp_path)
    preview, truncated = _ocr_preview(markdown)

    return {
        "source_path": source_virtual_path,
        "parsed_path": parsed_path,
        "ocr_engine": engine,
        "char_count": len(markdown),
        "preview": preview,
        "truncated": truncated,
    }


def _resolve_ocr_source_path(file_path: str, runtime: ToolRuntime) -> str:
    """校验 OCR 输入位于当前用户可见文件范围。"""
    _resolve_runtime_sandbox_scope(runtime)

    normalized_input = str(file_path or "").strip()
    if not normalized_input:
        raise ValueError("文件路径不能为空")
    if ".." in PurePosixPath(normalized_input).parts:
        raise ValueError("只允许解析当前用户可见范围内的文件")

    clean_virtual_path = "/" + normalized_input.lstrip("/")
    workdir_path = str(_runtime_scope_value(runtime, "workdir_path") or "").rstrip("/")
    allowed = clean_virtual_path.startswith(f"{workdir_path}/") or clean_virtual_path.startswith(
        f"{VIRTUAL_PATH_PREFIX.rstrip('/')}/"
    )
    allowed = allowed or clean_virtual_path.startswith(f"{VIRTUAL_SKILLS_PATH}/")
    if not workdir_path or not allowed:
        raise ValueError("只允许解析当前用户可见范围内的文件")

    return clean_virtual_path


def _resolve_runtime_sandbox_scope(runtime: ToolRuntime) -> tuple[str, str, str]:
    """读取 execution runtime、用户与 Workdir 路径。"""
    runtime_thread_id = _runtime_scope_value(runtime, "runtime_scope_id") or _runtime_scope_value(runtime, "thread_id")
    uid = _runtime_scope_value(runtime, "uid")
    workdir_path = _runtime_scope_value(runtime, "workdir_relative_path")
    if not runtime_thread_id:
        raise ValueError("当前运行时缺少 thread_id")
    if not uid:
        raise ValueError("当前运行时缺少 uid")
    if not workdir_path:
        raise ValueError("当前运行时缺少 workdir_relative_path")
    return runtime_thread_id, uid, workdir_path


def _runtime_scope_value(runtime: ToolRuntime, key: str) -> str | None:
    """Look up a runtime scope value from LangGraph config, context, or state."""
    config = getattr(runtime, "config", None)
    configurable = config.get("configurable", {}) if isinstance(config, dict) else {}
    sources = (
        configurable if isinstance(configurable, dict) else {},
        getattr(runtime, "context", None),
        getattr(runtime, "state", None) if isinstance(getattr(runtime, "state", None), dict) else {},
    )
    for source in sources:
        value = source.get(key) if isinstance(source, dict) else getattr(source, key, None)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _workdir_outputs_paths(runtime: ToolRuntime) -> tuple[Path, str]:
    """解析当前 Workdir 的宿主 outputs 目录与对应的 runtime 虚拟路径前缀。"""
    from pisuan.workspace.paths import user_workdir_host_dir

    _scope_id, uid, workdir_relative = _resolve_runtime_sandbox_scope(runtime)
    out_dir = user_workdir_host_dir(uid, workdir_relative) / "outputs"
    virtual_base = f"{VIRTUAL_PATH_PREFIX.rstrip('/')}/{workdir_relative.strip('/')}/outputs"
    return out_dir, virtual_base


def _next_ocr_output_path(backend, workdir_path: str, source_path: PurePosixPath) -> str:
    """在当前 Project outputs 中选择不冲突的 Markdown 路径。"""
    base_name = _safe_ocr_output_stem(source_path)
    candidate = f"{workdir_path}/outputs/{_OCR_OUTPUT_DIR_NAME}/{base_name}.md"
    index = 1
    while backend.regular_file_exists(candidate):
        candidate = f"{workdir_path}/outputs/{_OCR_OUTPUT_DIR_NAME}/{base_name}-{index}.md"
        index += 1
    return candidate


def _safe_ocr_output_stem(source_path: Path) -> str:
    """Build a filesystem-friendly output filename stem from the source file name."""
    stem = source_path.stem.strip() or "ocr_result"
    safe_stem = _SAFE_OUTPUT_STEM_RE.sub("_", stem).strip("._-")
    return safe_stem or "ocr_result"


def _ocr_preview(markdown: str) -> tuple[str, bool]:
    """Return the short preview included in the tool result and whether it was truncated."""
    if len(markdown) <= _OCR_PREVIEW_LIMIT:
        return markdown, False
    return markdown[:_OCR_PREVIEW_LIMIT].rstrip(), True


ASK_USER_QUESTION_DESCRIPTION = """
在执行过程中，当你需要用户做决定或补充需求时，使用这个工具向用户提问。

适用场景：
1. 收集用户偏好或需求（例如风格、范围、优先级）
2. 澄清模糊指令（存在多种合理解释时）
3. 在实现过程中让用户选择方案方向
4. 在有明显权衡时让用户做取舍

使用规范：
1. questions 提供 1-5 个问题，每项包含 question，并可包含 options、multi_select、allow_other；
   多个问题会作为一张单页表单同时展示并一次提交，适合收集同一组字段
2. 纯问答不提供 options（或传空列表），用户将直接填写文本
3. 选择题的 options 提供 2-5 个有区分度的选项，每项包含 label 和 value，可包含 description
   （前端渲染为选项标题下方的说明行；支持换行，默认折叠为 3 行并可展开。普通选择题前 3 行
   放摘要，空行后放详情；标题本身保持简短）。value 为 `TPL_PARA_*` 的模板选择项不使用摘要格式：
   第 1 行直接给出该模板的 text_pattern 原文，逐字保留模板自带的真实字段占位（如
   `{{发文日期}}`），不要写 `{{插槽}}`/`{{待填}}`/`{{字段}}`/`{{占位}}` 以及 `{{填写内容}}`/`{{填入}}`/
   `{{补充内容}}`/`{{待补充}}` 等明确元占位；
   首行一般 80–120 字，若首个占位更靠后则保留到该占位，截断不得切掉首个占位；第 2 行列插槽
   清单，无文本占位但有槽的模板写 `插槽：N 项`，无插槽写 `插槽：0 项`，第 3 行列来源；
   禁只写结构摘要、插槽数量或模板类型
4. 若有推荐选项：把推荐项放在第一位，并在 label 末尾加推荐标记——中文界面用「（推荐）」，也可用
   "(Recommended)"；前端识别这些标记对推荐项做高亮渲染
5. 若需要多选：将该问题的 multi_select 设为 true
6. allow_other 只用于选择题，通常保持 true，让用户可自行填写答案
7. 填写类数据项（单位名/文号/数值/日期等）禁做成选择题——每项单独一条自由文本问题；
   options 只放真实可选的枚举值，禁示例占位文本（如「如：XX公司」），示例应写在 question 文本里
8. 模板插槽补全使用 slot 表单：每个待填或已预填插槽一项，question 只写字段中文名，kind 设为 "slot"，
   用 unit/example/help/required/wide 描述填写要求；已自动填充的项带 value、origin
   （template/kb/conversation）和 confidence（高/中/低）。同时用 form 传入 title、kicker、
   section、breadcrumb、template（name/stages/slot_count）、note、submit_label、cancel_label。
   slot 项禁带 options，禁与普通问题混用；form 只能与全 slot 问题一起使用

注意事项：
1. 不要用这个工具询问“是否继续执行”“计划是否准备好”这类流程控制问题
2. 不要在信息已充分、无需用户决策时滥用该工具
3. 先基于现有上下文自行决策，只有关键不确定性时才提问

返回结果：
answer 为 object，格式为 {question_id: answer}。
跳过的问题不会出现在 answer 中。answer 的值可能是 string（纯问答或单选）、list（多选）
或 object（选择题的自行填写文本）。
"""


_FILLIN_SLOT_RE = re.compile(r"^\s*\d+\s*[、.．)）]")
_PLACEHOLDER_OPTION_RE = re.compile(r"(?:^|[｜|])\s*(?:如|例|例如|示例)\s*[：:]")
_TEMPLATE_OPTION_PREFIX = "TPL_PARA_"
_TEMPLATE_PLACEHOLDER_RE = re.compile(r"\{\{[^{}]+\}\}")
_TEMPLATE_META_PLACEHOLDER_RE = re.compile(
    r"^\{\{\s*(?:插槽[^{}]*|待填\s*(?:内容|值)?|字段\s*(?:值|名)?|占位\s*(?:符)?|"
    r"填写\s*内容|填入\s*(?:内容|值)?|补充\s*(?:内容)?|待补充\s*(?:内容|值)?)\s*\}\}$"
)
_TEMPLATE_SUMMARY_RE = re.compile(
    r"^(?:原\s*\d+\s*(?:个)?插槽|结构\s*[：:]|模板类型|插槽\s*[：:]|本模板无插槽)"
    r"|共\s*\d+\s*个插槽"
)
_TEMPLATE_SLOT_COUNT_RE = re.compile(r"^插槽\s*[：:]\s*\d+\s*项$")
_SLOT_FORM_TEXT_LIMIT = 500
_SLOT_FORM_LABEL_LIMIT = 40
_SLOT_FORM_LIST_LIMIT = 12
_SLOT_FORM_ITEM_LIMIT = 120


def _normalize_slot_form(raw_form: dict) -> dict:
    """规范化 slot 表单的章节、模板与提交文案。"""
    form: dict = {}
    for key in ("title", "kicker", "section", "note", "submit_label", "cancel_label"):
        value = raw_form.get(key)
        if isinstance(value, str) and value.strip():
            limit = _SLOT_FORM_LABEL_LIMIT if key.endswith("_label") else _SLOT_FORM_TEXT_LIMIT
            form[key] = value.strip()[:limit]

    breadcrumb = raw_form.get("breadcrumb")
    if isinstance(breadcrumb, list):
        items = [
            item.strip()[:_SLOT_FORM_ITEM_LIMIT]
            for item in breadcrumb
            if isinstance(item, str) and item.strip()
        ]
        if items:
            form["breadcrumb"] = items[:_SLOT_FORM_LIST_LIMIT]

    template = raw_form.get("template")
    if isinstance(template, dict):
        normalized_template: dict = {}
        name = template.get("name")
        if isinstance(name, str) and name.strip():
            normalized_template["name"] = name.strip()[:_SLOT_FORM_TEXT_LIMIT]
        stages = template.get("stages")
        if isinstance(stages, list):
            stage_items = [
                item.strip()[:_SLOT_FORM_ITEM_LIMIT]
                for item in stages
                if isinstance(item, str) and item.strip()
            ]
            if stage_items:
                normalized_template["stages"] = stage_items[:_SLOT_FORM_LIST_LIMIT]
        slot_count = template.get("slot_count")
        if isinstance(slot_count, int) and not isinstance(slot_count, bool) and slot_count >= 0:
            normalized_template["slot_count"] = slot_count
        if normalized_template:
            form["template"] = normalized_template

    return form


def _validate_question_cards(normalized_questions: list[dict], form: dict) -> None:
    """拒绝填写项做成选择题、slot 与非 slot 混用等反模式卡片（bug-4011 页面实测）。

    填写类数据项必须逐项自由文本提问；选择题的 options 只允许真实枚举值。
    """

    def _template_text_ok(description: str) -> bool:
        """首个非空行是模板原文；无文本占位时第二行须给插槽数。"""
        non_empty_lines = [line.strip() for line in description.splitlines() if line.strip()]
        first_line = non_empty_lines[0] if non_empty_lines else ""
        if not first_line.startswith(("模板原文：", "原文：")):
            return False
        text = first_line.split("：", 1)[1].strip()
        if not text or _TEMPLATE_SUMMARY_RE.search(text):
            return False
        placeholders = _TEMPLATE_PLACEHOLDER_RE.findall(first_line)
        if any(_TEMPLATE_META_PLACEHOLDER_RE.match(placeholder) for placeholder in placeholders):
            return False
        visible_text = _TEMPLATE_PLACEHOLDER_RE.sub("", text)
        if not any(
            not char.isspace() and unicodedata.category(char)[0] not in {"P", "S", "Z", "C", "M"}
            for char in visible_text
        ):
            return False
        if placeholders:
            return True
        slot_line = non_empty_lines[1] if len(non_empty_lines) > 1 else ""
        return bool(_TEMPLATE_SLOT_COUNT_RE.match(slot_line))

    slot_count = sum(1 for q in normalized_questions if q.get("kind") == "slot")
    if slot_count and slot_count != len(normalized_questions):
        raise ValueError('slot 项不能与普通问题混用；请把整张卡都改为 kind="slot" 后重新调用')
    if form and not slot_count:
        raise ValueError("form 只能与全 slot 问题一起使用；普通问答请不要传 form")

    for q in normalized_questions:
        options = q.get("options") or []
        if q.get("kind") == "slot" and options:
            raise ValueError(
                f"插槽「{q['question']}」带有 options；插槽是填写项，不能提供选项。请删除 options 并重新调用。"
            )
        if not options:
            continue
        slot_lines = [
            line
            for line in str(q.get("question", "")).splitlines()
            if _FILLIN_SLOT_RE.match(line) and line.rstrip().endswith(("：", ":"))
        ]
        if len(slot_lines) >= 2:
            raise ValueError(
                f"问题「{q['question'][:30]}」是逐项填写说明，却附带 options 选择项；"
                "填写类数据项禁做成选择题（用户只能选不能填）。"
                "请改写：每个数据项单独一条自由文本问题（不提供 options）后重新调用。"
            )
        for opt in options:
            label = str(opt.get("label", ""))
            value = str(opt.get("value", ""))
            description = str(opt.get("description", ""))
            if _PLACEHOLDER_OPTION_RE.search(label) or _PLACEHOLDER_OPTION_RE.search(value):
                raise ValueError(
                    f"options 含示例占位文本（label=「{label}」value=「{value}」）；"
                    "选项必须是真实可选的枚举值，示例/格式说明请写在 question 文本中。请改写后重新调用。"
                )
            if value.startswith(_TEMPLATE_OPTION_PREFIX):
                if not _template_text_ok(description):
                    raise ValueError(
                        f"模板选项「{label}」的 description 首个非空行不是模板原文；"
                        "用户看不到模板正文无法比较。请从 get_templates 结果复制该模板的 text_pattern 到 "
                        "description 第 1 行，以「模板原文：」或「原文：」开头并逐字保留模板自带的真实字段占位"
                        "（如 {{发文日期}}）；{{插槽}}/{{待填}}/{{字段}}/{{占位}} 以及 {{填写内容}}/{{填入}}/"
                        "{{补充内容}}/{{待补充}} 等明确元占位不要写进正文。"
                        "无文本占位但有槽的模板，第 2 行写「插槽：N 项」；无插槽写「插槽：0 项」。"
                        "禁只写结构摘要、插槽数量或模板类型，也禁把原文只放到详情里。请改写后重新调用。"
                    )
                continue
            if "XX" in label + value:
                raise ValueError(
                    f"options 含示例占位文本（label=「{label}」value=「{value}」）；"
                    "选项必须是真实可选的枚举值，示例/格式说明请写在 question 文本中。请改写后重新调用。"
                )


@tool(
    category="buildin",
    tags=["交互"],
    display_name="向用户提问",
    description=ASK_USER_QUESTION_DESCRIPTION,
)
def ask_user_question(
    questions: Annotated[
        list[dict] | str | None,
        "问题列表；纯问答格式 {question}，选择题格式 "
        "{question, options, multi_select, allow_other, question_id(optional)}，"
        "插槽格式 {question, kind='slot', unit, example, help, required, wide, "
        "value, origin, confidence, question_id}",
    ] = None,
    form: Annotated[
        dict | None,
        "slot 表单上下文：{title, kicker, section, breadcrumb, template, note, "
        "submit_label, cancel_label}；仅与全 slot 问题一起使用",
    ] = None,
) -> dict:
    """向用户发起问题并等待回答。"""
    # 解析 questions 参数：如果是字符串，尝试解析为 JSON
    if isinstance(questions, str):
        try:
            import json

            questions = json.loads(questions)
            logger.debug(f"Parsed string questions to list: {questions}")
        except Exception as e:
            logger.error(f"Failed to parse questions string: {e}, using None")
            questions = None

    normalized_questions = normalize_questions(questions or [])

    if not normalized_questions:
        raise ValueError("questions 至少需要包含一个有效问题")

    if form is not None and not isinstance(form, dict):
        raise ValueError("form 必须是对象")
    normalized_form = _normalize_slot_form(form or {})
    if form and not normalized_form:
        raise ValueError("form 未包含可识别字段；请按 title/section/template 等格式重新传入")
    _validate_question_cards(normalized_questions, normalized_form)

    interrupt_payload = {
        "questions": normalized_questions,
        "source": "ask_user_question",
    }
    if normalized_form:
        interrupt_payload["form"] = normalized_form
    answer = interrupt(interrupt_payload)

    return {
        "questions": normalized_questions,
        "answer": answer,
    }


GET_CHAPTER_OUTLINE_DESCRIPTION = """
取某章节的结构化大纲（入库→写作的桥产出）。
返回 purpose/overview/key_points/content_requirements/regulations/entity_bindings/
expected_tables/expected_charts/expected_formulas/expected_figures/writing_example/writing_hints。
writer 写每章前调用此工具获取本章编写蓝图；compliance-checker 用它取 regulations。
canonical_chapter_key 是归一化章节名（如"地下水环境影响预测"），不是原始章节号。
domain/report_type 必须使用数据字典中的 code（用 list_report_types 查询合法值）。
"""


@tool(
    category="buildin",
    tags=["知识工厂", "大纲"],
    display_name="取章节大纲",
    description=GET_CHAPTER_OUTLINE_DESCRIPTION,
    args_schema=ChapterOutlineInput,
)
async def get_chapter_outline(
    domain: str,
    report_type: str,
    canonical_chapter_key: str,
    kb_id: str | None = None,
    runtime: Annotated[ToolRuntime, InjectedToolArg] = None,
) -> dict:
    """获取指定章节的结构化大纲。优先查图谱,回退 DB。

    回退时在返回里标注 _source=db_fallback + _degraded_note，让调用方（agent）感知
    并可转告用户"当前图谱不可用，使用数据库回退数据"，避免静默降级。
    """
    from pisuan.services.graph_query_service import GraphQueryService

    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    report_type = _normalize_report_type(report_type)
    resolved_kb, attribution = await _resolve_graph_scope(kb_id, runtime)
    graph_errored = False
    try:
        graph_svc = GraphQueryService()
        try:
            outline = await graph_svc.get_chapter_outline(
                domain,
                report_type,
                canonical_chapter_key,
                attribution=attribution,
                kb_id=resolved_kb,
            )
            if outline:
                outline.setdefault("_source", "graph")
                # [pisuan-custom] W0 埋点
                _track_usage(
                    "get_chapter_outline",
                    domain=domain,
                    report_type=report_type,
                    args_summary={"canonical_chapter_key": canonical_chapter_key},
                    result_count=1,
                    source="graph",
                )
                return outline
        finally:
            graph_svc.close()
    except Exception as e:
        logger.warning(
            f"[graph-degraded] get_chapter_outline 图谱查询失败,回退 DB: {domain}/{report_type}/{canonical_chapter_key} - {e}"
        )
        graph_errored = True
    repo = DomainFactoryRepository()
    out = await repo.get_outline(
        domain,
        report_type,
        canonical_chapter_key,
        attribution=attribution if resolved_kb else None,
    )
    if out:
        out["_source"] = "db_fallback" if graph_errored else "db"
        if graph_errored:
            out["_degraded_note"] = (
                "图谱查询失败，此为数据库回退数据（可能与图谱不完全一致），请在回复中告知用户当前图谱不可用"
            )
        # [pisuan-custom] W0 埋点
        _track_usage(
            "get_chapter_outline",
            domain=domain,
            report_type=report_type,
            args_summary={"canonical_chapter_key": canonical_chapter_key},
            result_count=1,
            source=out["_source"],
        )
        return out
    types = await repo.list_report_types()
    valid_codes = [t["code"] for t in types]
    # [pisuan-custom] W0 埋点（未命中也记，0 结果是查询质量信号）
    _track_usage(
        "get_chapter_outline",
        domain=domain,
        report_type=report_type,
        args_summary={"canonical_chapter_key": canonical_chapter_key},
        result_count=0,
        source="miss",
    )
    return {
        "error": f"未找到章节大纲: {domain}/{report_type}/{canonical_chapter_key}",
        "hint": f"该 domain 合法 report_type: {valid_codes}（请用 list_report_types 确认数据字典 code）",
    }


LIST_REPORT_TYPES_DESCRIPTION = """
查询数据字典 report_types，返回指定领域可用的报告类型 code 列表。
domain/report_type code 是数据库精确匹配字段，get_chapter_outline / get_templates / create_report 等工具都依赖正确的 code。
"""


@tool(
    category="buildin",
    tags=["知识工厂", "数据字典"],
    display_name="查报告类型",
    description=LIST_REPORT_TYPES_DESCRIPTION,
)
async def list_report_types(domain: str) -> list[dict]:
    """查询数据字典中指定领域的报告类型 code。"""
    from pisuan.repositories.domain_entity_repository import DomainEntityRepository

    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    repo = DomainEntityRepository()
    # [pisuan-custom] W0 埋点
    out = await repo.list_report_types(domain)
    _track_usage("list_report_types", domain=domain, result_count=len(out))
    return out


LIST_CHAPTER_KEYS_DESCRIPTION = """
列出某领域+报告类型下所有已入库的章节归一化名（canonical_chapter_key）。
调用 get_chapter_outline / get_templates 前先用此工具获取合法的 canonical_chapter_key 列表，避免猜测导致空查询。
"""


@tool(
    category="buildin",
    tags=["知识工厂", "大纲"],
    display_name="列出章节",
    description=LIST_CHAPTER_KEYS_DESCRIPTION,
    args_schema=ChapterKeysInput,
)
async def list_chapter_keys(
    domain: str,
    report_type: str,
    kb_id: str | None = None,
    runtime: Annotated[ToolRuntime, InjectedToolArg] = None,
) -> list[str]:
    """列出指定领域+报告类型下所有已入库的 canonical_chapter_key。优先查图谱,回退 DB。"""
    from pisuan.services.graph_query_service import GraphQueryService

    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    report_type = _normalize_report_type(report_type)
    resolved_kb, attribution = await _resolve_graph_scope(kb_id, runtime)
    try:
        graph_svc = GraphQueryService()
        try:
            keys = await graph_svc.list_chapter_keys(
                domain, report_type, attribution=attribution, kb_id=resolved_kb
            )
            if keys:
                # [pisuan-custom] W0 埋点
                _track_usage(
                    "list_chapter_keys", domain=domain, report_type=report_type, result_count=len(keys), source="graph"
                )
                return keys
        finally:
            graph_svc.close()
    except Exception as e:
        logger.warning(f"[graph-degraded] list_chapter_keys 图谱查询失败,回退 DB: {domain}/{report_type} - {e}")
    repo = DomainFactoryRepository()
    # [pisuan-custom] W0 埋点
    out = await repo.list_chapter_keys(
        domain, report_type, attribution=attribution if resolved_kb else None
    )
    _track_usage(
        "list_chapter_keys",
        domain=domain,
        report_type=report_type,
        result_count=len(out),
        source="db" if out else "miss",
    )
    return out


LIST_LEAF_SECTIONS_DESCRIPTION = """
列出某领域+报告类型下所有叶子章节，供逐节写作精确定位。
返回 [{section_key, canonical_chapter_key, title, chapter_no, level, order, path, parent_section_key}]。
section_key 是章节节点的稳定身份；同名章节可能位于不同父路径，必须用 section_key 区分，禁按标题或一级章名合并。
叶子节按章节树顺序返回。调用 get_templates 时把叶子节 section_key 原样传入 section_key 参数；
用户点名父节（如 3.1）时改用 get_templates 的 chapter_no + include_descendants 聚合，不把父节当叶子节。
"""


@tool(
    category="buildin",
    tags=["知识工厂", "大纲"],
    display_name="列出叶子节",
    description=LIST_LEAF_SECTIONS_DESCRIPTION,
    args_schema=LeafSectionsInput,
)
async def list_leaf_sections(
    domain: str,
    report_type: str,
    kb_id: str | None = None,
    runtime: Annotated[ToolRuntime, InjectedToolArg] = None,
) -> list[dict]:
    """列出叶子章节及其稳定身份，供逐节模板查询精确定位。"""
    from pisuan.services.graph_query_service import GraphQueryService

    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    report_type = _normalize_report_type(report_type)
    resolved_kb, attribution = await _resolve_graph_scope(kb_id, runtime)
    graph_svc = GraphQueryService()
    try:
        sections = await graph_svc.list_leaf_sections(
            domain, report_type, attribution=attribution, kb_id=resolved_kb
        )
    finally:
        graph_svc.close()
    _track_usage(
        "list_leaf_sections",
        domain=domain,
        report_type=report_type,
        result_count=len(sections),
        source="graph",
    )
    return sections


GET_TEMPLATES_DESCRIPTION = """
取章节段落模板，支持三种互斥范围：
1. section_key：精确查一个章节节点（用户已选定模板或已定位到叶子节时用）；不可传 include_descendants。
2. chapter_no + include_descendants=true：按章号聚合该章号下所有样例章节节点并覆盖整棵子树，
   只返回叶子章节的模板，父节直属模板不进入候选。例如把父节号 3.1 传入会返回其 3.1.1～3.1.6 子节
   下来自多份样例的模板；每条记录保留实际 section_key/chapter_no/chapter_title，调用方按子节分组展示，
   不能把不同 section_key 合并成同一个节。中间章节的直属模板不进入候选；存在这类模板时，
   列表末尾会多一条 _source=aggregation_scope 的计数记录，不是模板候选，必须用于如实告知用户；没有该记录时不得提及。
3. canonical_chapter_key：旧版按章节名递归查询，同名跨父路径时不唯一；逐节引导流禁用。
只传 chapter_no（不带 include_descendants）时只查该章号节点自身的直属模板，不递归；
父节聚合必须带 include_descendants=true。
不传任何范围时返回全部学习模板，只供检索排查；逐节引导流禁用这种全量查询。
chapter_no 请传字符串（如 "3.1"），避免 3.10 被数值解析成 3.1；传整数会转成字符串，非整数数字直接拒绝。
section_key/chapter_no 图谱查询返回 [{template_id, text_pattern, slots, legal_references, section_key,
canonical_chapter_key, chapter_title, chapter_no, section_level, section_order}]；
旧 canonical 查询只保证 text_pattern/slots/legal_references。
section_key/chapter_no 查无模板时返回空列表，不得改用同名 canonical_chapter_key 查询，避免串入其他节模板；
图谱不可用时返回 _source=graph_error，不是模板候选。
domain/report_type 必须使用数据字典中的 code（用 list_report_types 查询合法值）。
空字符串或纯空白的 section_key/chapter_no/canonical_chapter_key 视为无效参数，返回 _source=invalid_args。
传 attribution 时按归属过滤，kb_id 只在未绑定归属时生效。
"""


def _invalid_templates_args(message: str) -> list[dict]:
    """把模板查询参数错误转成模型可读的结构化结果。"""
    return [
        {
            "_source": "invalid_args",
            "error": message,
            "hint": "参数范围互斥：section_key、chapter_no、canonical_chapter_key 只能传一个；"
            "include_descendants 只能与 chapter_no 同用；空字符串无效。",
        }
    ]


@tool(
    category="buildin",
    tags=["知识工厂", "模板"],
    display_name="取段落模板",
    description=GET_TEMPLATES_DESCRIPTION,
    args_schema=TemplatesInput,
)
async def get_templates(
    domain: str,
    report_type: str,
    canonical_chapter_key: str | None = None,
    section_key: str | None = None,
    chapter_no: str | None = None,
    include_descendants: bool = False,
    kb_id: str | None = None,
    runtime: Annotated[ToolRuntime, InjectedToolArg] = None,
) -> list[dict]:
    """获取结构化段落模板。优先查图谱,回退 DB。回退条目带 _source 标注（对齐 get_chapter_outline）。"""
    from pisuan.services.graph_query_service import GraphQueryService

    for field, value in (
        ("section_key", section_key),
        ("chapter_no", chapter_no),
        ("canonical_chapter_key", canonical_chapter_key),
    ):
        if value is not None and not value.strip():
            return _invalid_templates_args(f"{field} 不能为空字符串或纯空白")
    section_key = section_key.strip() if section_key is not None else None
    chapter_no = chapter_no.strip() if chapter_no is not None else None
    canonical_chapter_key = canonical_chapter_key.strip() if canonical_chapter_key is not None else None
    if section_key and chapter_no:
        return _invalid_templates_args("section_key 与 chapter_no 只能传一个")
    if section_key and include_descendants:
        return _invalid_templates_args("section_key 不支持 include_descendants")
    if include_descendants and not chapter_no:
        return _invalid_templates_args("include_descendants 只能与 chapter_no 一起使用")
    if canonical_chapter_key and (section_key or chapter_no):
        return _invalid_templates_args("canonical_chapter_key 不能与 section_key/chapter_no 同时使用")

    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    report_type = _normalize_report_type(report_type)
    resolved_kb, attribution = await _resolve_graph_scope(kb_id, runtime)
    templates: list[dict] = []
    graph_errored = False
    if section_key or chapter_no:
        lookup_kwargs = {
            "attribution": attribution,
            "kb_id": resolved_kb,
        }
        if section_key:
            scope_args = {"section_key": section_key}
            lookup_kwargs["section_key"] = section_key
        else:
            scope_args = {
                "chapter_no": chapter_no,
                "include_descendants": include_descendants,
            }
            lookup_kwargs["chapter_no"] = chapter_no
            lookup_kwargs["include_descendants"] = include_descendants
        try:
            graph_svc = GraphQueryService()
            try:
                templates = await graph_svc.get_templates(
                    domain,
                    report_type,
                    **lookup_kwargs,
                )
                for item in templates:
                    if isinstance(item, dict):
                        item.setdefault("_source", "graph")
                _track_usage(
                    "get_templates",
                    domain=domain,
                    report_type=report_type,
                    args_summary=scope_args,
                    result_count=sum(
                        1 for item in templates if item.get("_source") != "aggregation_scope"
                    ),
                    source="graph",
                )
                return templates
            finally:
                graph_svc.close()
        except Exception as e:
            logger.warning(
                f"[graph-degraded] get_templates 章节模板查询失败,不回退同名 canonical: "
                f"{domain}/{report_type}/{scope_args} - {e}"
            )
            _track_usage(
                "get_templates",
                domain=domain,
                report_type=report_type,
                args_summary=scope_args,
                result_count=0,
                source="graph_error",
            )
            return [
                {
                    "_source": "graph_error",
                    "error": f"章节模板查询失败: {e}",
                    "hint": "图谱暂不可用；不要改用同名 canonical 查询，请如实告知用户并走知识库检索或常规写法",
                }
            ]
    if canonical_chapter_key:
        try:
            graph_svc = GraphQueryService()
            try:
                templates = await graph_svc.get_templates(
                    domain,
                    report_type,
                    canonical_chapter_key,
                    attribution=attribution,
                    kb_id=resolved_kb,
                )
                if templates:
                    # [pisuan-custom] D5: mark the source so callers can tell graph
                    # data from DB fallback data.
                    for item in templates:
                        if isinstance(item, dict):
                            item.setdefault("_source", "graph")
                    # [pisuan-custom] W0 埋点
                    _track_usage(
                        "get_templates",
                        domain=domain,
                        report_type=report_type,
                        args_summary={"canonical_chapter_key": canonical_chapter_key},
                        result_count=len(templates),
                        source="graph",
                    )
                    return templates
            finally:
                graph_svc.close()
        except Exception as e:
            logger.warning(
                f"[graph-degraded] get_templates 图谱查询失败,回退 DB: "
                f"{domain}/{report_type}/{canonical_chapter_key} - {e}"
            )
            graph_errored = True
    repo = DomainFactoryRepository()
    out = await repo.list_learned_templates_by_key(
        domain,
        report_type,
        canonical_chapter_key,
        attribution=attribution if resolved_kb else None,
    )
    # [pisuan-custom] D5: surface the DB fallback instead of degrading silently,
    # mirroring get_chapter_outline's _source/_degraded_note contract.
    for item in out:
        if isinstance(item, dict):
            item["_source"] = "db_fallback" if graph_errored else "db"
            if graph_errored:
                item["_degraded_note"] = (
                    "图谱查询失败，此为数据库回退数据（可能与图谱不完全一致），请在回复中告知用户当前图谱不可用"
                )
    # [pisuan-custom] W0 埋点
    _track_usage(
        "get_templates",
        domain=domain,
        report_type=report_type,
        args_summary={"canonical_chapter_key": canonical_chapter_key},
        result_count=len(out),
        source=out[0].get("_source") if out else "miss",
    )
    return out


CREATE_REPORT_DESCRIPTION = """
为一篇环评报告创建持久化报告对象。后续所有写作(章节/参数/装配)都针对 report_id 操作,
支持跨会话点状写作。一次创建,多会话复用。
domain/report_type 必须使用数据字典中的 code（用 list_report_types 查询合法值）。
"""


@tool(
    category="buildin",
    tags=["报告"],
    display_name="创建报告",
    description=CREATE_REPORT_DESCRIPTION,
)
async def create_report(thread_id: str, title: str, domain: str, report_type: str, kb_id: str) -> dict:
    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    report_type = _normalize_report_type(report_type)
    """为一篇报告创建持久化记录,返回 report_id。"""
    repo = DomainFactoryRepository()
    return await repo.create_report(
        thread_id=thread_id,
        title=title,
        domain_code=domain,
        report_type_code=report_type,
        kb_id=kb_id,
        created_by=None,
    )


GET_REPORT_DESCRIPTION = """
取报告全景快照:status + PPS 参数列表 + 章节注册表(含已完成章摘要,供交叉引用)。
每章写作前调用一次注入上下文。
"""


@tool(
    category="buildin",
    tags=["报告"],
    display_name="取报告快照",
    description=GET_REPORT_DESCRIPTION,
)
async def get_report(report_id: str) -> dict:
    """返回 report 的状态、PPS 参数与章节注册表快照。"""
    repo = DomainFactoryRepository()
    out = await repo.get_report_snapshot(report_id)
    return out or {"error": f"报告不存在: {report_id}"}


SET_PPS_PARAM_DESCRIPTION = """
设置/更新一个项目参数(PPS)。entity_key 优先用 get_chapter_outline 返回的 entity_bindings 的 key;
value_type 取 number|string|enum。设置后全报告复用。
"""


@tool(
    category="buildin",
    tags=["报告", "PPS"],
    display_name="设置项目参数",
    description=SET_PPS_PARAM_DESCRIPTION,
)
async def set_pps_param(
    report_id: str,
    entity_key: str,
    name: str,
    value: str,
    value_type: str,
    unit: str,
    source: str,
) -> dict:
    """新增或更新某报告的一条 PPS 项目参数。"""
    repo = DomainFactoryRepository()
    return await repo.upsert_pps_param(
        report_id=report_id,
        entity_key=entity_key,
        name=name,
        value=value,
        value_type=value_type,
        unit=unit,
        source=source,
    )


SAVE_CHAPTER_DESCRIPTION = """
懒建/更新一章。canonical_chapter_key 用 get_chapter_outline 的大纲章节名。
content_md 为本章 markdown 正文(含 {{REF:chXX/表X-Y}} 交叉引用占位符、{{MISSING:参数}} 数据占位符)。
status 取:
  - done: 章节正文写完(推荐默认值)——会顺带写 preview 文件并返回 preview_path
  - review: 写完等人审阅——同样写 preview，也会被 assemble_report 装配
  - writing: 起草中(进行中，不会被装配)
  - skipped: 用户明确跳过
  - pending_data: 等待用户补充数据后再继续
done/review 时 content_md 不能为空。
重要:save_chapter 是你持久化章节的唯一途径。全部章节 done 后由编排者调 assemble_report 合并为成稿文件。
"""


class SaveChapterInput(BaseModel):
    """save_chapter 的 LLM 入参（runtime 由框架注入，不入 schema）。"""

    report_id: str = Field(description="报告 ID，由 create_report 返回")
    canonical_chapter_key: str = Field(description="大纲章节名，取自 get_chapter_outline")
    title: str = Field(description="章节标题")
    content_md: str = Field(description="本章 markdown 正文")
    summary: str = Field(description="本章一句话摘要")
    status: str = Field(description="writing|done|skipped|pending_data|review，写完用 done")


@tool(
    category="buildin",
    tags=["报告", "章节"],
    display_name="保存章节",
    description=SAVE_CHAPTER_DESCRIPTION,
    args_schema=SaveChapterInput,
)
async def save_chapter(
    report_id: str,
    canonical_chapter_key: str,
    title: str,
    content_md: str,
    summary: str,
    status: str,
    runtime: ToolRuntime,
) -> dict:
    """懒建或更新一章，自动从大纲推导 chapter_order，并校验。status: writing|done|skipped|pending_data|review

    C3：done/review 章节顺带写 preview 文件并返回 preview_path，把模型"产出文件"先验
    对齐到本工具（而非诱使它去找 write_file）。编排者最终用 assemble_report 合并成稿。
    """
    valid_statuses = {"writing", "done", "skipped", "pending_data", "review"}
    if status not in valid_statuses:
        return {"error": f"无效 status: {status}，合法值: {', '.join(sorted(valid_statuses))}"}
    if status == "done" and not (content_md or "").strip():
        return {"error": "status=done 时 content_md 不能为空"}
    if status == "review" and not (content_md or "").strip():
        return {"error": "status=review 时 content_md 不能为空"}
    repo = DomainFactoryRepository()
    if not await repo.report_exists(report_id):
        return {"error": f"报告 {report_id} 不存在。请先调 create_report 创建报告后再 save_chapter。"}
    order = await repo.lookup_chapter_order(report_id, canonical_chapter_key)
    result = await repo.upsert_chapter(
        report_id=report_id,
        canonical_chapter_key=canonical_chapter_key,
        chapter_order=order,
        title=title,
        content_md=content_md,
        summary=summary,
        status=status,
    )
    # C3: done/review 章节写 preview 文件，给模型"已产出文件"的反馈（非阻断）
    preview_path = _write_chapter_preview(runtime, report_id, canonical_chapter_key, content_md, status)
    if preview_path:
        result["preview_path"] = preview_path
        result["提示"] = (
            "本章节已存入数据库并生成 preview 文件；全部章节完成后，"
            "编排者调 assemble_report 合并成当前 Project Workdir outputs 下的 report_{id}.md"
        ).replace("{id}", report_id)
    return result


def _write_chapter_preview(
    runtime: ToolRuntime, report_id: str, chapter_key: str, content_md: str, status: str
) -> str | None:
    """done/review 章节写 preview 文件到沙箱 outputs，返回路径；writing/skipped/pending_data 不写。"""
    if status not in ("done", "review") or not (content_md or "").strip():
        return None
    try:
        out_dir, virtual_base = _workdir_outputs_paths(runtime)
        out_dir.mkdir(parents=True, exist_ok=True)
        safe_key = re.sub(r"[^A-Za-z0-9_-]", "_", chapter_key)[:48] or "chapter"
        preview = out_dir / f"chapter_preview_{report_id}_{safe_key}.md"
        preview.write_text(content_md, encoding="utf-8")
        return f"{virtual_base}/{preview.name}"
    except Exception as e:
        logger.warning(f"save_chapter preview 写入失败 {report_id}/{chapter_key}: {e}")
        return None


def check_content_contract(content_md: str, content_contract: dict | None) -> list[str]:
    """校验 content_md 是否覆盖 content_contract.key_elements。

    非阻塞软校验:返回缺失要素的 warning 列表(空列表表示全部覆盖)。
    content_contract 为 None 或无 key_elements 时返回空列表。
    供 compliance_check 脚本和 save_chapter 可选校验使用。
    """
    if not content_contract:
        return []
    key_elements = content_contract.get("key_elements") or []
    if not key_elements:
        return []
    missing = [e for e in key_elements if e not in content_md]
    if missing:
        return [f"未覆盖要素: {missing}"]
    return []


ASSEMBLE_REPORT_DESCRIPTION = """
按 outline 序合并所有 done/review 章节 + 解析 {{REF}} → 成稿 markdown,写入 outputs。
review(写完待审)章节也会进成稿;writing(进行中)章节被排除。未解析的 {{REF}} 保留为可见占位符并列出。
返回 {markdown, artifact_path, unresolved_refs, missing_params}。随后用 present_artifacts 展示给用户。
"""


class AssembleReportInput(BaseModel):
    """Merge reviewed chapters of a report into the final markdown artifact."""

    report_id: str = Field(description="报告 ID")


@tool(
    category="buildin",
    tags=["报告", "装配"],
    display_name="装配报告",
    description=ASSEMBLE_REPORT_DESCRIPTION,
    args_schema=AssembleReportInput,
)
async def assemble_report(report_id: str, runtime: ToolRuntime) -> dict:
    """合并 done/review 章节 + 解析 {{REF}} + 检测 {{MISSING}} + 写出 artifact,返回成稿信息。

    含 review 是语义校正：review=写完等人审阅的完稿，本就该进成稿草稿；writing=进行中才排除。
    """
    from pisuan.services.ref_resolver import _MISSING_RE, resolve_refs

    repo = DomainFactoryRepository()
    chapters = await repo.list_chapters(report_id, status_only=["done", "review"])
    markdown, unresolved = resolve_refs(chapters)

    # 检测 {{MISSING:...}} 占位符并分组
    missing_params = sorted(set(_MISSING_RE.findall(markdown)))
    missing_by_chapter = {}
    for ch in chapters:
        ch_missing = list(set(_MISSING_RE.findall(ch.get("content_md") or "")))
        if ch_missing:
            missing_by_chapter[ch.get("canonical_chapter_key", "")] = ch_missing

    # 写入当前 Workdir 的 outputs 目录，返回 runtime 虚拟路径供 present_artifacts 使用
    out_dir, virtual_base = _workdir_outputs_paths(runtime)
    out_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = out_dir / f"report_{report_id}.md"
    artifact_path.write_text(markdown, encoding="utf-8")
    await repo.mark_assembled(report_id)
    return {
        "markdown": markdown[:500] + ("..." if len(markdown) > 500 else ""),
        "artifact_path": f"{virtual_base}/{artifact_path.name}",
        "unresolved_refs": unresolved,
        "missing_params": {
            "total": len(missing_params),
            "params": missing_params,
            "by_chapter": missing_by_chapter,
        },
    }


# ========== v2 计算工具 ==========

CALCULATE_A_VALUE_DESCRIPTION = """
大气环境容量 A 值法计算。

参数:
- A: 地理区域总量控制系数 (如 3.5)
- Ci: 污染物环境质量标准 (mg/m³)
- Si: 区域面积 (km²)

返回:
- capacity: 环境容量 (10⁴ t/a)
- formula: 使用的公式
- steps: 分步计算过程
"""


@tool(
    category="buildin",
    tags=["计算工具", "大气"],
    display_name="A值法大气容量",
    description=CALCULATE_A_VALUE_DESCRIPTION,
)
async def calculate_a_value(A: float, Ci: float, Si: float) -> dict:
    """A 值法计算大气环境容量。"""
    capacity = A * Ci * Si / 10000.0
    return {
        "capacity": round(capacity, 4),
        "unit": "10⁴ t/a",
        "formula": "C = A × Ci × Si / 10000",
        "steps": [
            {"step": "代入数值", "detail": f"C = {A} × {Ci} × {Si} / 10000"},
            {"step": "计算结果", "detail": f"C = {round(capacity, 4)} (10⁴ t/a)"},
        ],
    }


CALCULATE_WATER_CAPACITY_DESCRIPTION = """
一维稳态水质模型水环境容量计算。

参数:
- C0: 初始浓度 (mg/L)
- K: 降解系数 (d⁻¹)
- x: 距离 (m)
- u: 流速 (m/s)

返回:
- Cx: 预测点浓度 (mg/L)
- formula: 使用的公式
- steps: 分步计算过程
"""


@tool(
    category="buildin",
    tags=["计算工具", "水环境"],
    display_name="一维稳态水质模型",
    description=CALCULATE_WATER_CAPACITY_DESCRIPTION,
)
async def calculate_water_capacity(C0: float, K: float, x: float, u: float) -> dict:
    """一维稳态水质模型: C(x) = C₀ exp(-Kx/u)"""
    import math

    exponent = -K * x / (u * 86400)  # u 从 m/s 转为 m/d
    Cx = C0 * math.exp(exponent)
    return {
        "Cx": round(Cx, 4),
        "unit": "mg/L",
        "formula": "C(x) = C₀ × exp(-Kx/u)",
        "steps": [
            {"step": "流速单位换算", "detail": f"u = {u} m/s = {u * 86400} m/d"},
            {"step": "计算指数", "detail": f"-Kx/u = -{K}×{x}/{u * 86400} = {exponent:.6f}"},
            {"step": "代入公式", "detail": f"C({x}) = {C0} × exp({exponent:.6f}) = {round(Cx, 4)}"},
        ],
    }


LOOKUP_SUBSIDENCE_DESCRIPTION = """
从知识库（规范库/模板库等 milvus 库）检索地表沉陷预测相关内容：规范条文限值、
同类矿区案例参数。用于数据调研章节快速取证。

参数:
- depth: 采深范围描述 (如 "300-500m")
- coal_seam: 煤层厚度描述 (如 "2-5m")
- angle: 煤层倾角描述 (如 "0-15°")

返回:
- matched: 检索命中列表 (content + source)，null 表示未命中
- hint/error: 未命中或异常时的说明
"""


@tool(
    category="buildin",
    tags=["计算工具", "沉陷"],
    display_name="沉陷参数查表",
    description=LOOKUP_SUBSIDENCE_DESCRIPTION,
)
async def lookup_subsidence_params(depth: str, coal_seam: str, angle: str) -> dict:
    """从 KB 检索地表沉陷预测相关条文与同类案例参数。"""
    try:
        from pisuan.knowledge.runtime import knowledge_base as kb_manager

        databases = await kb_manager.get_databases()
        milvus_dbs = [d for d in databases if d.kb_type == "milvus"]
        if not milvus_dbs:
            return {"matched": None, "hint": "知识库中没有可用的 milvus 知识库，建议委托专业建模"}

        query = f"地表沉陷预测 采深{depth} 煤层{coal_seam} 倾角{angle}"
        matched: list[dict] = []
        for db in milvus_dbs:
            output = await kb_manager.retrieve(kb_id=db.kb_id, query=query, limit=3)
            for r in (output or {}).get("results") or []:
                content = str(r.get("content") or "")
                if content:
                    matched.append({"content": content[:500], "source": f"{db.name}({r.get('file_id', '')})"})
        if not matched:
            return {
                "matched": None,
                "hint": f"未找到匹配的地质条件 ({depth}/{coal_seam}/{angle})，建议委托专业建模",
            }

        return {
            "matched": matched[:6],
            "note": "以上为知识库检索结果，引用时标注来源并核对适用条件",
        }
    except Exception as e:
        return {"matched": None, "error": f"KB 查询失败: {e}"}


LOOKUP_STANDARD_INDICATOR_DESCRIPTION = """
查标准规范库的限值指标（standard_indicators，由"标准规范库加工"富化产出）。
给定污染物名（如 SO2/NO2/TSP/颗粒物）+ 可选文档编号（如 GB 3095-2012），返回匹配的限值行：
[{doc_code, unit_no, pollutant, metric, limit_value, unit, condition, category, period}]。
其中 category 为适用档位（如 III类/2类区/现有企业），period 为时间周期（如 年平均/24小时/昼间），无则为空串。
写污染物浓度/排放标准相关章节时用此工具拿权威限值，不要凭记忆编造。
"""


@tool(
    category="buildin",
    tags=["知识工厂", "标准规范"],
    display_name="查标准限值",
    description=LOOKUP_STANDARD_INDICATOR_DESCRIPTION,
)
async def lookup_standard_indicator(pollutant: str, doc_code: str | None = None) -> dict:
    """§8：从标准规范库查污染物的限值指标（regulation_library 扩展）。"""
    pollutant = (pollutant or "").strip()
    if not pollutant:
        return {"error": "pollutant 必填（如 SO2/NO2/TSP）"}
    try:
        from pisuan.extensions.regulation_library.enrichment_service import query_indicators
    except ImportError:
        return {"matched": [], "hint": "标准规范库扩展未安装（regulation_library），限值数据不可用"}
    try:
        rows = await query_indicators(doc_code=doc_code or None, pollutant=pollutant)
    except Exception as e:
        logger.warning(f"[regulation] lookup_standard_indicator 查询失败 {pollutant}/{doc_code}: {e}")
        return {"matched": [], "error": f"查询失败: {e}"}
    if not rows:
        return {
            "matched": [],
            "hint": f"未找到 {pollutant} 的限值记录（doc_code={doc_code or '全部'}），可能该规范未加工入库；可用 query_kb 检索原文",
        }
    return {
        "matched": rows[:20],
        "count": len(rows),
        "note": "限值来自标准规范库富化结果，引用时标注 doc_code + unit_no",
    }


LOOKUP_REGIONAL_FACT_DESCRIPTION = """
查归属管理已核实（confirmed）的区域事实仓库（domain_factory_regional_facts）。
fact_type 四类：monitoring（监测）/ sensitive_target（敏感目标）/ measure（措施）/ constraint（约束）。
region_key 必填；kb_id 省略时取会话唯一启用库，多库/零库必须显式指定。事实按知识库归属隔离，不跨库混供。
写监测布点、敏感目标、环保措施、区域约束相关章节时用此工具取已核实事实，不要凭记忆编造；
无匹配时按 hint 走类比矿或向业主索取数据，不得虚构区域实况。
"""


@tool(
    category="buildin",
    tags=["知识工厂", "区域事实"],
    display_name="查区域事实",
    description=LOOKUP_REGIONAL_FACT_DESCRIPTION,
    args_schema=RegionalFactInput,
)
async def lookup_regional_fact(
    fact_type: str,
    region_key: str | None = None,
    q: str | None = None,
    kb_id: str | None = None,
    runtime: Annotated[ToolRuntime, InjectedToolArg] = None,
) -> dict:
    """从区域事实仓库查已核实（confirmed）事实（P1-2：工厂有产物、写手可消费）。"""
    fact_type = (fact_type or "").strip()
    valid_types = ("monitoring", "sensitive_target", "measure", "constraint")
    if fact_type not in valid_types:
        return {"error": f"fact_type 非法: {fact_type or '空'}（允许 {'/'.join(valid_types)}）"}
    region_key = (region_key or "").strip()
    if not region_key:
        return {"error": "region_key 必填：区域事实按矿区隔离，不跨区混供；请先向用户确认所属矿区/地区"}
    resolved_kb, attribution = await _resolve_graph_scope(kb_id, runtime)
    q = (q or "").strip()
    repo = DomainFactoryRepository()
    items, _total = await repo.list_regional_facts(
        region_key=region_key,
        fact_type=fact_type,
        status="confirmed",
        kb_id=resolved_kb,
        attribution=attribution,
        page=1,
        page_size=100,
    )
    if q:
        items = [it for it in items if q in (it.get("content") or "")]
    facts = [
        {
            "fact_type": it["fact_type"],
            "region_key": it["region_key"],
            "kb_id": it["kb_id"],
            "content": it["content"],
            "year": it["year"],
            "source_ref": it["source_ref"],
        }
        for it in items
    ]
    # [pisuan-custom] W0 埋点（未命中也记，0 结果是查询质量信号）
    _track_usage(
        "lookup_regional_fact",
        args_summary={"fact_type": fact_type, "region_key": region_key, "kb_id": resolved_kb, "q": q or None},
        result_count=len(facts),
        source="regional_facts",
    )
    if not facts:
        return {
            "facts": [],
            "total": 0,
            "hint": (
                f"区域 {region_key} 暂无已核实的{fact_type}类事实（归属管理页尚未裁决入库）；"
                "禁止虚构区域实况——可检索类比矿的公开环评报告（query_kb / web_search），"
                "或提示用户向业主索取该矿区实测资料"
            ),
        }
    return {
        "facts": facts,
        "total": len(facts),
        "note": "仅含归属管理已核实（confirmed）的区域事实，引用时标注 source_ref；draft/retired 不对外",
    }
