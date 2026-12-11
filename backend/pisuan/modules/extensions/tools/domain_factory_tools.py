"""领域知识工厂的工具：知识查询、报告写作与计算。

[pisuan-custom] 来自 localized 的 agents/toolkits/buildin/tools.py（上游 0.7 线的那一批领域工具，上游 0.8 已移除）。
它们是通用工具：按上游内置工具的约定注册进全局工具注册表，任何智能体都可以按需选用，不与技能捆绑。
category 必须是 builtin——运行时只从这一类里解析智能体配置的工具名；领域归属由 tags 体现。
注册靠 tools/builtin/__init__.py 里的显式导入。

相对 0.7 线的改动：
- 会话的知识库范围在上游 0.8 里是 "all" 或 id 列表，不再能直接迭代；范围判定改为
  「当前用户权限 ∩ 会话选择」（visible_knowledge_bases），与知识库工具同一个判定。
- 文件一律经 Project Workdir 写入，不再直接写宿主目录。
- 沉陷参数查表只在当前会话可见的 milvus 库里检索（原先检索系统里全部的库）。
"""

import asyncio
import math
import re
from io import BytesIO

from langgraph.prebuilt.tool_node import ToolRuntime
from pydantic import BaseModel, Field, field_validator

from pisuan.infrastructure.filesystem import await_io
from pisuan.infrastructure.observability.logging import logger
from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository
from pisuan.modules.domain_factory.repositories.domain_factory_repository import (
    GENERAL_DOMAIN_CODE,
    DomainFactoryRepository,
    _normalize_report_type,
)
from pisuan.modules.extensions.tools.builtin.file_context import resolve_file_context, runtime_context_value
from pisuan.modules.extensions.tools.registry import tool
from pisuan.modules.workspace.filesystem import Workspace
from pisuan.modules.workspace.runtime_paths import runtime_path_for_workdir_scope
from pisuan.modules.workspace.workdir import Workdir

# W0 取用率埋点：工厂产物读取类工具的取用留痕（fire-and-forget，埋点失败绝不阻断工具主流程）。
# 台账表 domain_factory_tool_usage，只增不改。
_tracking_tasks: set = set()


class CreateReportInput(BaseModel):
    thread_id: str
    title: str
    domain: str
    report_type: str
    kb_id: str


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


def _selected_knowledges(runtime: ToolRuntime) -> str | list[str]:
    """读取会话的知识库范围。上游 0.8 里它是 "all" 或 id 列表，未改过配置时默认是 "all"。"""
    context = getattr(runtime, "context", None)
    return (context.get("knowledges") if isinstance(context, dict) else getattr(context, "knowledges", None)) or []


async def _resolve_graph_scope(kb_id: str | None, runtime: ToolRuntime) -> tuple[str, str]:
    """解析并校验图谱查询边界；零库、多库、不可见库、混合归属都必须显式拒绝。"""
    from pisuan.modules.knowledge.services.access import visible_knowledge_bases

    resolved = str(kb_id or "").strip()
    # 会话可见范围 = 当前用户权限 ∩ 会话选择，与知识库工具用的是同一个判定。
    visible = await visible_knowledge_bases(runtime_context_value(runtime, "uid"), selection=_selected_knowledges(runtime))
    enabled_ids = [str(kb["kb_id"]).strip() for kb in visible if str(kb.get("kb_id") or "").strip()]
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


_OUTPUT_FILE_NAME = re.compile(r"[A-Za-z0-9_.-]+")


def _safe_file_part(value: str) -> str:
    """把外部传入的标识压成可用于文件名的片段：只保留字母、数字、下划线与连字符。"""
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(value or ""))[:64]


def _write_workdir_output(runtime: ToolRuntime, file_name: str, content: str) -> str:
    """把文本写进当前 Project Workdir 的 outputs/，返回对话里可引用的运行时路径。"""
    if not _OUTPUT_FILE_NAME.fullmatch(file_name):
        raise ValueError(f"非法的输出文件名: {file_name}")
    uid, workdir_relative_path = resolve_file_context(runtime)
    workdir = Workdir(workdir_relative_path, Workspace(uid))
    workdir.workspace.upload_authorized_file_from_stream(
        workdir.resolve_path(f"/outputs/{file_name}"),
        BytesIO(content.encode("utf-8")),
        max_bytes=None,
        root=workdir.root_path,
    )
    return runtime_path_for_workdir_scope(workdir_relative_path, f"/outputs/{file_name}")


GET_CHAPTER_OUTLINE_DESCRIPTION = """
取某章节的结构化大纲（入库→写作的桥产出）。
返回 purpose/overview/key_points/content_requirements/regulations/entity_bindings/
expected_tables/expected_charts/expected_formulas/expected_figures/writing_example/writing_hints。
writer 写每章前调用此工具获取本章编写蓝图；compliance-checker 用它取 regulations。
canonical_chapter_key 是归一化章节名（如"地下水环境影响预测"），不是原始章节号。
domain/report_type 必须使用数据字典中的 code（用 list_report_types 查询合法值）。
"""


@tool(
    category="builtin",
    tags=["知识工厂", "大纲"],
    display_name="取章节大纲",
    description=GET_CHAPTER_OUTLINE_DESCRIPTION,
    args_schema=ChapterOutlineInput,
)
async def get_chapter_outline(
    domain: str, report_type: str, canonical_chapter_key: str, kb_id: str | None = None, runtime: ToolRuntime = None
) -> dict:
    """获取指定章节的结构化大纲。优先查图谱，回退 DB。

    回退时在返回里标注 _source=db_fallback + _degraded_note，让调用方（agent）感知
    并可转告用户"当前图谱不可用，使用数据库回退数据"，避免静默降级。
    """
    from pisuan.modules.domain_factory.services.graph_query_service import GraphQueryService

    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    report_type = _normalize_report_type(report_type)
    resolved_kb, attribution = await _resolve_graph_scope(kb_id, runtime)
    graph_errored = False
    try:
        graph_svc = GraphQueryService()
        try:
            outline = await graph_svc.get_chapter_outline(
                domain, report_type, canonical_chapter_key, attribution=attribution, kb_id=resolved_kb
            )
            if outline:
                outline.setdefault("_source", "graph")
                # W0 埋点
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
        logger.warning(f"[graph-degraded] get_chapter_outline 图谱查询失败,回退 DB: {domain}/{report_type}/{canonical_chapter_key} - {e}")
        graph_errored = True
    repo = DomainFactoryRepository()
    out = await repo.get_outline(domain, report_type, canonical_chapter_key, attribution=attribution if resolved_kb else None)
    if out:
        out["_source"] = "db_fallback" if graph_errored else "db"
        if graph_errored:
            out["_degraded_note"] = "图谱查询失败，此为数据库回退数据（可能与图谱不完全一致），请在回复中告知用户当前图谱不可用"
        # W0 埋点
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
    # W0 埋点（未命中也记，0 结果是查询质量信号）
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
    category="builtin",
    tags=["知识工厂", "数据字典"],
    display_name="查报告类型",
    description=LIST_REPORT_TYPES_DESCRIPTION,
)
async def list_report_types(domain: str) -> list[dict]:
    """查询数据字典中指定领域的报告类型 code。"""
    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    repo = DomainEntityRepository()
    # W0 埋点
    out = await repo.list_report_types(domain)
    _track_usage("list_report_types", domain=domain, result_count=len(out))
    return out


LIST_CHAPTER_KEYS_DESCRIPTION = """
列出某领域+报告类型下所有已入库的章节归一化名（canonical_chapter_key）。
调用 get_chapter_outline / get_templates 前先用此工具获取合法的 canonical_chapter_key 列表，避免猜测导致空查询。
"""


@tool(
    category="builtin",
    tags=["知识工厂", "大纲"],
    display_name="列出章节",
    description=LIST_CHAPTER_KEYS_DESCRIPTION,
    args_schema=ChapterKeysInput,
)
async def list_chapter_keys(domain: str, report_type: str, kb_id: str | None = None, runtime: ToolRuntime = None) -> list[str]:
    """列出指定领域+报告类型下所有已入库的 canonical_chapter_key。优先查图谱，回退 DB。"""
    from pisuan.modules.domain_factory.services.graph_query_service import GraphQueryService

    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    report_type = _normalize_report_type(report_type)
    resolved_kb, attribution = await _resolve_graph_scope(kb_id, runtime)
    try:
        graph_svc = GraphQueryService()
        try:
            keys = await graph_svc.list_chapter_keys(domain, report_type, attribution=attribution, kb_id=resolved_kb)
            if keys:
                # W0 埋点
                _track_usage("list_chapter_keys", domain=domain, report_type=report_type, result_count=len(keys), source="graph")
                return keys
        finally:
            graph_svc.close()
    except Exception as e:
        logger.warning(f"[graph-degraded] list_chapter_keys 图谱查询失败,回退 DB: {domain}/{report_type} - {e}")
    repo = DomainFactoryRepository()
    # W0 埋点
    out = await repo.list_chapter_keys(domain, report_type, attribution=attribution if resolved_kb else None)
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
    category="builtin",
    tags=["知识工厂", "大纲"],
    display_name="列出叶子节",
    description=LIST_LEAF_SECTIONS_DESCRIPTION,
    args_schema=LeafSectionsInput,
)
async def list_leaf_sections(domain: str, report_type: str, kb_id: str | None = None, runtime: ToolRuntime = None) -> list[dict]:
    """列出叶子章节及其稳定身份，供逐节模板查询精确定位。"""
    from pisuan.modules.domain_factory.services.graph_query_service import GraphQueryService

    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    report_type = _normalize_report_type(report_type)
    resolved_kb, attribution = await _resolve_graph_scope(kb_id, runtime)
    graph_svc = GraphQueryService()
    try:
        sections = await graph_svc.list_leaf_sections(domain, report_type, attribution=attribution, kb_id=resolved_kb)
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
    category="builtin",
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
    runtime: ToolRuntime = None,
) -> list[dict]:
    """获取结构化段落模板。优先查图谱，回退 DB。回退条目带 _source 标注（对齐 get_chapter_outline）。"""
    from pisuan.modules.domain_factory.services.graph_query_service import GraphQueryService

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
                templates = await graph_svc.get_templates(domain, report_type, **lookup_kwargs)
                for item in templates:
                    if isinstance(item, dict):
                        item.setdefault("_source", "graph")
                _track_usage(
                    "get_templates",
                    domain=domain,
                    report_type=report_type,
                    args_summary=scope_args,
                    result_count=sum(1 for item in templates if item.get("_source") != "aggregation_scope"),
                    source="graph",
                )
                return templates
            finally:
                graph_svc.close()
        except Exception as e:
            logger.warning(
                f"[graph-degraded] get_templates 章节模板查询失败,不回退同名 canonical: {domain}/{report_type}/{scope_args} - {e}"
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
                    domain, report_type, canonical_chapter_key, attribution=attribution, kb_id=resolved_kb
                )
                if templates:
                    # D5: 标注来源，让调用方能区分图谱数据与数据库回退数据。
                    for item in templates:
                        if isinstance(item, dict):
                            item.setdefault("_source", "graph")
                    # W0 埋点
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
            logger.warning(f"[graph-degraded] get_templates 图谱查询失败,回退 DB: {domain}/{report_type}/{canonical_chapter_key} - {e}")
            graph_errored = True
    repo = DomainFactoryRepository()
    out = await repo.list_learned_templates_by_key(
        domain, report_type, canonical_chapter_key, attribution=attribution if resolved_kb else None
    )
    # D5: 数据库回退不静默降级，对齐 get_chapter_outline 的 _source/_degraded_note 约定。
    for item in out:
        if isinstance(item, dict):
            item["_source"] = "db_fallback" if graph_errored else "db"
            if graph_errored:
                item["_degraded_note"] = "图谱查询失败，此为数据库回退数据（可能与图谱不完全一致），请在回复中告知用户当前图谱不可用"
    # W0 埋点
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
    category="builtin",
    tags=["报告"],
    display_name="创建报告",
    description=CREATE_REPORT_DESCRIPTION,
    args_schema=CreateReportInput,
)
async def create_report(
    thread_id: str,
    title: str,
    domain: str,
    report_type: str,
    kb_id: str,
    runtime: ToolRuntime = None,
) -> dict:
    """为一篇报告创建持久化记录并绑定当前用户，返回 report_id。"""
    domain = GENERAL_DOMAIN_CODE  # 去领域化：形参保留兼容写手 prompts，语义恒通用域
    report_type = _normalize_report_type(report_type)
    repo = DomainFactoryRepository()
    return await repo.create_report(
        thread_id=thread_id,
        title=title,
        domain_code=domain,
        report_type_code=report_type,
        kb_id=kb_id,
        created_by=runtime_context_value(runtime, "uid"),
    )


GET_REPORT_DESCRIPTION = """
取报告全景快照:status + PPS 参数列表 + 章节注册表(含已完成章摘要,供交叉引用)。
每章写作前调用一次注入上下文。
"""


@tool(
    category="builtin",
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
    category="builtin",
    tags=["报告", "PPS"],
    display_name="设置项目参数",
    description=SET_PPS_PARAM_DESCRIPTION,
)
async def set_pps_param(report_id: str, entity_key: str, name: str, value: str, value_type: str, unit: str, source: str) -> dict:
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
    category="builtin",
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
    preview_path = await _write_chapter_preview(runtime, report_id, canonical_chapter_key, content_md, status)
    if preview_path:
        result["preview_path"] = preview_path
        result["提示"] = (
            "本章节已存入数据库并生成 preview 文件；全部章节完成后，"
            "编排者调 assemble_report 合并成当前 Project Workdir outputs 下的 report_{id}.md"
        ).replace("{id}", report_id)
    return result


async def _write_chapter_preview(runtime: ToolRuntime, report_id: str, chapter_key: str, content_md: str, status: str) -> str | None:
    """done/review 章节写 preview 文件到当前 Workdir 的 outputs，返回路径；writing/skipped/pending_data 不写。"""
    if status not in ("done", "review") or not (content_md or "").strip():
        return None
    safe_key = _safe_file_part(chapter_key)[:48] or "chapter"
    file_name = f"chapter_preview_{_safe_file_part(report_id)}_{safe_key}.md"
    try:
        return await await_io(asyncio.to_thread(_write_workdir_output, runtime, file_name, content_md))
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
    category="builtin",
    tags=["报告", "装配"],
    display_name="装配报告",
    description=ASSEMBLE_REPORT_DESCRIPTION,
    args_schema=AssembleReportInput,
)
async def assemble_report(report_id: str, runtime: ToolRuntime) -> dict:
    """合并 done/review 章节 + 解析 {{REF}} + 检测 {{MISSING}} + 写出 artifact，返回成稿信息。

    含 review 是语义校正：review=写完等人审阅的完稿，本就该进成稿草稿；writing=进行中才排除。
    """
    from pisuan.modules.domain_factory.services.ref_resolver import _MISSING_RE, resolve_refs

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
    artifact_path = await await_io(asyncio.to_thread(_write_workdir_output, runtime, f"report_{_safe_file_part(report_id)}.md", markdown))
    await repo.mark_assembled(report_id)
    return {
        "markdown": markdown[:500] + ("..." if len(markdown) > 500 else ""),
        "artifact_path": artifact_path,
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
    category="builtin",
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
    category="builtin",
    tags=["计算工具", "水环境"],
    display_name="一维稳态水质模型",
    description=CALCULATE_WATER_CAPACITY_DESCRIPTION,
)
async def calculate_water_capacity(C0: float, K: float, x: float, u: float) -> dict:
    """一维稳态水质模型: C(x) = C₀ exp(-Kx/u)"""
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
从当前会话可见的知识库（规范库/模板库等 milvus 库）检索地表沉陷预测相关内容：规范条文限值、
同类矿区案例参数。用于数据调研章节快速取证。

参数:
- depth: 采深范围描述 (如 "300-500m")
- coal_seam: 煤层厚度描述 (如 "2-5m")
- angle: 煤层倾角描述 (如 "0-15°")

返回:
- matched: 检索命中列表 (content + source)，null 表示未命中
- hint/error: 未命中或异常时的说明
"""


class SubsidenceLookupInput(BaseModel):
    """沉陷参数查表的入参。runtime 由框架注入，不入 schema：带 runtime 的工具必须显式声明入参模型，
    否则推断出的模型会含 ToolRuntime 字段，工具目录接口在生成 JSON Schema 时报错。"""

    depth: str = Field(description="采深范围描述，如 300-500m")
    coal_seam: str = Field(description="煤层厚度描述，如 2-5m")
    angle: str = Field(description="煤层倾角描述，如 0-15°")


@tool(
    category="builtin",
    tags=["计算工具", "沉陷"],
    display_name="沉陷参数查表",
    description=LOOKUP_SUBSIDENCE_DESCRIPTION,
    args_schema=SubsidenceLookupInput,
)
async def lookup_subsidence_params(depth: str, coal_seam: str, angle: str, runtime: ToolRuntime) -> dict:
    """从当前会话可见的知识库检索地表沉陷预测相关条文与同类案例参数。"""
    try:
        from pisuan.modules.knowledge.runtime import knowledge_base
        from pisuan.modules.knowledge.services.access import visible_knowledge_bases

        visible = await visible_knowledge_bases(runtime_context_value(runtime, "uid"), selection=_selected_knowledges(runtime))
        milvus_dbs = [kb for kb in visible if kb.get("kb_type") == "milvus"]
        if not milvus_dbs:
            return {"matched": None, "hint": "知识库中没有可用的 milvus 知识库，建议委托专业建模"}

        query = f"地表沉陷预测 采深{depth} 煤层{coal_seam} 倾角{angle}"
        matched: list[dict] = []
        for db in milvus_dbs:
            output = await knowledge_base.retrieve(db["kb_id"], query)
            # 每库至多取 3 条
            for r in ((output or {}).get("results") or [])[:3]:
                content = str(r.get("content") or "")
                if content:
                    matched.append({"content": content[:500], "source": f"{db['name']}({r.get('file_id', '')})"})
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


LOOKUP_REGIONAL_FACT_DESCRIPTION = """
查归属管理已核实（confirmed）的区域事实仓库（domain_factory_regional_facts）。
fact_type 四类：monitoring（监测）/ sensitive_target（敏感目标）/ measure（措施）/ constraint（约束）。
region_key 必填；kb_id 省略时取会话唯一启用库，多库/零库必须显式指定。事实按知识库归属隔离，不跨库混供。
写监测布点、敏感目标、环保措施、区域约束相关章节时用此工具取已核实事实，不要凭记忆编造；
无匹配时按 hint 走类比矿或向业主索取数据，不得虚构区域实况。
"""


@tool(
    category="builtin",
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
    runtime: ToolRuntime = None,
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
    # W0 埋点（未命中也记，0 结果是查询质量信号）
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


LOOKUP_STANDARD_INDICATOR_DESCRIPTION = """
查标准规范库的限值指标（standard_indicators，由"标准规范库加工"富化产出）。
给定污染物名（如 SO2/NO2/TSP/颗粒物）+ 可选文档编号（如 GB 3095-2012），返回匹配的限值行：
[{doc_code, unit_no, pollutant, metric, limit_value, unit, condition, category, period}]。
其中 category 为适用档位（如 III类/2类区/现有企业），period 为时间周期（如 年平均/24小时/昼间），无则为空串。
写污染物浓度/排放标准相关章节时用此工具拿权威限值，不要凭记忆编造。
"""


@tool(
    category="builtin",
    tags=["知识工厂", "标准规范"],
    display_name="查标准限值",
    description=LOOKUP_STANDARD_INDICATOR_DESCRIPTION,
)
async def lookup_standard_indicator(pollutant: str, doc_code: str | None = None) -> dict:
    """从标准规范库查污染物的限值指标。"""
    pollutant = (pollutant or "").strip()
    if not pollutant:
        return {"error": "pollutant 必填（如 SO2/NO2/TSP）"}
    # 延迟导入：法规库服务会带起模型适配与知识库运行时，不该在工具注册时加载
    from pisuan.modules.domain_factory.regulation_library.enrichment_service import query_indicators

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
