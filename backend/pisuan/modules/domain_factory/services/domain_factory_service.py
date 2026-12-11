"""Domain Factory Service - 领域知识工厂服务层"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC
from pathlib import Path
from typing import Any, ClassVar, Literal

import aiofiles
from pydantic import BaseModel, Field

from pisuan.infrastructure.observability.logging import logger
from pisuan.infrastructure.runtime_settings import get_user_data_dir
from pisuan.modules.domain_factory.chapter_key import normalize_chapter_key
from pisuan.modules.domain_factory.jobs import enqueue_domain_factory_job
from pisuan.modules.domain_factory.options import domain_factory_llm_opts
from pisuan.modules.domain_factory.repositories.domain_factory_repository import GENERAL_DOMAIN_CODE, DomainFactoryRepository
from pisuan.modules.domain_factory.services.domain_factory_region import (
    KB_ATTRIBUTION_MODES,
    VALID_SCOPES,
    apply_min_permissive,
    derive_template_region,
    domain_factory_file_ids,
    extract_fact_signal,
    extract_region_signal,
    extract_year,
    fact_type_for_category,
    l1_task_attribution,
    normalize_attribution,
    region_key_for_label,
    region_label_for_key,
    template_effective_scope,
)
from pisuan.modules.domain_factory.services.entity_meta_service import EntityMetaAdapter, EntityMetaMatcher, SlotEntityMapper
from pisuan.modules.models.chat import select_model
from pisuan.modules.system.options import system_options
from pisuan.shared.datetime import utc_isoformat, utc_now
from pisuan.shared.hashing import hashstr
from pisuan.workers.background_job_context import BackgroundJobContext


# [pisuan-custom] spec-W1 P1-1a：泛化结构化输出 schema（type 词表与 VALID_SLOT_TYPES 同步维护）
class GeneralizedSlot(BaseModel):
    name: str
    type: Literal["parameter", "enum", "descriptive", "reference"] = "parameter"
    value: str = ""
    description: str = ""
    suggested_source: str = ""
    vocabulary: list[str] = Field(default_factory=list)


class GeneralizedTemplate(BaseModel):
    generalized: str = ""
    slots: list[GeneralizedSlot] = Field(default_factory=list)
    condition: str = ""
    summary: str = ""
    key_points: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    # [pisuan-custom] W3 L2 便车：归属建议（LLM 显式产出才有值；None=无证据，
    # structured 通道 model_dump 物化 None 无副作用——不参与 min-permissive 证据集）
    scope: str | None = None
    region: str | None = None


# ---------------------------------------------------------------------------
# 入库工具函数：去噪与上下文重组
# ---------------------------------------------------------------------------


def clean_title(title: str) -> str:
    """去除标题开头的章节编号（去噪处理）

    示例：
    - "4. 环境现状调查" -> "环境现状调查"
    - "4.1 大气环境" -> "大气环境"
    - "7.1.2 水资源分析" -> "水资源分析"
    """
    if not title:
        return ""
    return re.sub(r"^[\d\.]+\s*", "", title).strip()


def build_embedding_text(
    industry: str,
    report_type: str,
    parent_section_title: str,
    current_section_title: str,
    content: str,
) -> str:
    """构造用于向量化的文本（去噪与上下文重组）

    构造公式：[行业领域] + [报告类型] + [去噪后的父级章节] + [去噪后的当前章节] + [段落原文]

    示例输出：
    "行业：煤炭；报告：环评报告；背景：环境现状调查 - 大气环境；内容：PM10日均浓度..."
    """
    clean_parent = clean_title(parent_section_title) if parent_section_title else ""
    clean_current = clean_title(current_section_title) if current_section_title else ""

    parts: list[str] = []
    if industry:
        parts.append(f"行业：{industry}")
    if report_type:
        parts.append(f"报告：{report_type}")
    if clean_parent or clean_current:
        if clean_parent and clean_current:
            parts.append(f"背景：{clean_parent} - {clean_current}")
        elif clean_current:
            parts.append(f"背景：{clean_current}")
    if content:
        parts.append(f"内容：{content}")

    return "；".join(parts)


def _safe_filename(name: str) -> str:
    sanitized = re.sub(r"[^\w\-.]+", "_", name)
    return sanitized[:180] or "document"


@dataclass
class DomainTaskDTO:
    """领域任务数据传输对象"""

    id: str
    file_name: str
    domain_label: str
    domain_code: str
    status: str
    uploaded_at: str | None
    ai_confidence: int | None
    reviewer: str | None
    committed_at: str | None
    error_message: str | None = None
    document_type: str | None = None
    report_type_code: str | None = None

    def to_summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "file_name": self.file_name,
            "domain_label": self.domain_label,
            "domain": self.domain_code,
            "status": self.status,
            "uploaded_at": self.uploaded_at,
            "ai_confidence": self.ai_confidence,
            "reviewer": self.reviewer,
            "committed_at": self.committed_at,
            "error_message": self.error_message,
            "document_type": self.document_type,
            "report_type_code": self.report_type_code,
        }


class DomainFactoryService:
    """领域知识工厂服务 - 核心业务逻辑"""

    # 泛化词表预算：逐段 prompt 的 Schema 变量条数上限（前后端 PROMPT_PROPERTY_LIMIT 同口径）
    SCHEMA_VARIABLE_BUDGET = 200
    # 段落相关度匹配时跳过的泛化实体名（避免「数据/参数」类名字全文命中造成词表被噪声实体占满）
    GENERIC_ENTITY_NAMES = {"数据", "参数", "信息", "情况", "指标", "要求", "标准", "结果", "内容", "名称", "类型", "方案", "措施"}
    # 实体名字符覆盖率阈值：名字的去重字符 ≥34% 出现在段落文本中视为相关
    CHAR_OVERLAP_THRESHOLD = 0.34

    # 类级别共享状态：章节提取任务缓存 (task_id -> task_state)
    _extract_tasks: dict[str, dict[str, Any]] = {}

    def __init__(self):
        self.repo = DomainFactoryRepository()
        self._storage_dir = get_user_data_dir() / "domain_factory"
        self._storage_dir.mkdir(parents=True, exist_ok=True)
        self._entity_adapter = EntityMetaAdapter()
        self._entity_matcher = EntityMetaMatcher()
        self._slot_mapper = SlotEntityMapper()
        # 模板系统（延迟加载）
        self._template_library: Any = None
        self._template_matcher: Any = None
        # Prompt 模板缓存
        self._prompt_templates: dict[str, str] | None = None

    async def _get_template_matcher(self, domain: str = GENERAL_DOMAIN_CODE) -> Any:
        """获取或创建模板匹配器（延迟加载，含 DB 学习模板）"""
        if self._template_matcher is not None:
            return self._template_matcher

        try:
            from pisuan.modules.domain_factory.services.template_library import TemplateLibrary
            from pisuan.modules.domain_factory.services.template_matcher import TemplateMatcher

            library = TemplateLibrary()
            templates = library.get_templates_by_domain(domain)
            if not templates:
                templates = library.get_all_templates()

            # 从 DB 加载学习模板并注入
            try:
                db_templates = await self.repo.list_learned_templates(domain_code=domain)
                if db_templates:
                    library.add_templates_from_list(db_templates)
            except Exception as db_err:
                logger.warning(f"加载 DB 学习模板失败: {db_err}")

            all_templates = list(library.templates.values())
            if all_templates:
                self._template_library = library
                self._template_matcher = TemplateMatcher(all_templates)
                logger.info(f"模板匹配器已加载: {len(all_templates)} 个模板 (含 DB 学习模板), domain={domain}")
            else:
                logger.info("模板库为空，跳过模板匹配")
        except Exception as e:
            logger.warning(f"加载模板匹配器失败: {e}")

        return self._template_matcher

    @staticmethod
    def _extract_learned_match_ids(paragraphs: list[dict]) -> list[int]:
        """从段落 template_match 提取学习模板 id（形如 learned_42，见 template_library.add_templates_from_list）。"""
        ids: set[int] = set()
        for p in paragraphs:
            tm = p.get("template_match") or {}
            tid = str(tm.get("template_id") or "")
            if tid.startswith("learned_"):
                try:
                    ids.add(int(tid[len("learned_") :]))
                except ValueError:
                    continue
        return sorted(ids)

    async def _increment_learned_template_match_counts(self, paragraphs: list[dict]) -> None:
        """ETL 标题命中学习模板后自增 match_count（bug-353：原调用点方法不存在，AttributeError 被吞）。"""
        ids = self._extract_learned_match_ids(paragraphs)
        if not ids:
            return
        await self.repo.increment_learned_template_match_counts(ids)
        logger.info(f"学习模板 match_count 自增: {len(ids)} 个模板")

    @staticmethod
    def _collect_l2_suggestions(paragraph_results: dict) -> dict[str, str]:
        """[pisuan-custom] W3 L2 便车：泛化结果中首个显式 scope/region 建议（None=无证据不采集）。"""
        for result in paragraph_results.values():
            suggestion: dict[str, str] = {}
            if result.get("scope"):
                suggestion["scope"] = str(result["scope"])
            if result.get("region"):
                suggestion["region"] = str(result["region"])
            if suggestion:
                return suggestion
        return {}

    @staticmethod
    def _build_attribution_patch(task_row, paragraph_results: dict) -> dict[str, Any]:
        """[pisuan-custom] W3 任务级归属：L1 文档身份词表优先，L2 便车仅补 NULL 列。"""
        patch: dict[str, Any] = {}
        l1 = l1_task_attribution(
            {
                "file_name": task_row.file_name,
                "document_type": task_row.document_type,
                "report_type_code": task_row.report_type_code,
            }
        )
        if l1:
            if not task_row.region_key:
                patch["region_label"] = l1["region_label"]
                patch["region_key"] = l1["region_key"]
            if not task_row.scope:
                patch["scope"] = "regional"
        l2 = DomainFactoryService._collect_l2_suggestions(paragraph_results)
        if l2.get("scope") and not task_row.scope and "scope" not in patch:
            patch["scope"] = l2["scope"]
        if l2.get("region") and not task_row.region_label and "region_label" not in patch:
            patch["region_label"] = str(l2["region"]).strip()
            rk = region_key_for_label(str(l2["region"]))
            if rk and not task_row.region_key:
                patch["region_key"] = rk
        return patch

    # ========== LLM 调用治理（[pisuan-custom] ETL P0-1：StepOutcome 台账 / 重试 / 熔断） ==========

    # provider 类错误：可退避重试并计入熔断；json_parse/schema_invalid 仅重试不计熔断；other 不重试
    PROVIDER_ERROR_TYPES: ClassVar[set[str]] = {"rate_limit", "quota", "timeout", "api_error"}
    CIRCUIT_BREAKER_THRESHOLD: ClassVar[int] = 5  # 连续 provider 类错误达到该值即熔断
    PROVIDER_RETRY_MAX: ClassVar[int] = 3  # provider 类错误指数退避重试次数（2/4/8s）
    JSON_RETRY_MAX: ClassVar[int] = 1  # json_parse/schema_invalid 重试次数
    RETRY_BACKOFF_BASE_SECONDS: ClassVar[float] = 2.0
    # 单次 LLM 调用客户端超时：停滞型断供（端点不拒绝也不响应）时唯一可观测的失败信号；
    # 取值需覆盖「串行端点 + 泛化并发」下的队尾排队等待（并发 2 × 单次 ~70s ≈ 2.5min），
    # 再留余量取 5 分钟。2026-10-03 复盘：120s 在队尾等待场景会误杀健康调用，触发熔断误伤
    LLM_CALL_TIMEOUT_SECONDS: ClassVar[float] = 300.0

    # ========== Prompt 模板管理 ==========

    # 默认 Prompt 模板（与前端 PromptConfigView.vue 中的 defaultPrompts 保持同步）
    _PROMPT_DEFAULTS: dict[str, str] = {
        "extract": (
            "你是一个专业的文档信息提取助手。请从以下文档中提取结构化信息。\n\n"
            "## 需要提取的字段：\n{variables}\n\n"
            "## 文档内容：\n{content}\n\n"
            "## 输出要求：\n"
            "请以 JSON 格式返回提取结果，格式如下：\n"
            '{{\n  "字段Key": "提取到的值",\n  "_confidence_字段Key": 0.0-1.0之间的置信度\n}}\n\n'
            "注意：\n"
            "1. 只返回 JSON，不要有其他内容\n"
            "2. 如果某个字段在文档中未找到，设置值为 null\n"
            "3. 置信度 1.0 表示非常有把握，0.5 表示不确定\n"
            "4. 只提取文档中明确提到的信息，不要推断"
        ),
        "template": (
            "你是一个负责生成环评模板的专家，请将下方段落泛化为模板，使用双层大括号 {{插槽名称}} 表示可替换变量。\n\n"
            "重要：插槽命名必须统一使用中文名称，格式为 {{中文名称}}。\n\n"
            "命名示例：\n"
            "- 项目名称：{{项目名称}}\n"
            "- 行政区域：{{行政区域}}\n"
            "- 产能数值：{{产能数值}}\n"
            "- 保护目标名称：{{保护目标名称}}\n\n"
            "泛化粒度规则：\n"
            "1. 每个段落提取的 slot 不超过 5 个\n"
            "2. 固定单位（m、Mt/a、年、度、mm、km、km²、%、mg/L）不作为独立 slot，合并到数值变量中\n"
            "3. 描述性短语保持原文，不拆分为变量\n"
            "4. 方向/位置描述保持原样\n"
            "5. 只提取具有跨项目复用价值的变量\n"
            '6. 相关数值合并：如"630～1200m"合并为{{海拔范围}}，不拆为最小值/最大值/单位\n'
            '7. 禁止使用"方位1""特征2""区域1"等无语义编号命名，每个 slot 必须有明确业务含义\n'
            "8. 地理描述、环境特征等较长描述文字，如不适合拆为 slot，用 [叙述标记: 描述内容] 标记\n"
            "9. 归属辅助（可选）：若该段内容明显全国普适或仅适用于特定矿区/规划区，"
            "输出 scope（universal=全国普适/regional=特定矿区或规划区/project=仅本项目）与 region"
            "（矿区或规划区名称）；不确定必须省略这两个字段，禁止猜测\n\n"
            "需要：\n"
            "1. 给出泛化后的文本（保持原文逻辑结构不变）；\n"
            "2. 列出每个插槽的含义及推荐数据来源，并附带被替换前的原文文字（value 字段，用于审核时恢复原文）；\n"
            '3. 如果段落包含判断逻辑（如"因此"、"所以"、"如果...则"、"当...时"等），提取触发该模板的前提条件；\n'
            "4. 严格只输出 JSON，不要输出任何自然语言解释或前后缀文本；\n"
            "5. 严格禁止输出代码块标记（例如 ```json 或 ```）；\n"
            "6. 插槽名称必须统一使用中文，格式为 {{中文名称}}。\n"
            "7. 同时给出该段落的通用摘要与关键要点（双产物：模板+槽位与摘要+要点）；\n\n"
            "文本：\n{content}\n\n"
            "Schema 变量提示：\n{schema_text}\n\n"
            "输出 JSON 结构：\n"
            "{{\n"
            '  "generalized": "...包含 {{产能数值}} ...",\n'
            '  "summary": "一句话摘要（不超过50字，无则空串）",\n'
            '  "key_points": ["要点1", "要点2"],\n'
            '  "slots": [\n'
            "     {{\n"
            '       "name": "插槽中文名称",\n'
            '       "type": "parameter|enum|descriptive|reference 四选一（参数/枚举/描述/引用）",\n'
            '       "value": "被替换前的原文文字（必填，如 \\"7.9℃\\"）",\n'
            '       "description": "插槽含义描述",\n'
            '       "suggested_source": "推荐数据来源"\n'
            "     }}\n"
            "  ],\n"
            '  "scope": "universal|regional|project（可选，不确定则省略）",\n'
            '  "region": "scope 为 regional 时的矿区/规划区名称，如：横城矿区（否则省略）",\n'
            '  "condition": "IF (条件表达式) == True",\n'
            '  "metadata": {{\n'
            '    "chapter": "{chapter_hint}",\n'
            '    "tags": ["{domain_label}"]\n'
            "  }}\n"
            "}}"
        ),
        "schema_generation": (
            "你是一个专业的领域专家。请根据以下文档内容生成标准化的 Schema 配置。\n\n"
            "## 文档领域：\n{domain}\n\n"
            "## 文档内容摘要：\n{content}\n\n"
            "## 要求：\n"
            "1. 识别文档中的关键信息字段\n"
            "2. 为每个字段指定合适的数据类型和控件类型\n"
            "3. 生成符合领域规范的字段命名\n"
            "4. 输出 JSON 格式：\n"
            "{\n"
            '  "variables": [\n'
            "    {\n"
            '      "key": "字段Key",\n'
            '      "label": "字段显示名",\n'
            '      "data_type": "string|number|boolean|date",\n'
            '      "widget": "Input|InputNumber|Select|DatePicker",\n'
            '      "unit": "单位",\n'
            '      "group": "分组名称",\n'
            '      "required": true/false,\n'
            '      "prompt": "提取提示词"\n'
            "    }\n"
            "  ],\n"
            '  "chapters": [\n'
            '    {"key": "ch1", "title": "章节标题"}\n'
            "  ]\n"
            "}"
        ),
        "section_generalization": (
            "你是一个专业的环评报告分析助手。请对以下章节进行泛化处理。\n\n"
            "## 行业领域：\n{industry}\n\n"
            "## 报告类型：\n{report_type}\n\n"
            "## 章节标题：\n{title}\n\n"
            "## 章节内容：\n{content}\n\n"
            "## 标准章节代码参考：\n{standard_codes}\n\n"
            "## 要求：\n"
            "1. 提取章节的核心内容和结构\n"
            "2. 生成模板化的章节框架\n"
            "3. 识别需要填写的关键参数\n"
            "4. 输出 JSON 格式：\n"
            "{\n"
            '  "generalized_content": "泛化后的内容模板",\n'
            '  "slots": [\n'
            '    {"name": "参数名称", "source": "数据来源", "required": true/false}\n'
            "  ],\n"
            '  "keywords": ["关键词1", "关键词2"],\n'
            '  "related_sections": ["相关章节1", "相关章节2"]\n'
            "}"
        ),
    }

    async def _load_prompt_templates(self) -> dict[str, str]:
        """加载 prompt 模板：先从配置文件读取，再用数据库记录覆盖"""
        if self._prompt_templates is not None:
            return self._prompt_templates

        # 1. 从配置文件读取默认模板
        templates = self._load_prompts_from_file()

        # 2. 数据库中的用户自定义模板覆盖文件默认值
        try:
            configs = await self.repo.list_prompt_configs()
            for cfg in configs:
                prompt_type = cfg.get("prompt_type", "")
                template = cfg.get("template", "")
                if prompt_type and template:
                    templates[prompt_type] = template
        except Exception as e:
            logger.warning(f"加载数据库 prompt 配置失败，仅使用文件默认值: {e}")

        self._prompt_templates = templates
        return templates

    def _load_prompts_from_file(self) -> dict[str, str]:
        """从 prompt_templates.yaml 配置文件读取默认模板"""
        import yaml

        default_templates = dict(self._PROMPT_DEFAULTS)
        # 可选的 prompt 覆盖配置，随领域工厂模块走（按模块自身位置定位，不依赖目录层级）
        config_path = Path(__file__).resolve().parent.parent / "static" / "prompt_templates.yaml"

        try:
            if config_path.exists():
                with open(config_path, encoding="utf-8") as f:
                    file_templates = yaml.safe_load(f) or {}
                for key, value in file_templates.items():
                    if isinstance(value, str) and value.strip():
                        default_templates[key] = value.strip()
                logger.info(f"已从 {config_path} 加载 prompt 模板: {list(file_templates.keys())}")
        except Exception as e:
            logger.warning(f"读取 prompt 配置文件失败，使用内置默认值: {e}")

        return default_templates

    def _invalidate_prompt_cache(self) -> None:
        """清除 prompt 模板缓存（保存配置后调用）"""
        self._prompt_templates = None

    def _render_prompt(self, template: str, **kwargs: str) -> str:
        """将 prompt 模板中的占位符替换为实际值"""
        result = template
        for key, value in kwargs.items():
            result = result.replace(f"{{{key}}}", str(value))
        return result

    # ========== Extraction Variables (Entity-driven) ==========

    async def _get_extraction_variables(self, domain_code: str | None = None) -> list[dict[str, Any]]:
        """从数据库实体库加载提取变量，回退到 JSON 文件。

        实体的属性作为提取字典，指导 LLM 识别文档中的结构化信息。
        """
        try:
            from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository

            repo = DomainEntityRepository()
            entities = await repo.list_all(domain_code=domain_code)
            if entities:
                return self._convert_db_entities_to_variables(entities)
        except Exception as e:
            logger.warning(f"从数据库加载实体变量失败: {e}")

        # 回退到 JSON 文件
        try:
            entity_defs = self._entity_matcher.loader.load()
            if not entity_defs:
                return []
            return self._entity_adapter.enhance_schema_variables([], entity_defs)
        except Exception as e:
            logger.warning(f"从 JSON 文件加载实体变量失败: {e}")
            return []

    def _convert_db_entities_to_variables(self, entities: list[dict]) -> list[dict]:
        """将数据库实体转换为 LLM 提取变量格式"""
        variables = []
        for entity in entities:
            entity_key = entity.get("entity_key", "")
            name_cn = entity.get("name_cn", "")
            category = entity.get("category", "")
            description = entity.get("description", "")
            value_type = entity.get("value_type", "String")
            unit = entity.get("unit", "")
            synonyms = entity.get("synonyms", [])

            var = {
                "key": entity_key,
                "label": name_cn,
                "data_type": value_type.lower() if value_type else "string",
                "widget": "Input",
                "unit": unit or "",
                "group": category or "基础信息",
                "required": False,
                "prompt": description,
                "source": "entity_db",
                "_entity_id": entity.get("entity_id", ""),
                "_entity_category": category,
                "synonyms": synonyms,
            }
            variables.append(var)

            # 展开子属性为独立变量
            for prop in entity.get("properties", []):
                prop_key = prop.get("key", "")
                if not prop_key:
                    continue
                variables.append(
                    {
                        "key": f"{entity_key}.{prop_key}",
                        "label": f"{name_cn} · {prop.get('name_cn', prop_key)}",
                        "data_type": prop.get("value_type", "String").lower(),
                        "widget": "Input",
                        "unit": prop.get("unit", ""),
                        "group": category or "基础信息",
                        "required": False,
                        "prompt": prop.get("description", ""),
                        "source": "entity_db_prop",
                        "_entity_id": entity.get("entity_id", ""),
                        "_entity_category": category,
                    }
                )

        return variables

    # ========== File Upload ==========

    async def save_uploaded_file(self, file_content: bytes, original_filename: str, domain_code: str) -> tuple[str, str]:
        task_id = str(uuid.uuid4())
        safe_name = _safe_filename(original_filename)
        subdir = self._storage_dir / domain_code
        subdir.mkdir(parents=True, exist_ok=True)
        file_path = subdir / f"{task_id}_{safe_name}"
        async with aiofiles.open(file_path, "wb") as f:
            await f.write(file_content)
        return task_id, str(file_path)

    # ========== Task ==========

    async def create_task(
        self,
        domain_code: str,
        file_name: str,
        file_path: str,
        uploaded_by: str | None = None,
        document_type: str = "通用",
        report_type_code: str = "通用",
        source_report_id: str | None = None,
        chapter_label: str | None = None,
    ) -> DomainTaskDTO:
        # 去领域化：不再按传入 domain 查表校验，外键统一指向通用域行
        domain = await self.repo.get_or_create_general_domain()

        if chapter_label and not source_report_id:
            source_report_id = f"sr_{uuid.uuid4().hex[:12]}"

        task_id = str(uuid.uuid4())
        task = await self.repo.create_task(
            task_id=task_id,
            domain_id=domain.id,
            file_name=file_name,
            storage_path=file_path,
            uploaded_by=uploaded_by,
        )
        task.document_type = document_type
        task.report_type_code = report_type_code
        update_data: dict = {"document_type": document_type, "report_type_code": report_type_code}
        if source_report_id:
            update_data["source_report_id"] = source_report_id
        if chapter_label:
            update_data["chapter_label"] = chapter_label
        await self.repo.update_task(task_id, update_data)

        # 注册到任务中心
        try:
            await enqueue_domain_factory_job(
                name=f"知识工厂: {file_name}",
                job_type="domain_factory",
                payload={
                    "task_id": task_id,
                    "domain_factory_task_id": task_id,  # 知识工厂原始任务ID
                    "domain_code": domain_code,
                    "domain_name": domain.name,
                    "file_name": file_name,
                    "document_type": document_type,
                    "report_type_code": report_type_code,
                },
            )
            logger.info(f"已注册 ETL 任务到任务中心: {task_id}")
        except Exception as e:
            logger.warning(f"注册任务中心失败: {e}")
            # C-3 兜底：入队失败不再静默继续，任务落 FAILED 终态，用户可见可重试
            await self.repo.update_task(
                task_id,
                {"status": "FAILED", "error_message": f"任务中心注册失败: {e}"},
            )
            task.status = "FAILED"

        return DomainTaskDTO(
            id=task.id,
            file_name=task.file_name,
            domain_label=domain.name,
            domain_code=domain.code,
            status=task.status,
            uploaded_at=utc_isoformat(task.created_at),
            ai_confidence=None,
            reviewer=None,
            committed_at=None,
            document_type=document_type,
            report_type_code=report_type_code,
        )

    async def _etl_parse_stage(self, task_id: str, task, service, context, domain_code: str | None) -> tuple[list[dict], dict]:
        """阶段1: 解析文档 (PARSING) — 解析/切分/分类/预提取，返回 (paragraphs, form_data)"""
        # ========== 阶段1: 解析文档 (PARSING) ==========
        await context.set_progress(10.0, "正在解析文档...")
        await context.set_message("正在解析文档...")
        logger.info(f"ETL 流水线开始解析文档: {task_id}")

        # 更新任务状态为解析中
        await service.repo.update_task(task_id, {"status": "PARSING"})

        # 获取文件路径
        file_path = task.storage_path
        if not file_path:
            raise ValueError(f"任务 {task_id} 没有存储路径")

        # 解析文档为 Markdown 和 HTML
        # [pisuan-custom] 走 documents.service.parse 标准入口（唯一业务解析入口，
        # 负责解析系统默认 OCR 引擎与构造参数）；0.7 线的 ocr_service.parse_document /
        # unified.parse_source_to_markdown 在上游 0.8 已不存在。
        import tempfile

        from pisuan.modules.documents.service import parse as parse_document
        from pisuan.modules.domain_factory.document_text import markdown_to_html

        parse_params = {"image_proxy_route": "domain_factory"}

        async def _parse_to_markdown(path: str) -> str:
            with tempfile.TemporaryDirectory(prefix="etl-parse-") as directory:
                result = await parse_document(path, Path(directory) / "parsed", parse_params)
                return result.markdown_path.read_text(encoding="utf-8")

        try:
            raw_markdown = await _parse_to_markdown(file_path)
        except Exception as parse_error:  # noqa: BLE001
            # [pisuan-custom] bug-355 守卫：docx 病态文件诊断 + 悬空关系项修复重试（恰一次）
            from pisuan.modules.domain_factory.services.docx_guard import guarded_reparse

            raw_markdown = await guarded_reparse(file_path, parse_error, _parse_to_markdown)
        raw_html = None  # HTML 格式，表格以 HTML 保存
        try:
            raw_html = markdown_to_html(raw_markdown)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Markdown 转 HTML 失败，ETL 将回退 Markdown 表格: {e}")
        logger.info(f"文档解析完成，Markdown: {len(raw_markdown)} 字符, HTML: {len(raw_html or '')} 字符")

        # 按章节和段落切分文档（传入 HTML 内容用于存储完整表格）
        paragraphs = self._parse_markdown_to_paragraphs(raw_markdown, html_content=raw_html)
        if not paragraphs:
            raise ValueError(f"解析产物为空（0 段落）: {file_path}——文件可能为空壳或解析退化，请检查文件")
        if len(raw_markdown) < 1000:
            logger.warning(f"解析产物疑似退化（Markdown 仅 {len(raw_markdown)} 字符）: {file_path}")
        logger.info(f"文档切分完成，共 {len(paragraphs)} 个段落")

        # 段落分类 (CLASSIFY)：分为 heading/table/figure/formula/legal_reference + prose 散文回退（spec-W1 收敛）
        self.classify_paragraphs(paragraphs)
        classify_stats = {}
        for p in paragraphs:
            ct = p.get("classify_type", "narrative")
            classify_stats[ct] = classify_stats.get(ct, 0) + 1
        logger.info(f"段落分类完成: {classify_stats}")

        # parent_title 回填：用 section_path → title 映射补全
        title_map = {}
        for p in paragraphs:
            if p.get("is_title") and p.get("section_path"):
                key = tuple(str(s) for s in p["section_path"])
                if key not in title_map:
                    title_map[key] = p.get("title", "")
        for p in paragraphs:
            sp = p.get("section_path", [])
            if len(sp) > 1:
                parent_key = tuple(str(s) for s in sp[:-1])
                mapped = title_map.get(parent_key)
                if mapped:
                    p["parent_title"] = mapped

        # 法律引用提取 (LEGAL_EXTRACT)：从 legal_reference 段落提取结构化引用
        legal_refs = self.extract_legal_references(paragraphs)
        if legal_refs:
            logger.info(f"法律引用提取完成（场景A）: {len(legal_refs)} 条")
            # 附加到段落 template 中
            for p in paragraphs:
                if p.get("classify_type") == "legal_reference":
                    para_refs = [r for r in legal_refs if r.get("source_para_id") == p.get("id")]
                    if para_refs:
                        tmpl = p.get("template") or {}
                        tmpl["legal_references"] = para_refs
                        p["template"] = tmpl

        # 正文标准引用提取（场景B）：从含标准编号的正文段落用 LLM 提取
        try:
            body_refs = await self.extract_legal_references_from_text(paragraphs)
            if body_refs:
                logger.info(f"正文标准引用提取完成（场景B）: {len(body_refs)} 条")
                # 附加到对应段落
                for ref in body_refs:
                    pid = ref.get("source_para_id")
                    if pid:
                        p = next((x for x in paragraphs if x.get("id") == pid), None)
                        if p:
                            tmpl = p.get("template") or {}
                            refs_list = tmpl.get("legal_references", [])
                            refs_list.append(ref)
                            tmpl["legal_references"] = refs_list
                            p["template"] = tmpl
        except Exception as body_legal_err:
            logger.warning(f"正文标准引用提取失败（不阻断）: {body_legal_err}")

        # 模板匹配：对标题段落进行模板匹配，附加 template_id / semantic_routing
        try:
            matcher = await service._get_template_matcher(domain_code or GENERAL_DOMAIN_CODE)
            if matcher:
                matched_count = 0
                for para in paragraphs:
                    title = para.get("title", "")
                    is_title = para.get("is_title", False)
                    if not is_title or not title:
                        continue

                    match_result = matcher.match(title, context={"domain": domain_code or GENERAL_DOMAIN_CODE})
                    if match_result.matched:
                        para["template_match"] = {
                            "template_id": match_result.template_id,
                            "slots": match_result.slots,
                            "confidence": match_result.confidence,
                            "routing": match_result.routing,
                            "template_name": match_result.template_name,
                        }
                        matched_count += 1

                if matched_count > 0:
                    logger.info(f"模板匹配完成: {matched_count}/{len(paragraphs)} 个段落匹配到模板")
                    # 更新学习模板的 match_count
                    await service._increment_learned_template_match_counts(paragraphs)
        except Exception as tpl_err:
            logger.warning(f"模板匹配失败（不阻断 ETL）: {tpl_err}")

        # 公式提取：对 formula 类型段落提取公式结构+变量映射
        formula_count = self._extract_formulas(paragraphs)
        if formula_count > 0:
            logger.info(f"公式提取完成: {formula_count} 个公式")

        # 图片多模态提取：对 figure 类型段落调用 VLM 分析
        try:
            figure_count = await self._extract_figures(paragraphs)
            if figure_count > 0:
                logger.info(f"图片多模态提取完成: {figure_count} 张图片")
        except Exception as fig_err:
            logger.warning(f"图片多模态提取失败（不阻断）: {fig_err}")

        # 章节提取与泛化共用的领域上下文由调用方解析后传入（domain_code）
        form_data = {}

        # 分章节提取：按章节分组对 parameter/narrative 段落做局部变量提取
        try:
            chapter_extracts = await self.extract_by_chapter(paragraphs, domain_code=domain_code)
            if chapter_extracts:
                logger.info(f"分章节提取完成: {len(chapter_extracts)} 个章节")
                # 合并到 base_info
                for _ch, _vars in chapter_extracts.items():
                    form_data.update(_vars)
        except Exception as ch_err:
            logger.warning(f"分章节提取失败（不阻断）: {ch_err}")

        # 表格 Schema 提取：对 table 类型段落提取列定义模板
        table_schema_count = self._extract_table_schemas(paragraphs)
        if table_schema_count > 0:
            logger.info(f"表格 Schema 提取完成: {table_schema_count} 张表格")

        # 生成结构化块（包含段落和表格）
        # 如果有 HTML 内容，优先使用 HTML 格式保存表格
        structured_blocks = self._extract_structured_blocks(raw_markdown, paragraphs, html_content=raw_html)

        # 保存解析结果
        await service.repo.update_task(
            task_id,
            {
                "raw_markdown": raw_markdown,
                "raw_html": raw_html,
                "source_paragraphs": paragraphs,
                "structured_blocks": structured_blocks,
            },
        )

        await context.set_progress(25.0, "文档解析完成，正在提取信息...")
        await context.set_message("文档解析完成，正在泛化...")
        return paragraphs, form_data

    async def _etl_resume_stage(self, task_id: str, task, service, context) -> tuple[list[dict], dict]:
        """P0-3 断点续跑：FAILED 任务（熔断时已保存段落）跳过解析/分类，载入已保存段落只补泛化失败段

        form_data 从 task.base_info 起步，保留上一轮章节提取与 slot 收集结果，
        避免续跑后 base_info 回退。
        """
        paragraphs = list(task.source_paragraphs or [])
        form_data = dict(task.base_info or {})
        await context.set_progress(25.0, "断点续跑：跳过解析，继续泛化...")
        await context.set_message("断点续跑：继续泛化...")
        logger.info(f"ETL 断点续跑: 载入 {len(paragraphs)} 个已有段落，跳过解析与分类阶段")
        return paragraphs, form_data

    async def _etl_pipeline_async(self, context) -> dict[str, Any]:
        """ETL 流水线异步执行（由任务中心调度）

        流水线阶段：
        1. 解析 (PARSING): 将文档解析为 Markdown，并按章节/段落切分
        2. 提取 (EXTRACTING): 调用 LLM 提取结构化数据
        3. 泛化 (GENERALIZING): 生成槽位模板
        4. 校验 (WAITING_REVIEW): 等待人工审核
        """
        from pisuan.modules.domain_factory.services.domain_factory_service import get_domain_factory_service

        # 从持久 payload 中获取知识工厂任务 ID
        task_id = context.payload.get("task_id")

        if not task_id:
            logger.error("ETL 流水线：未找到任务 ID")
            return {"error": "task_id not found"}

        service = get_domain_factory_service()
        task = await service.repo.get_task_with_domain(task_id)

        if not task:
            logger.error(f"ETL 流水线：任务不存在 {task_id}")
            return {"error": "task not found"}

        try:
            # ========== 阶段1: 解析文档 (PARSING)，或 P0-3 断点续跑 ==========
            # 章节提取/实体映射/slot 映射共用的领域上下文（两条路径均需要）
            domain_for_extract = await service.repo.get_domain_by_id(task.domain_id) if task.domain_id else None
            domain_code = domain_for_extract.code if domain_for_extract else None

            resume = bool(context.payload.get("resume")) and bool(task.source_paragraphs)
            if resume:
                paragraphs, form_data = await self._etl_resume_stage(task_id, task, service, context)
            else:
                paragraphs, form_data = await self._etl_parse_stage(task_id, task, service, context, domain_code)

            # ========== 阶段2: 泛化 (GENERALIZING) ==========
            # 旧的全局 EXTRACT 阶段已废弃：slot 即提取变量，由段落级 GENERALIZE 产出。
            # 保留 variables 用于前端 form_schema 展示，但不再调用 LLM 全局提取
            # （prompt_templates 的加载是旧阶段遗留，已删除）。

            await service.repo.update_task(task_id, {"status": "GENERALIZING"})

            # 获取领域信息用于泛化
            domain = await service.repo.get_domain_by_id(task.domain_id) if task.domain_id else None
            domain_label = domain.name if domain else "通用"

            # 全局模板不再单独生成 LLM 调用——前端从段落级 template 聚合；
            # 空壳 payload 不落库（C-5），template_payload 列留 NULL，读取侧 `or {}` 兜底

            # ========== 段落级泛化（参考源系统 pipeline.py）==========
            # 只对散文三值段落（prose/parameter/narrative）调用 LLM 泛化；断点续跑时仅补「无模板、模板无 generalized、或上一轮兜底」的段落
            step_ledger: dict[str, Any] = {
                "success": 0,
                "fallback": 0,
                "error": {},
                "skipped": 0,
                "attempts": 0,
                "breaker_tripped": False,
                "breaker_position": None,
            }
            try:
                todo_paragraphs = self._select_generalize_todo(paragraphs)
                skipped_count = len(paragraphs) - len(todo_paragraphs)
                logger.info(f"泛化过滤: {len(todo_paragraphs)} 个散文段落待泛化, {skipped_count} 个段落跳过")

                # Phase 4：注入领域实体属性作为 Schema 变量提示，引导泛化优先匹配已有属性
                schema_vars = await self._load_entity_schema_variables(domain_code)
                entity_pool, entity_synonyms = await self._load_entity_variable_pool(domain_code)

                # [pisuan-custom] 并发运行时可配（基础设置页「知识工厂 ETL」）；
                # 钳制到 [1, 32]：0 值会让 Semaphore 永久阻塞
                raw_concurrency = (await domain_factory_llm_opts.get()).get("max_concurrency")
                try:
                    etl_max_concurrency = max(1, min(int(raw_concurrency or 2), 32))
                except (TypeError, ValueError):
                    etl_max_concurrency = 2
                gen_output = await self.generalize_paragraphs(
                    paragraphs=todo_paragraphs,
                    schema_variables=schema_vars,
                    domain_label=domain_label,
                    max_concurrency=etl_max_concurrency,
                    context=context,
                    entity_variable_pool=entity_pool,
                    entity_synonyms=entity_synonyms,
                )
                paragraph_results = gen_output["results"]
                step_ledger.update(gen_output["stats"])

                # 将泛化结果回写到段落中
                # 修复：para["template"] 应该是包含 generalized、slots 等字段的对象，而不是字符串
                generalized_count = 0
                for para in paragraphs:
                    para_id = para.get("id", "")
                    if para_id in paragraph_results:
                        gen_result = paragraph_results[para_id]

                        # 用实体元数据映射插槽的 entity_ref
                        raw_slots = gen_result.get("slots", [])
                        if raw_slots:
                            try:
                                mapped_slots = self._slot_mapper.map_slots(
                                    raw_slots,
                                    paragraph_context=para.get("content", ""),
                                )
                                raw_slots = mapped_slots
                            except Exception as slot_err:
                                logger.debug(f"插槽实体映射失败: {slot_err}")

                        # 为段落匹配关联实体
                        matched_entities = []
                        try:
                            matched_entities = self._entity_matcher.match_paragraph(
                                para.get("parent_title", ""),
                                para.get("content", ""),
                            )
                            matched_entities = [
                                {"id": e.get("id"), "name": e.get("name"), "category": e.get("category")} for e in matched_entities[:3]
                            ]
                        except Exception:
                            pass

                        # 为段落添加泛化字段，前端统一从 para.template 读取
                        generalized_text = gen_result.get("generalized", "")
                        para["template"] = {
                            "generalized": generalized_text,
                            "original": para.get("content", ""),
                            "slots": raw_slots,
                            "metadata": gen_result.get("metadata", {}),
                            "quality_score": self.evaluate_template_quality(generalized_text, raw_slots),
                            "summary": gen_result.get("summary", ""),
                            "key_points": gen_result.get("key_points", []),
                        }
                        if matched_entities:
                            para["matched_entities"] = matched_entities
                        generalized_count += 1

                logger.info(f"段落级泛化完成: 成功 {generalized_count}/{len(todo_paragraphs)} 个散文段落")

                # [pisuan-custom] W3：任务级归属——L1 文档身份词表优先，L2 便车建议仅填 NULL 列。
                # 独立守卫：repo 瞬时异常不得冒泡至外层泛型 except（会误报泛化失败并跳过下方熔断持久化，bug-342）
                try:
                    task_row = await service.repo.get_task(task_id)
                    if task_row is not None:
                        attribution_patch = self._build_attribution_patch(task_row, paragraph_results)
                        if attribution_patch:
                            await service.repo.update_task(task_id, attribution_patch)
                            logger.info(f"任务归属建议落列: {task_id} -> {attribution_patch}")
                except Exception as attr_err:
                    logger.warning(f"任务归属建议落列失败（不影响主流程）: {attr_err}")

                # 熔断（P0-1 / bug-342）：必须在回写之后再持久化，否则已成功模板全部丢失，
                # 断点续跑退化为整卷重跑
                if step_ledger["breaker_tripped"]:
                    await service.repo.update_task(
                        task_id,
                        {
                            "source_paragraphs": paragraphs,
                            "step_stats": step_ledger,
                            "status": "FAILED",
                            "error_message": (
                                f"LLM 服务连续断供（{step_ledger.get('breaker_position')}），已暂停泛化；"
                                f"成功段落已保留，可重试触发断点续跑只补失败段"
                            ),
                        },
                    )
                    logger.error(f"ETL 任务 {task_id} 因 LLM 断供熔断终止: {step_ledger}")
                    return {"error": "provider circuit breaker tripped", "step_stats": step_ledger}
            except Exception as para_error:
                logger.warning(f"段落级泛化失败: {para_error}")

            # 从段落级 slot 值构建 base_info（slot-variable 统一）
            slot_values = {}
            for p in paragraphs:
                tmpl = p.get("template", {})
                if not isinstance(tmpl, dict):
                    continue
                for slot in tmpl.get("slots", []):
                    if not isinstance(slot, dict):
                        continue
                    name = slot.get("name", "")
                    value = slot.get("value")
                    if name and value is not None:
                        slot_values[name] = value
            if slot_values:
                form_data.update(slot_values)
                logger.info(f"从段落 slot 收集到 {len(slot_values)} 个变量值")

            # 计算 AI 置信度（[pisuan-custom] ETL P0-2）
            # ai_confidence 重定义为真实成功率 success/(success+fallback+error)，兜底与失败都计入分母；
            # 旧「结构化覆盖率」口径更名为 coverage_ratio，避免消费方静默变义
            # spec-W1：分母改为散文三值段落（prose/parameter/narrative），结构类不参与泛化
            generalized_paras, total_prose = self.compute_prose_coverage(paragraphs)
            coverage_ratio = int((generalized_paras / max(total_prose, 1)) * 100) if total_prose > 0 else 0
            llm_calls = step_ledger["success"] + step_ledger["fallback"] + sum(step_ledger["error"].values())
            ai_confidence = int(step_ledger["success"] / llm_calls * 100) if llm_calls > 0 else coverage_ratio

            await service.repo.update_task(
                task_id,
                {
                    "base_info": form_data,
                    "ai_confidence": ai_confidence,
                    "coverage_ratio": coverage_ratio,
                    "step_stats": step_ledger,
                },
            )

            # 重新保存带有泛化结果的段落（段落级泛化已完成）
            await service.repo.update_task(
                task_id,
                {
                    "source_paragraphs": paragraphs,
                },
            )

            # 自动映射 slot → entity.property
            try:
                mapped_count = await service._auto_map_slots_to_entity_properties(paragraphs, domain_code=domain_code)
                if mapped_count > 0:
                    logger.info(f"slot→entity.property 自动映射完成: {mapped_count} 个")
                    await service.repo.update_task(task_id, {"source_paragraphs": paragraphs})
            except Exception as e:
                logger.warning(f"slot→entity.property 自动映射失败: {e}")

            # 收集未识别插槽（泛化结果中没有 entity_ref 的插槽）
            unrecognized_slots = self._collect_unrecognized_slots(paragraphs)
            if unrecognized_slots:
                logger.info(f"收集到 {len(unrecognized_slots)} 个未识别插槽")
            await service.repo.update_task(
                task_id,
                {
                    "template_metadata": {
                        "unrecognized_slots": unrecognized_slots,
                        "domain_code": domain_code,
                    },
                },
            )

            await context.set_progress(80.0, "泛化完成，等待人工审核...")
            await context.set_message("泛化完成，等待人工审核...")

            # ========== 阶段4: 校验 (WAITING_REVIEW) ==========
            await service.repo.update_task(
                task_id,
                {
                    "status": "WAITING_REVIEW",
                },
            )

            await context.set_progress(95.0, "请在知识工厂中审核并提交...")
            await context.set_message("请在知识工厂中审核并提交...")

            return {
                "task_id": task_id,
                "status": "WAITING_REVIEW",
                "message": "ETL 流水线执行完成，请在知识工厂中审核并提交入库",
                "extracted_fields": len(form_data) if form_data else 0,
            }

        except asyncio.CancelledError:
            await context.set_message("任务已取消")
            await service.repo.update_task(task_id, {"status": "FAILED", "error_message": "用户取消"})
            raise
        except Exception as e:
            logger.exception(f"ETL 流水线执行失败: {task_id}")
            await service.repo.update_task(task_id, {"status": "FAILED", "error_message": str(e)})
            await context.set_progress(100.0, f"执行失败: {str(e)}")
            return {"error": str(e)}

    def _clean_chapter_title(self, title: str) -> str:
        """清洗章节标题:去双编号、纯编号返回空。"""
        import re

        text = (title or "").strip()
        if not text:
            return ""

        # 纯编号 → 空(如 "2", "3.1")
        if re.fullmatch(r"\d+(?:\.\d+)*", text):
            return ""

        # 双编号去重: "1.1.1 3.1.1 地形地貌" → "3.1.1 地形地貌"
        dual_match = re.match(r"^(\d+(?:\.\d+)*)\s+(\d+(?:\.\d+)*\s+\S.*)$", text)
        if dual_match:
            text = dual_match.group(2).strip()

        return text

    @staticmethod
    def _post_process_paragraphs(paragraphs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """后处理：合并表格上下文 + 子点标题 + 公式块到所属段落。

        三阶段：
        1. 表格合并 — 独立粗体行（表格标题/编号）合并到后续表格段落
        2. 子点合并 — 子点标记行合并到后续内容段落
        3. 公式合并 — 公式表达式 + 变量定义合并为公式块
        """
        import re

        # 独立粗体行模式：整行仅含 **xxx**
        _bold_only = re.compile(r"^\*\*[^*]+\*\*$")
        # 表格编号模式：表N.M 或 表N.M-X（可带粗体、续表等后缀）
        _table_label = re.compile(r"^\**表\s*\d[\d.\-]*(?:[（(][^)）]*[)）])?\**$")

        # 是否为表格上下文行（粗体标题 或 表格编号）
        def _is_table_context(text: str) -> bool:
            return bool(_bold_only.match(text) or _table_label.match(text))

        # 子点标记模式：1）/（1）/① / a）等
        _subpoint = re.compile(
            r"^[（(]?\d+[）)]\s*\S"  # 1）xxx / （1）xxx / (1) xxx
            r"|^[①②③④⑤⑥⑦⑧⑨⑩]\s*\S"  # ① xxx
            r"|^[（(]?[a-z][）)]\s*\S"  # a）xxx
        )
        # 公式表达式模式：含 = 且有数学运算符的短行
        _formula_expr = re.compile(r"=")
        _formula_ops = re.compile(r"[/×÷^*]")

        def _is_formula_line(text: str) -> bool:
            """单行公式表达式，如 P=Ci/Co、v=q/A"""
            t = text.strip()
            if len(t) > 80:
                return False
            if not _formula_expr.search(t):
                return False
            if not _formula_ops.search(t):
                return False
            # 不以句号结尾的短表达式
            return not t.endswith(("。", "，", "；"))

        # 变量定义行模式："式中：X－..." 或 "X―..." 或 "X——..."
        _var_def = re.compile(
            r"^式中[：:]"  # 式中：xxx
            r"|^[A-Za-z][A-Za-z\d]*\s*[－―——]"  # P－xxx / Ci―xxx
        )

        def _is_var_def(text: str) -> bool:
            """变量定义行，如 '式中：P－单因子污染指数' 或 'Ci―浓度值'"""
            t = text.strip()
            if not t:
                return False
            return bool(_var_def.match(t))

        if not paragraphs:
            return paragraphs

        merged = []
        i = 0
        while i < len(paragraphs):
            para = paragraphs[i]
            content = (para.get("content") or "").strip()
            is_title_para = para.get("is_title", False)

            # ---- 阶段 1：表格上下文合并 ----
            if para.get("is_table"):
                ctx_parts = []
                j = len(merged) - 1
                while j >= 0 and len(ctx_parts) < 3:
                    prev = merged[j]
                    prev_content = (prev.get("content") or "").strip()
                    if prev.get("is_title"):
                        break
                    if _is_table_context(prev_content):
                        ctx_parts.insert(0, prev_content)
                        j -= 1
                    else:
                        break
                if ctx_parts:
                    del merged[j + 1 :]
                    para = dict(para)
                    para["table_context"] = [c.strip("*") for c in ctx_parts]

            # ---- 阶段 2：子点标记合并 ----
            elif not is_title_para and _subpoint.match(content) and i + 1 < len(paragraphs):
                next_para = paragraphs[i + 1]
                if not next_para.get("is_title") and not next_para.get("is_table"):
                    next_content = (next_para.get("content") or "").strip()
                    # 不合并另一个子点标记
                    if not _subpoint.match(next_content):
                        para = dict(para)
                        para["content"] = content + "\n" + next_content
                        para["word_count"] = len(para["content"])
                        para["char_count"] = len(para["content"])
                        para["subpoint_merged"] = True
                        i += 1  # 跳过被合并的下一段

            # ---- 阶段 3：公式块合并 ----
            # 公式引导句（以"为："或"如下："结尾），后续为公式表达式+变量定义
            if not is_title_para and not para.get("is_table") and not para.get("subpoint_merged"):
                _formula_lead = re.search(r"(?:计算|估算|预测|评价).*?(?:公式|模式|方法|如下).*?[：:]\s*$", content)
                if _formula_lead and i + 1 < len(paragraphs):
                    next_para = paragraphs[i + 1]
                    next_content = (next_para.get("content") or "").strip()
                    if not next_para.get("is_title") and not next_para.get("is_table"):
                        # 检查下一段是否为公式表达式
                        if _is_formula_line(next_content):
                            # 收集：引导句 + 公式表达式 + 变量定义行
                            formula_parts = [content, next_content]
                            i += 1  # 跳过公式表达式
                            # 继续收集后续的变量定义行
                            while i + 1 < len(paragraphs):
                                look = paragraphs[i + 1]
                                look_content = (look.get("content") or "").strip()
                                if look.get("is_title") or look.get("is_table"):
                                    break
                                # 变量定义行："式中：..." 或 "X－..." 或 "X―..."
                                if _is_var_def(look_content):
                                    formula_parts.append(look_content)
                                    i += 1
                                else:
                                    break
                            if len(formula_parts) >= 2:
                                para = dict(para)
                                para["content"] = "\n".join(formula_parts)
                                para["word_count"] = len(para["content"])
                                para["char_count"] = len(para["content"])
                                para["classify_type"] = "formula"
                                para["formula_merged"] = True

            merged.append(para)
            i += 1

        return merged

    def _parse_markdown_to_paragraphs(self, markdown: str, html_content: str | None = None) -> list[dict[str, Any]]:
        """将 Markdown 文本解析为段落列表，按章节组织

        参考源系统的逻辑：
        - 表格存储为完整的 HTML 内容，而非分行存储
        - 使用 html_content 中的表格 HTML 替代 Markdown 表格行

        Args:
            markdown: Markdown 格式的文档内容
            html_content: HTML 格式的文档内容（表格以 HTML 保存）

        返回格式：
        [
            {
                "id": "p1",
                "title": "第一章 总论",      # 章节/小节标题
                "content": "",              # 段落内容（标题时为空）
                "is_title": true,           # 是否为标题
                "level": 1,                # 标题层级
                "section_path": ["1"],      # 章节路径，如 ["1", "1.1", "1.1.1", "1.1.1.1"]
                "section_code": "SEC_1",    # 章节代码
                "word_count": 120,          # 字数
                "char_count": 200,          # 字符数
            },
            ...
        ]
        """
        import re

        paragraphs = []
        lines = markdown.split("\n")

        # 预提取 HTML 表格，建立 Markdown 表格位置到 HTML 的映射
        html_tables = self._extract_tables_from_html(html_content) if html_content else []
        html_table_index = 0  # 当前使用的 HTML 表格索引
        md_table_count = 0  # Markdown 中遇到的表格数量

        # 章节路径栈 - 维护当前章节层级路径
        section_path_stack: list[str] = []  # ["1", "1.1", "1.1.1", "1.1.1.1"]
        paragraph_counter = 0
        # 当前章节完整标题（编号+名称），正文段落继承它作为 title
        current_section_title = ""

        # 标题层级模式
        heading_patterns = [
            (re.compile(r"^#\s+(.+)$"), 1),  # 一级标题 # 标题
            (re.compile(r"^##\s+(.+)$"), 2),  # 二级标题 ## 标题
            (re.compile(r"^###\s+(.+)$"), 3),  # 三级标题 ### 标题
            (re.compile(r"^####\s+(.+)$"), 4),  # 四级标题 #### 标题
            (re.compile(r"^#####\s+(.+)$"), 5),  # 五级标题 ##### 标题
        ]

        # 数字标题模式（匹配 "1. xxx" 或 "1.1 xxx" 等）
        numbered_pattern = re.compile(r"^(\d+(?:\.\d+)*)\s+(.+)$")
        # 编号紧贴标题文本变体（上游转换器常见「1.1评价目的」）：
        # 仅用于已确认的 markdown 标题内提取编号（# 前缀已担保标题身份），
        # 裸文本路径不放宽，避免「2024年…」式正文行被误判为标题
        numbered_tight_pattern = re.compile(r"^(\d+(?:\.\d+)*)\s*([^\d\s.].*)$")

        # 中文章节目录模式
        chapter_pattern = re.compile(r"^第([一二三四五六七八九十百千万\d]+)章\s*(.*)$")

        # 判断是否为表格行的函数
        def is_table_line(text: str) -> bool:
            if not text.startswith("|") or not text.endswith("|"):
                return False
            # 检查是否为分隔符行
            inner = text.strip("|").strip()
            cells = [c.strip() for c in inner.split("|") if c.strip()]
            if cells and all(re.match(r"^[:\-]+\.?[:\-]*$", c) for c in cells):
                return False
            return True

        # 判断是否为标题行
        def is_heading_line(text: str) -> bool:
            # Markdown 标题
            for pattern, _ in heading_patterns:
                if pattern.match(text):
                    return True
            # 数字标题
            if numbered_pattern.match(text):
                return True
            # 中文章节
            if chapter_pattern.match(text):
                return True
            return False

        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()

            if not stripped:
                i += 1
                continue

            paragraph_counter += 1
            para_id = f"p{paragraph_counter}"

            # 检查是否为标题
            is_title = False
            level = 0
            title_text = ""
            num_part = ""

            # 首先尝试 Markdown 标题格式 (# ## ###)
            for pattern, lvl in heading_patterns:
                match = pattern.match(stripped)
                if match:
                    is_title = True
                    level = lvl
                    title_text = match.group(1).strip()
                    # 去掉上游转换器生成的层级编号前缀
                    # 格式如 "1 3 区域..." 或 "1.1 3.1 自然环境..."
                    # 第一个编号是层级序号（冗余），第二个是原文编号（保留）
                    dual_num_match = re.match(r"^(\d+(?:\.\d+)*)\s+(\d+(?:\.\d+)*\s+\S.*)$", title_text)
                    if dual_num_match:
                        title_text = dual_num_match.group(2).strip()
                    # 从标题文本中提取章节编号（无空格变体仅在 # 标题内放宽）
                    num_match = numbered_pattern.match(title_text) or numbered_tight_pattern.match(title_text)
                    if num_match:
                        num_part = num_match.group(1)
                        # 清洗 title_text 去掉编号前缀，避免 current_section_title 拼接时编号重复
                        # 例如 "3.1.1 地形地貌" → "地形地貌"
                        title_text = num_match.group(2).strip()
                    break

            # 如果不是 Markdown 标题，尝试数字标题格式 (1. xxx 或 1.1 xxx)
            if not is_title:
                num_match = numbered_pattern.match(stripped)
                if num_match:
                    num_part = num_match.group(1)
                    potential_title = num_match.group(2).strip()
                    # 判断是否为标题（标题通常较短，内容详细）
                    if len(potential_title) < 50 and not potential_title.endswith("。"):
                        is_title = True
                        title_text = self._clean_chapter_title(potential_title)
                        if not title_text:
                            is_title = False  # 清洗后为空(纯编号),不算标题
                        # 计算层级
                        dots = num_part.count(".")
                        level = dots + 1

            # 如果也不是数字标题，尝试中文章节目录模式
            if not is_title:
                ch_match = chapter_pattern.match(stripped)
                if ch_match:
                    is_title = True
                    level = 1
                    chapter_num = ch_match.group(1)
                    title_text = ch_match.group(2).strip() if ch_match.group(2) else stripped
                    num_part = self._chinese_to_arabic(chapter_num)
                    if num_part == chapter_num:
                        direct_match = re.match(r"^第(\d+)章", stripped)
                        if direct_match:
                            num_part = direct_match.group(1)
                        else:
                            num_part = str(len([p for p in paragraphs if p.get("level", 0) == 1]) + 1)

            if is_title:
                # 计算章节路径
                if num_part:
                    num_dots = num_part.split(".")
                    # 编号自证：路径取编号前缀序列（每段为完整编号，如
                    # "1.2.2" → ["1","1.2","1.2.2"]，cap 4 级）。旧实现按层级与
                    # 路径栈拼接，跳级时补 "1" 占位产生幽灵路径元素
                    # （["1","1","1.1.1"] → 章节导航幽灵「1」节点），栈残段与
                    # 新编号混血导致父子编号断裂（如 ["1","1.2","1.4.2"]）
                    level = min(len(num_dots), 4)
                    section_path_stack = [".".join(num_dots[: i + 1]) for i in range(level)]
                else:
                    if level == 1:
                        section_path_stack = [str(len([p for p in paragraphs if p.get("level", 0) == 1]) + 1)]
                    elif level == 2:
                        if len(section_path_stack) >= 1:
                            pass
                        else:
                            section_path_stack = ["1"]
                        if len(section_path_stack) >= 2:
                            pass
                        else:
                            section_path_stack.append("1")
                        section_path_stack = section_path_stack[:2]
                    else:
                        section_path_stack = section_path_stack[:level] if section_path_stack else ["1"]

                section_code = f"SEC_{'_'.join(section_path_stack)}"

                # 记录当前 heading 的完整标题（编号+名称），供后续正文段落继承。
                # 正文段落 title 原为空，导致模板回流 chapter 标识退化为 section_path 乱码拼接、
                # 大纲分组 fallback 到"未分类"、LLM 章节归一化退化到"总则"。
                current_section_title = f"{num_part} {title_text}".strip() if num_part else title_text

                paragraphs.append(
                    {
                        "id": para_id,
                        "title": title_text,
                        "content": "",
                        "is_title": True,
                        "level": level,
                        "section_path": section_path_stack.copy(),
                        "section_code": section_code,
                        "word_count": len(title_text),
                        "char_count": len(title_text),
                        "parent_title": section_path_stack[0] if section_path_stack else "",
                        "source": "heading",
                    }
                )
                i += 1
            elif is_table_line(stripped):
                # 表格行：收集连续的 Markdown 表格行，跳过分隔符行（|---|...|），然后用 HTML 表格替代
                table_lines = []
                while i < len(lines):
                    line_text = lines[i].strip()
                    if is_table_line(line_text):
                        table_lines.append(line_text)
                        i += 1
                    elif line_text.startswith("|") and line_text.endswith("|"):
                        # 表格分隔符行（如 |---|:---|），属于表格但不收集内容
                        i += 1
                    else:
                        break

                has_html = html_table_index < len(html_tables)
                if has_html and len(table_lines) >= 1:
                    # 使用对应的 HTML 表格（单行或多行，只要有 HTML 就信任匹配）
                    html_table = html_tables[html_table_index]
                    html_table_index += 1
                    md_table_count += 1

                    paragraphs.append(
                        {
                            "id": para_id,
                            "title": current_section_title,
                            "content": html_table,  # 存储完整 HTML 表格
                            "is_title": False,
                            "level": 0,
                            "section_path": section_path_stack.copy() if section_path_stack else [],
                            "section_code": f"SEC_{'_'.join(section_path_stack)}" if section_path_stack else "",
                            "word_count": len(html_table),
                            "char_count": len(html_table),
                            "parent_title": section_path_stack[0] if section_path_stack else "",
                            "source": "table",
                            "is_table": True,
                            "table_format": "html",
                        }
                    )
                elif len(table_lines) == 1:
                    # 单行表格作为普通段落
                    paragraphs.append(
                        {
                            "id": para_id,
                            "title": current_section_title,
                            "content": table_lines[0],
                            "is_title": False,
                            "level": 0,
                            "section_path": section_path_stack.copy() if section_path_stack else [],
                            "section_code": f"SEC_{'_'.join(section_path_stack)}" if section_path_stack else "",
                            "word_count": len(table_lines[0]),
                            "char_count": len(table_lines[0]),
                            "parent_title": section_path_stack[0] if section_path_stack else "",
                            "source": "paragraph",
                            "is_table": False,
                        }
                    )
                    i += 1
                else:
                    # 回退：合并 Markdown 表格行
                    content = "\n".join(table_lines)
                    paragraphs.append(
                        {
                            "id": para_id,
                            "title": current_section_title,
                            "content": content,
                            "is_title": False,
                            "level": 0,
                            "section_path": section_path_stack.copy() if section_path_stack else [],
                            "section_code": f"SEC_{'_'.join(section_path_stack)}" if section_path_stack else "",
                            "word_count": len(content),
                            "char_count": len(content),
                            "parent_title": section_path_stack[0] if section_path_stack else "",
                            "source": "table",
                            "is_table": True,
                            "table_format": "markdown",
                        }
                    )
            else:
                # 普通段落
                paragraphs.append(
                    {
                        "id": para_id,
                        "title": current_section_title,
                        "content": stripped,
                        "is_title": False,
                        "level": 0,
                        "section_path": section_path_stack.copy() if section_path_stack else [],
                        "section_code": f"SEC_{'_'.join(section_path_stack)}" if section_path_stack else "",
                        "word_count": len(stripped),
                        "char_count": len(stripped),
                        "parent_title": section_path_stack[0] if section_path_stack else "",
                        "source": "paragraph",
                        "is_table": False,
                    }
                )
                i += 1

        # 后处理：合并表格上下文 + 子点标题
        paragraphs = self._post_process_paragraphs(paragraphs)

        title_count = sum(1 for p in paragraphs if p.get("is_title"))
        table_count = sum(1 for p in paragraphs if p.get("is_table"))
        logger.info(f"段落解析完成: {len(paragraphs)} 个段落, {title_count} 个标题, {table_count} 个表格")
        return paragraphs

    def _chinese_to_arabic(self, cn_num: str) -> str:
        """中文数字 → 阿拉伯数字（正规进位解析：十一→11、二十三→23、一百零三→103）。

        纯数字字符序列（无十百千万亿单位）走逐字映射拼接，保留位序写法与前导零
        （一二三→123、零八一→081）；含非中文数字字符或无法解析时原样返回（调用方有位置编号兜底）。
        """
        digits = {
            "零": 0,
            "〇": 0,
            "一": 1,
            "二": 2,
            "两": 2,
            "三": 3,
            "四": 4,
            "五": 5,
            "六": 6,
            "七": 7,
            "八": 8,
            "九": 9,
        }
        units = {"十": 10, "百": 100, "千": 1000}
        if not cn_num:
            return cn_num
        # 纯数字序列逐字映射拼接；「两」不含于位序集，维持进位路径旧行为
        if all(ch in "零〇一二三四五六七八九" for ch in cn_num):
            return "".join(str(digits[ch]) for ch in cn_num)
        total = 0  # 万段以上累计
        section = 0  # 当前万段累计
        number = 0  # 待乘单位的悬挂数字
        parsed = False
        for ch in cn_num:
            if ch in digits:
                number = digits[ch]
                parsed = True
            elif ch in units:
                section += (number if number else 1) * units[ch]
                number = 0
                parsed = True
            elif ch == "万":
                section = (section + number) * 10000
                total += section
                section = 0
                number = 0
                parsed = True
            elif ch == "亿":
                total = (total + section + number) * 100000000
                section = 0
                number = 0
                parsed = True
            else:
                return cn_num
        if not parsed:
            return cn_num
        return str(total + section + number)

    GENERALIZE_PROSE_BUDGET: ClassVar[int] = 4000

    def _build_generalize_input(self, text: str, is_table: bool, chapter_hint: str) -> tuple[str, str, bool]:
        """组装泛化输入（C-4 结构化组装，替代 text[:1200]/[:1500] 中间截断）。

        - 表格段落整块传递、永不切碎（「表格整块不切碎」裁定），不设预算；
        - prose 段落超预算时按块（句号/分号/换行边界）丢尾，保留头部（环评语义密度前置），
          无块边界时保留整段头部（硬切）；
        - 章节路径非空时前置标题行。
        Returns: (带前缀的 prompt 输入, 不带前缀正文（供 LLM 失败兜底路径）, 是否发生丢尾)
        """
        if is_table:
            return text, text, False
        truncated = False
        if len(text) > self.GENERALIZE_PROSE_BUDGET:
            head = text[: self.GENERALIZE_PROSE_BUDGET]
            cut = max(head.rfind("。"), head.rfind("；"), head.rfind("\n"))
            body = head[: cut + 1] if cut > 0 else head
            truncated = True
        else:
            body = text
        prefix = f"【章节】{chapter_hint}\n" if chapter_hint else ""
        return prefix + body, body, truncated

    def _compute_section_path(self, level: int, title: str, num_part: str | None = None) -> list[str]:
        """计算章节路径（已废弃，保持向后兼容）"""
        if num_part:
            return num_part.split(".")
        return []

    def _generate_section_code(self, title: str, section_path: list[str]) -> str:
        """生成章节代码（已废弃，保持向后兼容）"""
        if section_path:
            path_str = "_".join(section_path)
            return f"SEC_{path_str}".upper()
        return f"SEC_{hash(title) % 100000:05d}"

    # ========== 段落分类 (CLASSIFY) ==========

    LEGAL_PATTERNS: ClassVar[list[str]] = [
        r"《[^》]+》\s*[（(]\s*[A-Z]{1,3}\s*[\d\-]+",
        r"国务院令第\d+号",
        r"[环发改工信环办][发办审能源环评]*〔\d{4}〕\d+号",
        r"《中华人民共和国.+法》",
        r"《.+条例》",
        r"《.+规定》",
        r"(?:GB|HJ|MT|AQ|TB|DL|SL|DZ|CJJ|JGJ|YS|EJ)/?[T/TZ]?[\s\-]*\d+(?:[.\-]\d+)*[-—]\d+",
        r"《.+标准》",
        r"《.+规范》",
        r"《.+导则》",
        r"《.+办法》",
    ]

    # 参数型判定：量纲单位模式
    _UNIT_PATTERNS: ClassVar[list[str]] = [
        r"\d+(?:\.\d+)?\s*(?:mg/[mNL³]|μg/[mNL³]|g/[mNL³]|kg|t|吨|m[²³]|km[²³]|hm²|亩|公顷|万?m[²³]|",
        r"mg/m³|μg/m³|g/m³|mg/L|μg/L|g/L|mg/Nm³|",
        r"dB|dB\(A\)|",
        r"m[³]/[hd]|万m[³]/[da]|t/d|t/a|万t/a|",
        r"MW|kW|kV|kPa|MPa|Pa|",
        r"mm|cm|m|km|",
        r"%|‰|ppm|",
        r"℃|°C|",
        r"万元|亿元|元|",
        r"hm²|km²|亩",
        r")",
    ]
    _UNIT_RE: ClassVar[str] = (
        r"\d+(?:\.\d+)?\s*(?:mg/[mNL³3]|μg/[mNL³3]|g/[mNL³3]|kg|t|吨|m[²23]|km[²23]|hm2|亩|公顷|mg/L|μg/L|g/L|mg/Nm3|dB|dB\([A]\)|m3/[dha]|t/[da]|MW|kW|kV|kPa|MPa|Pa|mm|cm|km|%|‰|ppm|℃|°C|万元|亿元|元|hm2)"
    )

    # [pisuan-custom] spec-W1 分类器收敛：散文三值（prose 现值；parameter/narrative 为 legacy 兼容读）
    _PROSE_TYPES: ClassVar[tuple[str, ...]] = ("prose", "parameter", "narrative")
    # [pisuan-custom] spec-W1 P1-1a 闭式槽位类型词表（prompt 枚举与 GeneralizedSlot 结构化 schema 已对齐）
    VALID_SLOT_TYPES: ClassVar[tuple[str, ...]] = ("parameter", "enum", "descriptive", "reference")

    @staticmethod
    def _select_generalize_todo(paragraphs: list[dict]) -> list[dict]:
        """选出待泛化的散文段落：无模板、模板无 generalized、或上一轮兜底的段落。

        「模板存在但 generalized 为空」是上一轮泛化失败的落库形态，必须纳入重试，
        否则断点续跑会漏掉协议漂移时代留下的空模板段落。
        """
        return [
            p
            for p in paragraphs
            if p.get("classify_type") in DomainFactoryService._PROSE_TYPES
            and (
                not isinstance(p.get("template"), dict)
                or not (p["template"].get("generalized") or "").strip()
                or p["template"].get("metadata", {}).get("fallback")
            )
        ]

    # [pisuan-custom] spec-W1 P1-1a：结构化输出支持探测缓存（model_name -> bool；False=已降级 prompt 通道）
    _structured_support: ClassVar[dict[str, bool]] = {}

    # 参数型判定：slot 名称模式（可复用参数）
    _SLOT_PATTERNS: ClassVar[list[str]] = [
        r"(?:面积|距离|长度|宽度|深度|高度|厚度|坡度|浓度|排放量|排放浓度|产能|产量|储量|水量|流量"
        r"|人口|户数|投资|总投资|预算|费用|温度|湿度|风速|降水量|水位|标高|标段|占地"
        r"|面积|规模|容量|负荷|效率|利用率|达标率|合格率|回收率|去除率|处理率)",
    ]

    # 表格子类型关键词
    _TABLE_SUBTYPE_KEYWORDS: ClassVar[dict[str, list[str]]] = {
        "monitoring": ["监测", "实测", "检测结果", "采样", "现状监测", "验收监测"],
        "compliance": ["达标", "排放标准", "标准限值", "比较", "对比分析", "达标分析"],
        "standard_limit": ["标准值", "限值", "标准限值", "排放限值", "质量标准", "控制标准"],
    }

    def classify_paragraphs(self, paragraphs: list[dict]) -> list[dict]:
        """段落分类（CLASSIFY 阶段）：分为 heading/table/figure/formula/legal_reference +
        prose 散文回退（spec-W1 收敛，原 parameter/narrative 双轨合并；参数信号降级为 classify_tags），并附加子类型标签

        [pisuan-custom] P0-4 停机 list 分类：解析层逐行切段使多行列表规则永不触发，恒为 0 产出且无消费者；
        行内枚举（如"（1）（2）"）由泛化阶段正常吸收。"""
        import re as _re

        for para in paragraphs:
            content = para.get("content", "").strip()
            title = para.get("title", "")
            tags = []

            # 后处理已标记类型（公式合并等），跳过重新分类
            if para.get("classify_type"):
                para["classify_tags"] = tags
                continue

            # 1. 标题型
            if para.get("is_title"):
                para["classify_type"] = "heading"
                para["classify_tags"] = tags
                continue

            # 2. 表格型
            if para.get("is_table"):
                para["classify_type"] = "table"
                tags.append(self._match_table_subtype(content, title))
                para["classify_tags"] = [t for t in tags if t]
                continue

            # 3. 图片/示意图型
            if self._is_figure(content):
                para["classify_type"] = "figure"
                para["classify_tags"] = tags
                continue

            # 4. 公式/计算模型型
            if self._is_formula(content, title):
                para["classify_type"] = "formula"
                para["classify_tags"] = tags
                continue

            # 5. 标准引用型
            if self._is_legal_reference(content):
                para["classify_type"] = "legal_reference"
                tags.append(self._match_legal_subtype(content))
                para["classify_tags"] = [t for t in tags if t]
                continue

            # 6. 散文回退（spec-W1 收敛：原 parameter/narrative 合并；参数信号降级为标签）
            para["classify_type"] = "prose"
            has_numeric = bool(_re.search(r"\d+(?:\.\d+)?", content))
            if has_numeric and len(content) < 500:
                has_unit = bool(_re.search(self._UNIT_RE, content, _re.IGNORECASE))
                has_slot_name = any(_re.search(p, content) for p in self._SLOT_PATTERNS)
                if has_unit:
                    tags.append("measurable")
                if has_slot_name:
                    tags.append("reusable")
                if not has_unit and not has_slot_name:
                    tags.append("descriptive")
            para["classify_tags"] = tags

        # [pisuan-custom] W3 L1：归属信号并列键（不进 classify_tags，W1 语义零变动）
        for para in paragraphs:
            text_all = f"{para.get('title', '')} {para.get('content', '')}"
            region_sig = extract_region_signal(text_all)
            para["region_signals"] = [region_sig] if region_sig else []
            fact_sig = extract_fact_signal(text_all)
            para["fact_signals"] = [fact_sig] if fact_sig else []

        return paragraphs

    @staticmethod
    def compute_prose_coverage(paragraphs: list[dict]) -> tuple[int, int]:
        """覆盖率口径（spec-W1 修订 2026-10-06）：分母 = 散文三值段落（prose/parameter/narrative）；
        结构类与未分类段不参与泛化不计入。Returns: (generalized_paras, total_prose)"""
        prose = [p for p in paragraphs if p.get("classify_type") in DomainFactoryService._PROSE_TYPES]
        generalized = [p for p in prose if isinstance(p.get("template"), dict) and p["template"].get("generalized")]
        return len(generalized), len(prose)

    def _match_table_subtype(self, content: str, title: str) -> str:
        text = f"{title} {content}".lower()
        for subtype, keywords in self._TABLE_SUBTYPE_KEYWORDS.items():
            for kw in keywords:
                if kw in text:
                    return subtype
        return "key_value"

    def _match_legal_subtype(self, content: str) -> str:
        import re as _re

        if _re.search(r"《中华人民共和国.+法》", content):
            return "law"
        if "条例" in content:
            return "admin_regulation"
        if _re.search(r"(?:GB|HJ|MT|AQ|TB|DL|SL|DZ)/?[T]?[\s\-]*\d+", content):
            return "technical_standard"
        if "规定" in content or "办法" in content:
            return "ministry_rule"
        return "general"

    def _is_figure(self, content: str) -> bool:
        import re as _re

        if not content:
            return False
        if _re.match(r"^!\[.*?\]\(.*?\)$", content):
            return True
        if "<!--image-->" in content or "<img " in content:
            return True
        return False

    def _is_formula(self, content: str, title: str = "") -> bool:
        import re as _re

        if _re.search(r"\$[^$]+\$", content):
            return True
        if _re.search(r"\$\$.+?\$\$", content, _re.DOTALL):
            return True
        # 长段散文里的水化学类型（如 Cl·SO4-Na）和行内 K=、PH= 不是公式块；
        # 中间点号不能单独作为公式信号，且长段落一律不按公式处理。
        if "=" in content and _re.search(r"[×÷∑∫√π]", content) and len(content) <= 200:
            return True
        # 简单公式表达式: "P=Ci/Co", "v=q/A", "Q=C×V"
        if "=" in content and _re.search(r"[/×÷^*]", content):
            if len(content) < 80 and not content.rstrip().endswith(("。", "，", "；")):
                return True
        formula_title_keywords = ["计算公式", "预测模式", "计算方法", "数学模型"]
        if any(kw in title for kw in formula_title_keywords):
            return True
        return False

    def _is_legal_reference(self, text: str) -> bool:
        import re as _re

        return any(_re.search(p, text) for p in self.LEGAL_PATTERNS)

    def _extract_effective_date(self, text: str) -> str | None:
        """从法律引用文本中提取生效日期"""
        import re as _re

        # 匹配日期格式：2015-01-01, 2015年1月1日, 2015.1.1
        m = _re.search(r"(\d{4})[-年.]\s*(\d{1,2})[-月.]\s*(\d{1,2})", text)
        if m:
            return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        # 仅年份
        m = _re.search(r"(\d{4})\s*年(?:发布|施行|实施)", text)
        if m:
            return f"{m.group(1)}-01-01"
        return None

    # ========== 公式提取 ==========

    # 常见物理量符号映射
    SYMBOL_MAP: ClassVar[dict[str, dict]] = {
        "C": {"name": "地面浓度", "unit": "mg/m³"},
        "Q": {"name": "源强", "unit": "mg/s"},
        "u": {"name": "风速", "unit": "m/s"},
        "H": {"name": "有效排放高度", "unit": "m"},
        "LA": {"name": "A声级", "unit": "dB"},
        "Leq": {"name": "等效声级", "unit": "dB"},
        "Pi": {"name": "排气速率", "unit": "m³/s"},
        "Ci": {"name": "污染物浓度", "unit": "mg/m³"},
        "V": {"name": "体积", "unit": "m³"},
        "S": {"name": "面积", "unit": "m²"},
        "L": {"name": "距离/长度", "unit": "m"},
        "W": {"name": "产能/产量", "unit": "Mt/a"},
        "T": {"name": "温度", "unit": "℃"},
        "P": {"name": "压力", "unit": "Pa"},
        "q": {"name": "流量", "unit": "m³/d"},
    }

    def _extract_formula_symbols(self, content: str) -> list[str]:
        """从公式文本中提取变量符号"""
        import re as _re

        # LaTeX: 提取 \command{...} 外的单字母/已知多字母变量
        symbols = []
        seen = set()
        # 匹配常见 LaTeX 格式的变量
        for m in _re.finditer(r"([A-Za-z]{1,3})(?![a-z])", content):
            sym = m.group(1)
            if sym in (
                "frac",
                "exp",
                "log",
                "sin",
                "cos",
                "tan",
                "sqrt",
                "sum",
                "int",
                "min",
                "max",
                "the",
                "not",
                "and",
                "for",
            ):
                continue
            if sym not in seen:
                symbols.append(sym)
                seen.add(sym)
        return symbols

    def extract_formula(self, para: dict) -> dict | None:
        """提取公式结构 + 变量映射"""

        content = para.get("content", "")
        if not content:
            return None

        section_path = para.get("section_path", [])
        title = para.get("title", "")

        result = {
            "original": content,
            "format": "latex" if ("$" in content or "59" in content) else "text",
            "variables": [],
            "purpose": self._infer_formula_purpose(title, section_path),
        }

        symbols = self._extract_formula_symbols(content)
        for sym in symbols:
            mapping = self.SYMBOL_MAP.get(sym, {"name": sym, "unit": None})
            entity_ref = self._symbol_to_entity_ref(sym)
            result["variables"].append(
                {
                    "symbol": sym,
                    "name": mapping["name"],
                    "unit": mapping["unit"],
                    "entity_ref": entity_ref,
                }
            )

        return result

    def _infer_formula_purpose(self, title: str, section_path: list) -> str:
        """从章节标题推断公式用途"""
        path_str = "/".join(str(p) for p in section_path) if section_path else ""
        purpose_map = [
            ("浓度|扩散|落地", "预测污染物浓度分布"),
            ("噪声|声级", "预测噪声影响范围"),
            ("涌水量|排水", "预测矿井涌水量"),
            ("沉降|沉陷|地表移动", "预测地表沉陷范围"),
            ("预测|估算|计算", "预测计算"),
        ]
        combined = f"{title} {path_str}"
        for pattern, purpose in purpose_map:
            if re.search(pattern, combined):
                return purpose
        return "通用计算"

    def _symbol_to_entity_ref(self, sym: str) -> str:
        """将符号映射到实体引用 key"""
        _sym_entity_map = {
            "C": "ground_concentration",
            "Q": "emission_rate",
            "u": "wind_speed",
            "H": "effective_height",
            "LA": "noise_level_a",
            "Leq": "equivalent_noise_level",
            "q": "water_flow",
            "W": "production_capacity",
        }
        return _sym_entity_map.get(sym, "")

    # ========== 图片多模态提取 ==========

    FIGURE_ANALYSIS_PROMPT: ClassVar[str] = (
        "分析这张来自环境影响评价报告的图片，识别：\n"
        "1. 图片类型：流程图 / 位置示意图 / 数据图表 / 照片 / 其他\n"
        "2. 如果是流程图：提取完整步骤序列（按顺序）\n"
        "3. 如果是数据图表：描述数据趋势和关键数值\n"
        "4. 如果是位置示意图：描述空间关系\n"
        "5. 图片标题/说明文字\n\n"
        "以 JSON 格式输出，包含 figure_type、caption、steps(流程图时)、data_trend(数据图表时)、spatial_description(位置图时) 字段。"
    )

    def _extract_image_url(self, content: str) -> str:
        """从段落内容中提取图片 URL"""
        import re as _re

        # Markdown 图片
        m = _re.search(r"!\[.*?\]\((.*?)\)", content)
        if m:
            return m.group(1)
        # HTML img 标签
        m = _re.search(r'<img[^>]+src=["\']([^"\']+)["\']', content)
        if m:
            return m.group(1)
        return ""

    async def extract_figure_with_vlm(self, para: dict) -> dict:
        """用多模态 LLM 提取图片内容"""
        content = para.get("content", "")
        image_url = self._extract_image_url(content)

        result = {
            "figure_type": "unknown",
            "caption": para.get("title", ""),
            "url": image_url,
        }

        if not image_url:
            return result

        try:
            from pisuan.modules.models.chat import select_model

            model = select_model(model_spec=(await system_options.get())["default_model"])

            # 尝试多模态调用（需要支持 vision 的模型）
            if hasattr(model, "call_vision") or hasattr(model, "analyze_image"):
                fn = getattr(model, "call_vision", None) or getattr(model, "analyze_image")
                response = await fn(image_url, self.FIGURE_ANALYSIS_PROMPT)
            else:
                # 降级：用文本模型描述图片 URL
                prompt = (
                    f"根据以下图片 URL 所在的报告上下文，推断图片类型。\nURL: {image_url}"
                    f"\n章节: {para.get('title', '')}\n{self.FIGURE_ANALYSIS_PROMPT}"
                    "\n\n注意：你无法看到图片，请根据上下文推断。"
                )
                response = await model.call(prompt)

            text = response.content if hasattr(response, "content") else str(response)
            parsed = self._parse_figure_result(text)
            result.update(parsed)
        except Exception as e:
            import logging

            logging.getLogger(__name__).debug(f"图片多模态提取失败（不阻断）: {e}")

        return result

    def _parse_figure_result(self, text: str) -> dict:
        """解析 LLM 返回的图片分析 JSON"""
        import json
        import re as _re

        try:
            match = _re.search(r"\{[\s\S]*\}", text)
            if match:
                data = json.loads(match.group())
                return {
                    "figure_type": data.get("figure_type", "unknown"),
                    "caption": data.get("caption", ""),
                    "content": data,
                    "steps": data.get("steps", []),
                    "data_trend": data.get("data_trend", ""),
                    "spatial_description": data.get("spatial_description", ""),
                }
        except (json.JSONDecodeError, TypeError):
            pass
        return {}

    # ========== 图片多模态提取 END ==========

    # ========== 法律引用提取 ==========

    # 9 层分类
    LEGAL_TYPE_MAP: ClassVar[dict[str, str]] = {
        "法律": "law",
        "行政法规": "admin_regulation",
        "地方性法规": "local_regulation",
        "部门规章": "ministry_rule",
        "地方规章": "local_rule",
        "技术规范": "technical_standard",
        "相关规划": "national_plan",
        "项目资料": "project_material",
    }

    def extract_legal_references(self, paragraphs: list[dict]) -> list[dict]:
        """从 legal_reference 类型段落中提取结构化法律引用"""

        results = []
        for para in paragraphs:
            if para.get("classify_type") != "legal_reference":
                continue
            refs = self._parse_legal_list(para.get("content", ""), para)
            results.extend(refs)
        return results

    def _parse_legal_list(self, text: str, para: dict) -> list[dict]:
        """解析法律引用列表（编制依据场景）"""
        import re as _re

        results = []
        # 匹配模式：《名称》（编号/文号）
        patterns = [
            # （N）《名称》（编号）
            _re.compile(
                r"[（(]\s*(\d+)\s*[)）]\s*《([^》]+)》\s*"
                r"(?:[（(]\s*([^）)]+?)\s*[)）])?",
                _re.DOTALL,
            ),
            # 《名称》（编号）
            _re.compile(
                r"《([^》]+)》\s*[（(]\s*([^）)]+?)\s*[)）]",
            ),
        ]

        # 确定引用层级
        title = para.get("title", "")
        parent_title = para.get("parent_title", "")
        scope = "project"
        ref_type = "technical_standard"

        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue

            # 尝试匹配
            matched = False
            for pat in patterns:
                m = pat.search(line)
                if m:
                    groups = m.groups()
                    if len(groups) == 3:
                        _, name, code = groups
                    elif len(groups) == 2:
                        name, code = groups
                    else:
                        continue

                    # 推断分类
                    ref_type, scope = self._infer_legal_type(name, code or "")

                    effective_date = self._extract_effective_date(line)
                    results.append(
                        {
                            "name": (name or "").strip(),
                            "code": (code or "").strip() or None,
                            "type": ref_type,
                            "scope": scope,
                            "authority": self._infer_authority(name or "", code or ""),
                            "effective_date": effective_date,
                            "status": "effective",
                            "source_para_id": para.get("id"),
                            "chapter": parent_title or title,
                        }
                    )
                    matched = True
                    break

            if not matched:
                # 单行中可能包含标准编号（如 GB13271-2014）但没有书名号包裹
                std_match = _re.search(
                    r"([A-Z]{1,3}[\d.\-]+\s*[-—]\s*\d{4})\s*《?([^》\n,，]+)》?",
                    line,
                )
                if std_match:
                    code, name = std_match.groups()
                    ref_type, scope = self._infer_legal_type(name or "", code)
                    effective_date = self._extract_effective_date(line)
                    results.append(
                        {
                            "name": (name or "").strip(),
                            "code": (code or "").strip(),
                            "type": ref_type,
                            "scope": scope,
                            "authority": self._infer_authority(name or "", code),
                            "effective_date": effective_date,
                            "status": "effective",
                            "source_para_id": para.get("id"),
                            "chapter": parent_title or title,
                        }
                    )

        return results

    def _infer_legal_type(self, name: str, code: str) -> tuple[str, str]:
        """推断法律引用的类型和范围"""
        import re as _re

        if "中华人民共和国" in name and name.endswith("法"):
            return "law", "national"
        if any(k in name for k in ("条例", "规定")):
            if "省" in name or "市" in name:
                return "admin_regulation", "regional"
            return "admin_regulation", "national"
        if "国务院" in name or "令" in code:
            return "admin_regulation", "national"
        if _re.match(r"^[A-Z]{1,3}[\d.\-]+", code):
            return "technical_standard", "national"
        if "规划" in name:
            if "省" in name or "市" in name:
                return "national_plan", "regional"
            return "national_plan", "national"
        return "technical_standard", "national"

    def _infer_authority(self, name: str, code: str) -> str:
        """推断制定机关"""

        if "中华人民共和国" in name:
            return "全国人大"
        if "国务院" in name:
            return "国务院"
        authority_map = {
            "HJ": "生态环境部",
            "GB": "国家标准化管理委员会",
            "MT": "煤炭工业出版社",
            "AQ": "应急管理部",
            "TB": "交通运输部",
            "DL": "国家能源局",
            "SL": "水利部",
        }
        for prefix, auth in authority_map.items():
            if code.startswith(prefix):
                return auth
        return ""

    # ========== 法律引用提取 END ==========

    # ========== 正文标准引用 LLM 提取（场景B） ==========

    LEGAL_EXTRACT_PROMPT = """分析以下段落中引用的标准/法规/规范，提取：

1. 标准编号（如 HJ2.2-2018, GB13271-2014）
2. 标准名称
3. 引用类型：applicability（适用性判定）/ compliance（合规性验证）/ classification（分类定级）
4. 引用上下文（摘录原文中的关键句，不超过100字）

严格按 JSON 数组格式输出，不要输出其他内容：
[{"code": "标准编号", "name": "标准名称", "usage": "引用类型", "context": "引用上下文"}]

如果没有引用标准，输出空数组 []"""

    async def extract_legal_references_from_text(self, paragraphs: list[dict]) -> list[dict]:
        """场景B：从正文段落中用 LLM 提取标准引用

        对全部散文段（排除 legal_reference/heading/table/figure/formula 结构类）、
        且包含标准编号模式的段落调用。
        """
        import re as _re

        # 筛选含标准编号模式的正文段落（排除已经是 legal_reference 的）
        std_code_pattern = _re.compile(r"[A-Z]{1,3}[\d.\-]+\s*[-—]\s*\d{4}")
        target_paragraphs = []
        for para in paragraphs:
            if para.get("classify_type") in ("legal_reference", "heading", "table", "figure", "formula"):
                continue
            content = para.get("content", "")
            if std_code_pattern.search(content):
                target_paragraphs.append(para)

        if not target_paragraphs:
            return []

        # 按章节分组，减少 LLM 调用次数
        all_results = []
        try:
            from pisuan.modules.models.chat import select_model

            model = select_model(model_spec=(await system_options.get())["default_model"])
            # 限制：最多处理 5 个段落，避免过多 LLM 调用
            for para in target_paragraphs[:5]:
                content = para.get("content", "")[:500]
                prompt = f"{self.LEGAL_EXTRACT_PROMPT}\n\n段落内容：\n{content}"
                try:
                    response = await model.call(prompt)
                    text = response.content if hasattr(response, "content") else str(response)
                    refs = self._parse_legal_extract_response(text, para)
                    all_results.extend(refs)
                except Exception as e:
                    logger.warning(f"正文标准引用提取失败: {e}")

            if all_results:
                logger.info(f"正文标准引用提取完成: {len(all_results)} 条")
        except Exception as e:
            logger.warning(f"正文标准引用提取模块初始化失败: {e}")

        return all_results

    def _parse_legal_extract_response(self, text: str, para: dict) -> list[dict]:
        """解析 LLM 返回的标准引用 JSON"""
        import re as _re

        try:
            # 尝试提取 JSON 数组
            match = _re.search(r"\[[\s\S]*\]", text)
            if not match:
                return []
            import json

            items = json.loads(match.group())
            results = []
            for item in items:
                if not isinstance(item, dict) or not item.get("code"):
                    continue
                ref_type, scope = self._infer_legal_type(item.get("name", ""), item["code"])
                results.append(
                    {
                        "name": item.get("name", ""),
                        "code": item.get("code", ""),
                        "type": ref_type,
                        "scope": scope,
                        "usage": item.get("usage", ""),
                        "context": item.get("context", ""),
                        "authority": self._infer_authority(item.get("name", ""), item.get("code", "")),
                        "effective_date": item.get("effective_date"),
                        "status": "effective",
                        "source_para_id": para.get("id"),
                        "chapter": para.get("parent_title", ""),
                        "scene": "body_text",
                    }
                )
            return results
        except (json.JSONDecodeError, ValueError):
            return []

    # ========== 正文标准引用 LLM 提取 END ==========

    # ========== 表格 Schema 提取 ==========

    def _extract_formulas(self, paragraphs: list[dict]) -> int:
        """对 formula 类型段落调用 extract_formula，结果写入 para.template.formula"""
        count = 0
        for para in paragraphs:
            if para.get("classify_type") != "formula":
                continue
            result = self.extract_formula(para)
            if result:
                tmpl = para.get("template") or {}
                tmpl["formula"] = result
                para["template"] = tmpl
                count += 1
        return count

    async def _extract_figures(self, paragraphs: list[dict]) -> int:
        """对 figure 类型段落调用 extract_figure_with_vlm"""
        count = 0
        for para in paragraphs:
            if para.get("classify_type") != "figure":
                continue
            result = await self.extract_figure_with_vlm(para)
            if result and result.get("figure_type") != "unknown":
                tmpl = para.get("template") or {}
                tmpl["figure"] = result
                para["template"] = tmpl
                count += 1
        return count

    # ========== 分章节提取 ==========

    # 按 (domain, report_type) 预定义的章节级局部 Schema
    # 每个章节最多 10-20 个变量，避免全局 149 变量的提取失败问题
    LOCAL_SCHEMA_MAP: ClassVar[dict[str, dict[str, dict]]] = {
        "general.eia_construction": {
            "3.1": {  # 自然环境概况
                "地理位置": {"data_type": "text"},
                "地貌类型": {
                    "data_type": "text",
                    "type": "enum",
                    "vocabulary": ["丘陵", "平原", "山地", "高原", "盆地", "沙漠", "戈壁"],
                },
                "海拔范围": {"data_type": "text", "unit": "m"},
                "气候类型": {"data_type": "text"},
                "年均温": {"data_type": "number", "unit": "℃"},
                "年均降水量": {"data_type": "number", "unit": "mm"},
                "主要河流": {"data_type": "text"},
                "年平均风速": {"data_type": "number", "unit": "m/s"},
                "主导风向": {"data_type": "text"},
            },
            "3.2": {  # 社会经济概况
                "行政区划": {"data_type": "text"},
                "人口数量": {"data_type": "number", "unit": "万人"},
                "GDP": {"data_type": "number", "unit": "亿元"},
                "主要产业": {"data_type": "text"},
            },
            "1.1": {  # 规划背景
                "项目名称": {"data_type": "text", "entity_ref": "project_name"},
                "建设单位": {"data_type": "text", "entity_ref": "construction_unit"},
                "设计产能": {"data_type": "number", "unit": "Mt/a", "entity_ref": "design_capacity"},
                "开采方式": {
                    "data_type": "text",
                    "type": "enum",
                    "vocabulary": ["井工", "露天", "井工+露天"],
                    "entity_ref": "mining_type",
                },
                "矿区面积": {"data_type": "number", "unit": "km²", "entity_ref": "mine_area"},
            },
        },
        "general.eia_planning": {
            "3.1": {
                "地理位置": {"data_type": "text"},
                "地貌类型": {
                    "data_type": "text",
                    "type": "enum",
                    "vocabulary": ["丘陵", "平原", "山地", "高原", "盆地"],
                },
                "海拔范围": {"data_type": "text", "unit": "m"},
                "气候类型": {"data_type": "text"},
                "主要河流": {"data_type": "text"},
            },
            "1.1": {
                "项目名称": {"data_type": "text", "entity_ref": "project_name"},
                "规划面积": {"data_type": "number", "unit": "km²"},
                "规划产能": {"data_type": "number", "unit": "Mt/a"},
            },
        },
    }

    def _get_local_schema(self, chapter_path: str, domain_code: str = "", report_type_code: str = "") -> dict | None:
        """按章节路径匹配局部提取 Schema"""
        # 精确匹配 domain.report_type
        key = f"{domain_code}.{report_type_code}"
        domain_schemas = self.LOCAL_SCHEMA_MAP.get(key, {})
        if not domain_schemas:
            # 回退到同 domain 下任意 report_type
            for k, v in self.LOCAL_SCHEMA_MAP.items():
                if k.startswith(f"{domain_code}."):
                    domain_schemas = v
                    break
        if not domain_schemas:
            return None

        # 匹配章节路径（支持前缀匹配）
        if chapter_path in domain_schemas:
            return domain_schemas[chapter_path]

        # 取最后一级编号匹配
        parts = chapter_path.split(".")
        for i in range(len(parts), 0, -1):
            prefix = ".".join(parts[:i])
            if prefix in domain_schemas:
                return domain_schemas[prefix]

        return None

    def _group_by_chapter(self, paragraphs: list[dict]) -> dict[str, list[dict]]:
        """将段落按章节分组"""
        chapters: dict[str, list[dict]] = {}
        current_chapter = "0"
        for para in paragraphs:
            if para.get("is_title"):
                sp = para.get("section_path", [])
                if sp:
                    current_chapter = str(sp[0]) if len(sp) == 1 else ".".join(str(p) for p in sp[:2])
                continue
            if current_chapter not in chapters:
                chapters[current_chapter] = []
            chapters[current_chapter].append(para)
        return chapters

    async def extract_by_chapter(self, paragraphs: list[dict], domain_code: str = "", report_type_code: str = "") -> dict[str, dict]:
        """按章节分批提取，每批只提取该章节相关的变量"""
        chapters = self._group_by_chapter(paragraphs)
        results: dict[str, dict] = {}

        for chapter_path, chapter_paras in chapters.items():
            local_schema = self._get_local_schema(chapter_path, domain_code, report_type_code)
            if not local_schema:
                continue

            # 只用该章节的散文段落作为上下文（spec-W1 三值；list 类型已停机不再产出）
            context_parts = []
            for p in chapter_paras:
                ct = p.get("classify_type", "")
                if ct in DomainFactoryService._PROSE_TYPES:
                    text = p.get("content", "")
                    if text:
                        context_parts.append(text[:300])
            if not context_parts:
                continue

            context = "\n".join(context_parts)[:2000]

            # 构建 prompt
            schema_lines = []
            for name, spec in local_schema.items():
                dt = spec.get("data_type", "text")
                unit = f" ({spec['unit']})" if spec.get("unit") else ""
                schema_lines.append(f'  "{name}": "{dt}{unit}"')
            schema_text = "{\n" + ",\n".join(schema_lines) + "\n}"

            prompt = (
                f"从以下章节内容中提取结构化变量值。\n\n"
                f"章节: {chapter_path}\n"
                f"需要提取的变量:\n{schema_text}\n\n"
                f"章节内容:\n{context}\n\n"
                f"输出 JSON，只包含在文档中明确提到的变量，未找到的不输出。严格只输出 JSON。"
            )

            try:
                from pisuan.modules.models.chat import select_model

                model = select_model(model_spec=(await system_options.get())["default_model"])
                response = await model.call(prompt)
                text = response.content if hasattr(response, "content") else str(response)

                import json
                import re

                match = re.search(r"\{[\s\S]*\}", text)
                if match:
                    extracted = json.loads(match.group())
                    # 过滤 None 值
                    extracted = {k: v for k, v in extracted.items() if v is not None}
                    if extracted:
                        results[chapter_path] = extracted
            except Exception as e:
                logger.debug(f"章节 {chapter_path} 提取失败: {e}")

        return results

    def _extract_table_schemas(self, paragraphs: list[dict]) -> int:
        """对 table 类型段落提取列定义模板（含列角色判定）"""

        count = 0
        for para in paragraphs:
            if para.get("classify_type") != "table":
                continue
            content = para.get("content", "")
            if not content:
                continue

            schema = None
            if content.strip().startswith("<table"):
                schema = self._extract_html_table_schema(content, para)
            elif self._is_markdown_table(content):
                schema = self._extract_markdown_table_schema(content, para)

            if schema:
                tmpl = para.get("template") or {}
                tmpl["table_schema"] = schema
                para["template"] = tmpl
                count += 1

        return count

    def _is_markdown_table(self, text: str) -> bool:
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        table_lines = [line for line in lines if line.startswith("|") and line.endswith("|")]
        return len(table_lines) >= 2

    def _extract_markdown_table_schema(self, content: str, para: dict) -> dict | None:
        """从 Markdown 表格提取 schema"""
        import re as _re

        lines = [line.strip() for line in content.split("\n") if line.strip()]
        separator_pat = _re.compile(r"^\|[:\-]+\|[:\-]*\|$")
        data_lines = [line for line in lines if not separator_pat.match(line)]

        if not data_lines:
            return None

        # 表头
        header_cells = [c.strip() for c in data_lines[0].strip("|").split("|") if c.strip()]
        if not header_cells:
            return None

        # 数据行
        rows = []
        for line in data_lines[1:]:
            cells = [c.strip() for c in line.strip("|").split("|")]
            row = {}
            for i, h in enumerate(header_cells):
                row[h] = cells[i] if i < len(cells) else ""
            rows.append(row)

        return self._build_table_schema(header_cells, rows, para)

    def _extract_html_table_schema(self, content: str, para: dict) -> dict | None:
        """从 HTML 表格提取 schema"""
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(content, "html.parser")
            table = soup.find("table")
            if not table:
                return None

            # 提取表头
            first_row = table.find("tr")
            if not first_row:
                return None

            headers = []
            for th in first_row.find_all(["th", "td"]):
                headers.append(th.get_text(strip=True))

            if not headers:
                return None

            # 提取数据行
            rows = []
            for tr in table.find_all("tr")[1:]:
                cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
                row = {}
                for i, h in enumerate(headers):
                    row[h] = cells[i] if i < len(cells) else ""
                if row:
                    rows.append(row)

            return self._build_table_schema(headers, rows, para)
        except ImportError:
            return None

    def _build_table_schema(self, headers: list[str], rows: list[dict], para: dict) -> dict:
        """构建表格 Schema，含列角色判定"""
        import re as _re

        section_path = para.get("section_path", [])
        title = para.get("title", "")

        # 判定表格类型
        table_type = self._classify_table_type(headers, rows, section_path, title)

        # 判定每列角色
        columns = []
        for i, h in enumerate(headers):
            col_values = [row.get(h, "") for row in rows]
            role = self._infer_column_role(h, col_values, table_type, section_path)

            col_def = {"name": h, "role": role}

            # 提取单位
            unit_match = _re.search(r"[\((（](.+?)[\)）]", h)
            if unit_match:
                col_def["unit"] = unit_match.group(1)

            # structural/classification 列附加 vocabulary
            if role in ("structural", "classification") and col_values:
                vocab = list(dict.fromkeys(col_values))
                if vocab:
                    col_def["vocabulary"] = vocab

            columns.append(col_def)

        # 提取 structural_rows（保留非 data/derived 列的行数据）
        non_data_indices = [i for i, c in enumerate(columns) if c["role"] not in ("data", "derived")]
        structural_rows = []
        for row in rows:
            sr = {}
            for i in non_data_indices:
                if i < len(headers):
                    sr[headers[i]] = row.get(headers[i], "")
            if sr:
                structural_rows.append(sr)

        return {
            "name": self._infer_table_name(headers, title),
            "table_type": table_type,
            "columns": columns,
            "structural_rows": structural_rows,
            "total_rows": len(rows),
            "section_path": section_path,
        }

    def _classify_table_type(self, headers: list[str], rows: list[dict], section_path: list, title: str) -> str:
        """判定表格类型"""
        title_lower = title.lower() if title else ""

        # 键值对表格：2列，第一列看起来像属性名
        if len(headers) == 2:
            first_col_values = [row.get(headers[0], "") for row in rows]
            if all(len(v) < 30 for v in first_col_values):
                return "key_value"

        # 达标分析表格：含"标准限值"或"达标"
        header_text = " ".join(headers)
        if "标准限值" in header_text or "达标" in header_text:
            return "compliance"

        # 监测数据表格：含"监测点"或"点位"
        if "监测点" in header_text or "点位" in header_text:
            return "monitoring"

        # 标准限值表格：标题含"限值"
        if "限值" in title_lower:
            return "standard_limit"

        return "general"

    def _infer_column_role(self, col_name: str, col_values: list[str], table_type: str, section_path: list) -> str:
        """推断列角色"""
        name_lower = col_name.lower()

        if table_type == "key_value":
            return "key"

        # 关键词匹配
        reference_kw = ["标准", "规范"]
        derived_kw = ["达标", "占标", "符合", "超标", "标准限值", "评价"]
        data_kw = ["浓度", "速率", "流量", "值", "结果", "含量", "指数", "排放"]
        structural_kw = ["监测点", "点位", "污染源", "污染物", "项目", "名称", "类别", "功能", "因子"]

        for kw in reference_kw:
            if kw in name_lower:
                return "reference"
        for kw in derived_kw:
            if kw in name_lower:
                return "derived"
        for kw in data_kw:
            if kw in name_lower:
                return "data"
        for kw in structural_kw:
            if kw in name_lower:
                return "structural"

        # 兜底：数值占比高 → data
        numeric_count = sum(1 for v in col_values if self._is_numeric_value(v))
        if col_values and numeric_count / len(col_values) > 0.5:
            return "data"
        return "structural"

    def _is_numeric_value(self, v: str) -> bool:
        import re as _re

        if not v or v in ("-", "—", "/", "N/A"):
            return False
        return bool(_re.match(r"^[+-]?[\d.]+$", v.strip()))

    def _infer_table_name(self, headers: list[str], title: str) -> str:
        if title:
            return title
        if headers:
            return f"表格（{headers[0]}...）"
        return "未命名表格"

    # ========== 表格 Schema 提取 END ==========

    # ========== 模板质量评估 ==========

    def evaluate_template_quality(self, generalized: str, slots: list[dict]) -> float:
        """评估模板质量，0~1 分

        新算法基于正向信号 + 轻微惩罚，使评分能真正区分"好提取"和"差提取"：
        - 起点 0.5（中性基线）
        - 正向：slot 有值 +0.15、有实体映射 +0.2、模板含 {{}} 占位符 +0.1
        - 负向：通用名 -0.05、slots 过多 -0.05/个（>8）、"单位"后缀 -0.05、名称过长 -0.05
        """
        import re as _re

        if not slots:
            return 0.0

        score = 0.5
        slot_count = len(slots)

        # ---- 正向信号 ----

        # 已填充值的 slot 占比
        filled = [s for s in slots if s.get("value") or s.get("value") == 0]
        if filled:
            score += 0.15 * (len(filled) / slot_count)

        # 已映射实体的 slot 占比
        entity_mapped = [s for s in slots if s.get("entity_ref")]
        if entity_mapped:
            score += 0.2 * (len(entity_mapped) / slot_count)

        # 泛化模板包含 {{slot}} 占位符
        if generalized and "{{" in generalized:
            score += 0.1

        # ---- 负向信号（轻微惩罚） ----

        # slot 过多
        if slot_count > 8:
            score -= 0.05 * (slot_count - 8)

        generic_names = {"方位", "特征", "区域", "描述", "数值", "名称"}
        for slot in slots:
            name = slot.get("name", "")
            # 通用名
            base = _re.sub(r"\d+$", "", name)
            if base in generic_names:
                score -= 0.05
            # "单位" 后缀
            if name.endswith("单位"):
                score -= 0.05
            # 名称过长
            if len(name) > 8:
                score -= 0.05

        return max(0, min(1, score))

    # ========== 模板质量评估 END ==========

    def _extract_structured_blocks(
        self,
        markdown: str,
        paragraphs: list[dict[str, Any]],
        html_content: str | None = None,
    ) -> list[dict[str, Any]]:
        """从 Markdown 文档和段落列表中提取结构化块（段落和表格）

        参考源系统的逻辑：
        - 解析时将表格转换为 HTML
        - 提取时直接使用 HTML 格式的表格

        Args:
            markdown: Markdown 原文
            paragraphs: 解析后的段落列表
            html_content: HTML 格式的文档内容（表格以 HTML 格式保存）

        返回格式：
        [
            {
                "type": "paragraph",    # 或 "table"
                "id": "p1",
                "content": "...",
                "section_path": ["1", "1.1"],
                "section_title": "1.1 项目背景",
            },
            {
                "type": "table",
                "id": "t1",
                "headers": [...],
                "rows": [...],
                "html_content": "<table>...</table>",  # HTML 格式的表格
                "section_path": ["1", "1.2"],
                "section_title": "1.2 主要指标",
                "caption": "表1-1 主要技术指标",
            },
            ...
        ]
        """
        blocks = []
        block_id = 0
        table_count = 0  # 用于生成表格ID
        html_tables = []  # 初始化 html_tables

        # 如果有 HTML 内容，优先从 HTML 中提取表格
        if html_content:
            html_tables = self._extract_tables_from_html(html_content)
            logger.info(f"从 HTML 中提取到 {len(html_tables)} 个表格")

        # 遍历段落，将连续的 is_table=True 的段落合并为完整的表格块
        i = 0
        while i < len(paragraphs):
            para = paragraphs[i]

            # 跳过标题段落
            if para.get("is_title", False):
                i += 1
                continue

            # 检查是否为表格行
            if para.get("is_table") and para.get("content"):
                # 收集连续的表格行
                table_lines = []
                table_section_path = para.get("section_path", [])
                table_section_title = para.get("section_title", "")

                # 合并连续的表格行
                while i < len(paragraphs):
                    current_para = paragraphs[i]
                    if current_para.get("is_table") and current_para.get("content"):
                        table_lines.append(current_para.get("content", ""))
                        # 更新章节路径（使用最后一个表格行的章节路径）
                        if current_para.get("section_path"):
                            table_section_path = current_para.get("section_path", [])
                        i += 1
                    else:
                        break

                # 解析表格行
                if len(table_lines) >= 2:  # 至少需要表头和数据行
                    headers, rows, caption = self._parse_markdown_table(table_lines)
                    if headers or rows:
                        table_count += 1

                        # 构建表格块
                        block = {
                            "type": "table",
                            "id": f"t{table_count}",
                            "headers": headers,
                            "rows": rows,
                            "caption": caption,
                            "section_path": table_section_path,
                            "section_title": table_section_title,
                            "row_count": len(rows),
                        }

                        # 如果有 HTML 内容，尝试匹配对应的 HTML 表格
                        if html_content and html_tables:
                            # 根据位置或内容匹配 HTML 表格
                            matched_html = self._match_html_table(headers, html_tables)
                            if matched_html:
                                block["html_content"] = matched_html

                        blocks.append(block)
                elif len(table_lines) == 1:
                    # 单行表格作为段落处理
                    block_id += 1
                    blocks.append(
                        {
                            "type": "paragraph",
                            "id": para.get("id", f"p{block_id}"),
                            "content": table_lines[0],
                            "section_path": table_section_path,
                            "section_title": table_section_title,
                        }
                    )
            else:
                # 普通段落
                content = para.get("content", "")
                if content.strip():
                    block_id += 1
                    blocks.append(
                        {
                            "type": "paragraph",
                            "id": para.get("id", f"p{block_id}"),
                            "content": content,
                            "section_path": para.get("section_path", []),
                            "section_title": para.get("section_title", ""),
                        }
                    )
                i += 1

        # 如果 blocks 中没有表格（段落解析时没有提取到表格），直接从 Markdown 中提取
        if not any(b.get("type") == "table" for b in blocks):
            tables = self._split_markdown_tables(markdown)
            for table_lines in tables:
                headers, rows, caption = self._parse_markdown_table(table_lines)
                if headers or rows:
                    table_count += 1
                    block_id += 1
                    blocks.append(
                        {
                            "type": "table",
                            "id": f"t{table_count}",
                            "headers": headers,
                            "rows": rows,
                            "caption": caption,
                            "section_path": [],
                            "section_title": "",
                            "row_count": len(rows),
                        }
                    )

        logger.info(f"结构化块提取完成: {len(blocks)} 个块")
        return blocks

    def _split_markdown_tables(self, markdown: str) -> list[list[str]]:
        """从 Markdown 文本中分割出所有表格（参考源系统逻辑）"""
        tables = []
        current = []

        for line in markdown.splitlines():
            stripped = line.strip()
            # 判断是否为表格行（以 | 开头和结尾）
            if stripped.startswith("|") and stripped.endswith("|"):
                current.append(stripped)
            else:
                # 遇到非表格行，如果当前累积的行数 >= 2，则保存为表格
                if len(current) >= 2:
                    tables.append(current)
                current = []

        # 处理文档末尾的表格
        if len(current) >= 2:
            tables.append(current)

        return tables

    def _extract_tables_from_html(self, html_content: str) -> list[str]:
        """从 HTML 内容中提取所有表格

        Args:
            html_content: HTML 格式的文档内容

        Returns:
            list[str]: HTML 表格列表
        """
        import re

        tables = []
        # 使用正则表达式提取所有 table 元素
        table_pattern = re.compile(r"<table[^>]*>.*?</table>", re.DOTALL | re.IGNORECASE)
        matches = table_pattern.findall(html_content)

        for match in matches:
            # 清理表格，移除不必要的空白
            table = match.strip()
            tables.append(table)

        return tables

    def _match_html_table(
        self,
        headers: list[str],
        html_tables: list[str],
    ) -> str | None:
        """根据表头匹配对应的 HTML 表格

        Args:
            headers: Markdown 表格的表头
            html_tables: HTML 表格列表

        Returns:
            str | None: 匹配的 HTML 表格，如果没有匹配则返回 None
        """

        if not headers or not html_tables:
            return None

        # 尝试匹配第一个 HTML 表格（通常按文档顺序）
        for html_table in html_tables:
            # 检查表头是否匹配
            for header in headers[:3]:  # 只检查前3列
                if header.strip() and header.strip() in html_table:
                    return html_table

        # 如果没有精确匹配，返回第一个表格
        return html_tables[0] if html_tables else None

    def _match_html_table_by_content(
        self,
        markdown_lines: list[str],
        html_tables: list[str],
    ) -> str | None:
        """根据 Markdown 表格行内容匹配对应的 HTML 表格

        Args:
            markdown_lines: Markdown 表格行列表
            html_tables: HTML 表格列表

        Returns:
            str | None: 匹配的 HTML 表格，如果没有匹配则返回 None
        """
        if not markdown_lines or not html_tables:
            return None

        # 提取 Markdown 表格的关键内容用于匹配
        for html_table in html_tables:
            # 检查 Markdown 内容是否在 HTML 表格中
            # 提取 HTML 中的文本内容进行比较
            for md_line in markdown_lines[:5]:  # 检查前5行
                # 移除 | 和空格
                cells = [c.strip() for c in md_line.split("|") if c.strip()]
                for cell in cells:
                    if cell and len(cell) > 1:  # 跳过单个字符
                        if cell in html_table:
                            return html_table

        # 如果没有精确匹配，返回第一个表格
        return html_tables[0] if html_tables else None

    def _parse_markdown_table(self, table_lines: list[str]) -> tuple[list[str], list[list[str]], str]:
        """解析 Markdown 表格行，返回表头、数据行和caption

        Args:
            table_lines: 表格行列表，如 ['| 列1 | 列2 |', '| --- | --- |', '| 值1 | 值2 |']

        Returns:
            (headers, rows, caption): 表头列表、数据行列表、表格标题
        """
        headers = []
        rows = []
        caption = ""

        def _is_separator_row(line: str) -> bool:
            """判断是否为分隔符行 | --- | --- |"""
            stripped = line.strip()
            if not (stripped.startswith("|") and stripped.endswith("|")):
                return False
            inner = stripped.strip("|").strip()
            cells = [c.strip() for c in inner.split("|") if c.strip()]
            if not cells:
                return False
            return all(re.match(r"^[:\-]+\.?[:\-]*$", c) or c == "" for c in cells)

        def _parse_cells(line: str) -> list[str]:
            """解析表格行，返回单元格列表（保留空单元格用于列对齐）"""
            stripped = line.strip()
            if not (stripped.startswith("|") and stripped.endswith("|")):
                return []
            inner = stripped[1:-1]
            cells = [c.strip() for c in inner.split("|")]
            # 保留空单元格用于列对齐，只过滤首尾空单元格
            # 使用 '' 表示空单元格
            return cells

        try:
            non_separator_lines = [line for line in table_lines if not _is_separator_row(line)]

            if not non_separator_lines:
                return [], [], ""

            # 第一行作为表头
            headers = _parse_cells(non_separator_lines[0])

            # 尝试从表头第一列提取 caption
            if headers:
                first_cell = headers[0]
                caption_match = re.search(r"表[\d\-\.]+[^\s]*", first_cell)
                if caption_match:
                    caption = caption_match.group()
                else:
                    # 尝试从第一列内容中提取
                    caption_match = re.search(r"表[\d\-\.]+[^\s]*", first_cell)
                    if caption_match:
                        caption = caption_match.group()

            # 其余行作为数据行
            for line in non_separator_lines[1:]:
                cells = _parse_cells(line)
                if cells:
                    # 确保列数与表头一致
                    if len(cells) == len(headers):
                        rows.append(cells)
                    elif len(cells) > 0:
                        # 列数不匹配时，补齐或截断
                        normalized_row = cells[: len(headers)] + [""] * (len(headers) - len(cells))
                        rows.append(normalized_row)

        except Exception as e:
            logger.warning(f"解析表格失败: {e}")

        return headers, rows, caption

    def _parse_table_row(self, row_content: str) -> dict:
        """解析表格行，返回表头或单元格"""
        if not row_content:
            return {}

        # 移除首尾的 |
        row_content = row_content.strip().strip("|")
        cells = [cell.strip() for cell in row_content.split("|")]

        # 过滤空单元格
        cells = [c for c in cells if c]

        # 判断是否是表头行（通常是第一行，或者包含分隔符）
        is_header = all(c and not c.startswith("-") for c in cells)

        if is_header:
            return {"type": "header", "headers": cells}
        else:
            return {"type": "row", "row": cells}

    def _build_extract_prompt(self, markdown_content: str, variables: list, prompt_template: str | None = None) -> list[dict]:
        """构建 LLM 提取 Prompt，优先使用数据库中配置的模板"""
        variables_desc = []
        for var in variables:
            name = var.get("label", var.get("key", ""))
            prompt = var.get("prompt", "")
            required = var.get("required", False)
            unit = var.get("unit", "")
            desc = f"- {name}: {prompt}"
            if unit:
                desc += f" (单位: {unit})"
            if required:
                desc += " [必填]"
            variables_desc.append(desc)

        variables_text = "\n".join(variables_desc)

        if prompt_template:
            prompt = self._render_prompt(
                prompt_template,
                variables=variables_text,
                content=markdown_content[:8000],
            )
        else:
            prompt = self._render_prompt(
                self._PROMPT_DEFAULTS["extract"],
                variables=variables_text,
                content=markdown_content[:8000],
            )
        return [{"role": "user", "content": prompt}]

    def _parse_llm_json_response(self, response_text: str, variables: list) -> dict:
        """解析 LLM 返回的 JSON 响应"""
        import json
        import re

        # 尝试提取 JSON 部分
        json_match = re.search(r"\{[\s\S]*\}", response_text)
        if json_match:
            json_str = json_match.group()
            try:
                data = json.loads(json_str)
                # 验证所有变量 key 都存在
                for var in variables:
                    key = var.get("key", "")
                    if key not in data:
                        data[key] = None
                return data
            except json.JSONDecodeError as e:
                logger.warning(f"JSON 解析失败: {e}")

        # 兜底：返回空字典
        return {}

    async def _generate_template(self, markdown_content: str, form_data: dict) -> dict:
        """生成槽位模板

        参考源系统的逻辑：
        - 优先从"总论"或"工程概况"章节提取文本进行泛化
        - 使用 LLM 将具体数值替换为 {{插槽名称}} 格式
        - 生成包含 slots、metadata 等完整结构
        """
        from pisuan.modules.models.chat import select_model

        # 提取关键章节用于泛化
        chapters = self._segment_chapters_for_template(markdown_content)

        # 优先选择"工程概况"或"总论"章节
        template_text = (
            chapters.get("工程概况")
            or chapters.get("总论")
            or chapters.get("项目概述")
            or next(iter(chapters.values()), markdown_content[:2000])
        )

        # 如果文本太长，截取前面部分
        if len(template_text) > 2000:
            template_text = template_text[:2000]

        # 构建模板生成 Prompt（参考源系统 prompt_templates.py）
        prompt = """你是一个负责生成环评模板的专家，请将下方段落泛化为模板，使用双层大括号 {插槽名称} 表示可替换变量。

重要：插槽命名必须统一使用中文名称，格式为 {中文名称}，例如：{项目名称}、{行政区域}、{产能数值}、{保护目标名称} 等。

命名示例：
- 项目名称：{项目名称}
- 行政区域：{行政区域}
- 产能数值：{产能数值}
- 保护目标名称：{保护目标名称}
- 判定结论：{判定结论}

需要：
1. 给出泛化后的文本（保持原文逻辑结构不变）；
2. 列出每个插槽的含义及推荐数据来源；
3. 如果段落包含判断逻辑（如"因此"、"所以"、"如果...则"、"当...时"等），提取触发该模板的前提条件；
4. 严格只输出 JSON，不要输出任何自然语言解释或前后缀文本；
5. 严格禁止输出代码块标记（例如 ```json 或 ```）；
6. 插槽名称必须统一使用中文，格式为 {中文名称}。

文本：
"""
        prompt += f"""
\"\"\"
{template_text}
\"\"\"

输出 JSON 结构：
{{
  "generalized": "...包含 {{产能数值}} 等插槽...",
  "slots": [
     {{
       "name": "插槽中文名称",
       "type": "类型",
       "description": "插槽含义描述",
       "data_source": "推荐数据来源"
     }}
  ],
  "metadata": {{
    "chapter": "章节名称",
    "tags": ["标签1", "标签2"]
  }},
  "condition": "IF ... THEN ..."
}}
"""

        try:
            model = select_model(model_spec=(await system_options.get())["default_model"])
            response = await model.call(prompt)

            response_text = response.content if hasattr(response, "content") else str(response)

            # 解析 JSON
            json_match = re.search(r"\{[\s\S]*\}", response_text)
            if json_match:
                result = json.loads(json_match.group())

                # 规范化响应
                result.setdefault("generalized", template_text[:500] + "...")
                result.setdefault("slots", [])
                result.setdefault("metadata", {"chapter": "", "tags": []})

                logger.info(
                    "模板生成成功: generalized 长度={}, slots数量={}",
                    len(result.get("generalized", "")),
                    len(result.get("slots", [])),
                )
                return result
            else:
                logger.warning("模板生成失败：无法解析 JSON 响应")
        except Exception as e:
            logger.warning(f"模板生成失败: {e}")

        # 兜底返回
        return {
            "generalized": template_text[:500] + "..." if len(template_text) > 500 else template_text,
            "slots": [],
            "metadata": {"chapter": "", "tags": []},
        }

    def _segment_chapters_for_template(self, markdown: str) -> dict[str, str]:
        """分割文档为关键章节，用于模板泛化

        识别总论、工程概况、环境现状等关键章节。
        """
        import re

        chapters = {}

        # 章节模式列表
        chapter_patterns = [
            ("总论", re.compile(r"(?:^|\n)(?:#|\d+\.?\.?)\s*总论[\s\S]*?(?=\n#|\n\d+\.)", re.IGNORECASE)),
            ("工程概况", re.compile(r"(?:^|\n)(?:#|\d+\.?\.?)\s*工程概况[\s\S]*?(?=\n#|\n\d+\.)", re.IGNORECASE)),
            ("项目概述", re.compile(r"(?:^|\n)(?:#|\d+\.?\.?)\s*项目概述[\s\S]*?(?=\n#|\n\d+\.)", re.IGNORECASE)),
            ("环境现状", re.compile(r"(?:^|\n)(?:#|\d+\.?\.?)\s*环境现状[\s\S]*?(?=\n#|\n\d+\.)", re.IGNORECASE)),
            ("项目组成", re.compile(r"(?:^|\n)(?:#|\d+\.?\.?)\s*项目组成[\s\S]*?(?=\n#|\n\d+\.)", re.IGNORECASE)),
        ]

        for title, pattern in chapter_patterns:
            match = pattern.search(markdown)
            if match:
                chapters[title] = match.group(0)
                break  # 找到第一个匹配的章节就停止

        return chapters

    async def generalize_paragraphs(
        self,
        paragraphs: list[dict[str, Any]],
        schema_variables: list[dict[str, Any]],
        domain_label: str = "通用",
        max_concurrency: int = 2,  # 兜底默认：串行端点安全值；流水线运行时从 domain_factory_llm 配置读取
        context: BackgroundJobContext | None = None,
        entity_variable_pool: list[list[dict[str, Any]]] | None = None,
        entity_synonyms: dict[str, list[str]] | None = None,
    ) -> dict[str, Any]:
        """对分片后的段落逐一进行模板泛化，并产出 StepOutcome 质量台账（[pisuan-custom] ETL P0-1）

        设计目标：
        - 以「段落分片」为粒度生成模板，便于前端按章节/分片精确展示
        - 每个段落的泛化结果会回写到段落对象中，包含 original 和 generalized 字段
        - 逐次 LLM 调用计入台账（success/fallback/error），provider 类错误连续 N 次触发熔断，
          熔断后剩余段落记 skipped，不再静默兜底
        - 表格类型段落特殊处理，避免表格数据被切碎

        Args:
            paragraphs: 段落列表，每个元素至少包含 id / content / section_path 等字段
            schema_variables: 领域 Schema 变量列表，用于指导插槽命名
            domain_label: 领域标签，用于提示 LLM 当前文档所属领域
            max_concurrency: 并发调用 LLM 的最大协程数，用于控制成本和速率
            context: 任务上下文；提供时在每个新 LLM 调用前检查取消

        Returns:
            dict: {
                "results": {段落 id -> 模板结果},
                "stats": {"success", "fallback", "structured", "error": {错误类型: 次数}, "skipped",
                          "attempts", "breaker_tripped", "breaker_position"},
            }
        """
        import asyncio

        stats: dict[str, Any] = {
            "success": 0,
            "fallback": 0,
            "structured": 0,
            "error": {},  # error_type -> 次数
            "skipped": 0,
            "attempts": 0,  # LLM 实际调用次数（含重试；structured 探测每模型每进程至多 1 次，不计入）
            "breaker_tripped": False,
            "breaker_position": None,
        }
        # provider 类错误连续计数：任一「provider 已响应」的结果（success/fallback/解析类错误）
        # 都证明链路存活、清零；仅 provider 类错误累加（兜底不是 provider 故障，不触发熔断）
        provider_streak = {"count": 0}
        _breaker_context = [""]
        progress = {"done": 0}  # 已完成 LLM 泛化的段落数（用于 [done/total] 进度日志）
        results: dict[str, dict[str, Any]] = {}

        if not paragraphs:
            return {"results": results, "stats": stats}

        schema_text = self._format_schema_variables(schema_variables)
        # 方案 C：段落相关度注入——命中实体名的属性优先进入该段词表，基线词表补足预算
        pool_groups = self._build_entity_pool_groups(entity_variable_pool, entity_synonyms)
        base_schema_lines = schema_text.splitlines()
        semaphore = asyncio.Semaphore(max_concurrency)

        # 预加载 prompt 模板（一次 DB 查询，避免每个段落都查）
        prompt_templates = await self._load_prompt_templates()
        template_prompt = prompt_templates.get("template")

        def _record_outcome(outcome: dict[str, Any]) -> None:
            if outcome.get("channel") == "structured":
                stats["structured"] += 1
            status = outcome["status"]
            if status == "success":
                stats["success"] += 1
            elif status == "fallback":
                stats["fallback"] += 1
            else:
                error_type = outcome.get("error_type") or "other"
                stats["error"][error_type] = stats["error"].get(error_type, 0) + 1
            stats["attempts"] += outcome.get("attempts", 1)

            if status == "error" and outcome.get("error_type") in self.PROVIDER_ERROR_TYPES:
                provider_streak["count"] += 1
            else:
                provider_streak["count"] = 0
            if not stats["breaker_tripped"] and provider_streak["count"] >= self.CIRCUIT_BREAKER_THRESHOLD:
                stats["breaker_tripped"] = True
                stats["breaker_position"] = _breaker_context[0]
                logger.error(
                    f"LLM 熔断触发: 连续 {provider_streak['count']} 次 provider 类错误"
                    f"（{outcome.get('error_type')}），位置: {stats['breaker_position']}"
                )

        async def _run_for_paragraph(idx: int, para: dict[str, Any]) -> None:
            # 获取段落内容
            text = (para.get("content") or "").strip()
            is_table = para.get("is_table", False)
            table_format = para.get("table_format", "markdown")

            # 【关键修复】表格类型段落的处理：
            # 1. 如果是 HTML 格式的表格且内容为空，跳过（HTML 表格由 structured_blocks 处理）
            # 2. 如果是 Markdown 表格，需要检查内容长度
            if is_table and table_format == "html":
                # HTML 表格应该从 structured_blocks 中获取，这里只处理纯文本
                # 如果 HTML 内容太短（如只有 <table></table>），跳过
                if len(text) < 50:
                    logger.debug(f"跳过 HTML 表格段落 {para.get('id')}，内容太短")
                    return
                # HTML 表格不进行文本泛化，直接返回占位结果（不消耗 LLM 调用，不计台账）
                results[str(para.get("id") or f"p{idx + 1}")] = {
                    "generalized": "[HTML表格内容，请参考 structured_blocks 中的完整表格数据]",
                    "slots": [],
                    "metadata": {"chapter": "", "tags": [domain_label]},
                    "is_table": True,
                    "table_format": "html",
                }
                return

            # 普通段落：文本长度至少 20 字符才处理（不消耗 LLM 调用，不计台账）
            if not text or len(text) < 20:
                # 表格题注/表号等短散文段：与上方 HTML 短表格同款占位模板。
                # 不落占位会与预提交校验互锁（generalized 为空 → COMMIT_FAILED），任务永远无法入库。
                results[str(para.get("id") or f"p{idx + 1}")] = {
                    "generalized": text or "[短段落，内容见 structured_blocks]",
                    "slots": [],
                    "metadata": {
                        "chapter": "",
                        "tags": [domain_label],
                        "fallback": True,
                        "short_paragraph": True,
                    },
                }
                return

            raw_path = para.get("section_path") or para.get("path") or []
            if isinstance(raw_path, list):
                chapter_hint = ".".join(str(p) for p in raw_path)
            else:
                chapter_hint = str(raw_path) if raw_path else ""

            para_id = str(para.get("id") or f"p{idx + 1}")

            # 熔断后剩余段落直接跳过，不产生兜底垃圾
            if stats["breaker_tripped"]:
                stats["skipped"] += 1
                return

            if context is not None:
                await context.raise_if_cancelled()

            # C-4 结构化组装：表格整块 / prose 块边界丢尾（替代 text[:1200] 中间截断）
            generalize_input, fallback_text, input_truncated = self._build_generalize_input(text, is_table, chapter_hint)
            if input_truncated:
                logger.info(f"泛化输入超长丢尾: 段落 {para_id} {len(text)}→{len(generalize_input)} 字符")
            # 根据段落类型构建不同的 Prompt（相关度词表：命中实体属性优先，基线补足）
            if pool_groups:
                para_schema_text = self._compose_para_schema_lines(
                    f"{chapter_hint}\n{text[:1000]}",
                    pool_groups,
                    base_schema_lines,
                    self.SCHEMA_VARIABLE_BUDGET,
                )
            else:
                para_schema_text = schema_text
            if is_table and table_format == "markdown":
                # Markdown 表格类型的段落
                # bug-4227：表格泛化不套用域自定义模板（builder 文档语义：表格直接返回结构化信息）
                prompt = self._build_table_generalize_prompt(
                    generalize_input,
                    para_schema_text,
                    chapter_hint,
                    domain_label,
                )
            else:
                # 普通文本段落
                prompt = self._build_text_generalize_prompt(
                    generalize_input,
                    para_schema_text,
                    chapter_hint,
                    domain_label,
                    prompt_template=template_prompt,
                )

            async with semaphore:
                if context is not None:
                    await context.raise_if_cancelled()
                # 等待信号量期间可能已熔断，二次确认
                if stats["breaker_tripped"]:
                    stats["skipped"] += 1
                    return
                _breaker_context[0] = f"段落 {para_id}（章节 {chapter_hint or '未知'}）"
                # 传不带前缀正文：兜底路径（数值 regex / text[:500] 回填）语义与 C-4 前一致
                resp, outcome = await self._generalize_text_tracked(fallback_text, chapter_hint, prompt=prompt)
                _record_outcome(outcome)
                progress["done"] += 1
                logger.info(
                    f"泛化进度 [{progress['done']}/{len(paragraphs)}] {outcome['status']} 段落 {para_id}（章节 {chapter_hint or '未知'}）"
                )
                if resp is not None:
                    if input_truncated:
                        meta = resp.get("metadata")
                        if not isinstance(meta, dict):
                            meta = {}
                            resp["metadata"] = meta
                        meta["truncated"] = True
                    results[para_id] = resp

        await asyncio.gather(*(_run_for_paragraph(idx, p) for idx, p in enumerate(paragraphs)))
        logger.info(
            f"段落级泛化完成: success={stats['success']} fallback={stats['fallback']} "
            f"error={stats['error']} skipped={stats['skipped']} attempts={stats['attempts']} "
            f"structured={stats['structured']}" + (f" 熔断@{stats['breaker_position']}" if stats["breaker_tripped"] else "")
        )
        return {"results": results, "stats": stats}

    def _build_text_generalize_prompt(
        self,
        text: str,
        schema_text: str,
        chapter_hint: str,
        domain_label: str,
        prompt_template: str | None = None,
    ) -> str:
        """构建文本段落泛化的 Prompt，优先使用配置的模板"""
        # C-4：content 已由 _build_generalize_input 完成预算控制，此处不再中间截断
        if prompt_template:
            return self._render_prompt(
                prompt_template,
                content=text,
                schema_text=schema_text,
                chapter_hint=chapter_hint,
                domain_label=domain_label,
            )
        return self._render_prompt(
            self._PROMPT_DEFAULTS["template"],
            content=text,
            schema_text=schema_text,
            chapter_hint=chapter_hint,
            domain_label=domain_label,
        )

    def _build_table_generalize_prompt(
        self,
        table_text: str,
        schema_text: str,
        chapter_hint: str,
        domain_label: str,
    ) -> str:
        """构建 Markdown 表格泛化的 Prompt（参考源系统 prompt_templates.py）

        表格泛化的特殊处理：
        - 表格内容不需要泛化为模板，直接返回结构化信息
        - 提取表格的列名和数据行信息
        - 表格数据应该从 structured_blocks 中获取，这里只生成表格描述
        """
        return (
            "你是一个负责生成环评模板的专家，请分析下方 Markdown 表格，提取表格的结构化信息。\n\n"
            "注意：Markdown 表格内容不需要泛化为文本模板，而是提取以下信息：\n"
            "1. 表格类型（如敏感目标清单、监测数据、技术指标表等）\n"
            "2. 表格列名（表头）\n"
            "3. 数据行数\n"
            "4. 表格内容的语义描述\n\n"
            "文本：\n"
            f'"""\n{table_text}\n"""\n\n'
            f"Schema 变量提示：\n{schema_text}\n\n"
            "输出 JSON 结构：\n"
            "{\n"
            '  "generalized": "[表格: {表格类型}，包含 {列数} 列，{行数} 行数据]",\n'
            '  "slots": [],\n'
            '  "table_type": "{表格类型}",\n'
            '  "headers": ["列1", "列2", ...],\n'
            '  "row_count": {行数},\n'
            '  "metadata": {\n'
            f'    "chapter": "{chapter_hint}",\n'
            f'    "tags": ["{domain_label}", "表格"]\n'
            "  }\n"
            "}"
        )

    def _classify_llm_error(self, exc: Exception) -> str:
        """将 LLM 调用异常归入 StepOutcome 错误类别（[pisuan-custom] ETL P0-1）

        provider 类（rate_limit/quota/timeout/api_error）可退避重试并计入熔断；
        其余归入 other 不重试（认证/参数配置类错误重试无意义）。
        """
        text = f"{type(exc).__name__}: {exc}".lower()
        if "429" in text or "rate limit" in text or "ratelimit" in text or "too many requests" in text:
            return "rate_limit"
        if "402" in text or "quota" in text or "balance" in text or "insufficient" in text or "欠费" in text:
            return "quota"
        if "timeout" in text or "timed out" in text or "connect error" in text or "connection" in text:
            return "timeout"
        if (
            "500" in text
            or "502" in text
            or "503" in text
            or "504" in text
            or "api error" in text
            or "internal server error" in text
            or "bad gateway" in text
            or "service unavailable" in text
        ):
            return "api_error"
        return "other"

    async def _call_llm_with_retry(self, model, prompt: str) -> tuple[str | None, dict[str, Any]]:
        """调用 LLM，provider 类错误按指数退避重试（[pisuan-custom] ETL P0-1）

        Returns:
            (response_text | None, {"error_type": str | None, "attempts": int})
            response_text 为 None 表示最终失败，error_type 为最后一类错误
        """
        max_attempts = 1 + self.PROVIDER_RETRY_MAX  # 首次调用 + 退避重试
        attempts = 0
        while attempts < max_attempts:
            attempts += 1
            try:
                # P0.1（bug-340）：停滞型断供没有异常可分类，必须由客户端超时兜底，
                # 否则全部在途调用静默挂死，StepOutcome 与熔断同时失效
                async with asyncio.timeout(self.LLM_CALL_TIMEOUT_SECONDS):
                    response = await model.call(prompt)
                response_text = response.content if hasattr(response, "content") else str(response)
                return response_text, {"error_type": None, "attempts": attempts}
            except TimeoutError:
                error_type = "timeout"
                exc: Exception = TimeoutError(f"LLM 调用超过 {self.LLM_CALL_TIMEOUT_SECONDS:.0f}s 未响应")
            except Exception as call_exc:
                error_type = self._classify_llm_error(call_exc)
                exc = call_exc
            if error_type not in self.PROVIDER_ERROR_TYPES or attempts >= max_attempts:
                logger.warning(f"LLM 调用失败（{error_type}，不再重试）: {exc}")
                return None, {"error_type": error_type, "attempts": attempts}
            backoff = self.RETRY_BACKOFF_BASE_SECONDS * (2 ** (attempts - 1))
            logger.warning(f"LLM provider 类错误（{error_type}），{backoff:.0f}s 后重试 ({attempts}/{self.PROVIDER_RETRY_MAX}): {exc}")
            await asyncio.sleep(backoff)
        return None, {"error_type": "other", "attempts": attempts}  # pragma: no cover

    async def _try_structured_call(self, adapter, prompt: str) -> dict[str, Any] | None:
        """[pisuan-custom] spec-W1 P1-1a：langchain 结构化输出调用（一次尝试不重试；
        失败返回 None 交 prompt 通道——provider 能力协商，非错误掩盖，降级必有 WARNING 日志）"""
        try:
            async with asyncio.timeout(self.LLM_CALL_TIMEOUT_SECONDS):
                data = await adapter.model.with_structured_output(GeneralizedTemplate).ainvoke(prompt)
            return data.model_dump() if hasattr(data, "model_dump") else dict(data)
        except Exception as exc:
            logger.warning(f"结构化输出通道不可用（model={adapter.model_name}），降级 prompt 通道: {exc}")
            return None

    async def _generalize_text_tracked(
        self, text: str, chapter_hint: str = "", prompt: str | None = None
    ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """带 StepOutcome 台账的单段泛化（[pisuan-custom] ETL P0-1）

        Returns:
            (模板结果, outcome)；outcome = {"status": "success"|"fallback"|"error",
            "error_type": str | None, "attempts": int, "channel": "prompt"|"structured"}
            status=success -> 规范化模板结果；fallback -> 兜底结果（metadata.fallback=True）；
            error -> 模板结果为 None（不产出兜底垃圾，交由熔断/断点续跑处理）
        """
        if not prompt:
            # P0-4：与 _PROMPT_DEFAULTS 合并为单一模板源（原内联第三版提示词的 f-string
            # 会把 {{}} 塌缩成单括号，与库层模板契约冲突，已删除）
            prompt = self._render_prompt(
                self._PROMPT_DEFAULTS["template"],
                content=text,
                schema_text="",
                chapter_hint=chapter_hint,
                domain_label="",
            )

        try:
            from pisuan.modules.models.chat import select_model

            model = select_model(model_spec=(await system_options.get())["default_model"])
        except Exception as exc:
            logger.warning(f"泛化模型初始化失败: {exc}")
            return None, {"status": "error", "error_type": self._classify_llm_error(exc), "attempts": 1}

        # [pisuan-custom] spec-W1 P1-1a：结构化输出通道（词表由 GeneralizedSlot Literal 闭合）
        channel = "prompt"
        if self._structured_support.get(model.model_name, True):
            structured = await self._try_structured_call(model, prompt)
            if structured is not None:
                self._structured_support[model.model_name] = True
                # model_dump() 会物化所有默认字段，但模型省略 generalized 时该 key 值为 ""，
                # 兜底网须与 prompt 通道（result.setdefault）同语义：空值即回填原文截断
                if not structured.get("generalized"):
                    structured["generalized"] = text[:500] + "..."
                result = self._normalize_template_response(structured)
                return result, {"status": "success", "error_type": None, "attempts": 1, "channel": "structured"}
            self._structured_support[model.model_name] = False

        logger.debug(f"泛化调用模型={model.model_name}, prompt长度={len(prompt)}字符")
        response_text, call_meta = await self._call_llm_with_retry(model, prompt)
        total_attempts = call_meta["attempts"]
        if response_text is None:
            return None, {
                "status": "error",
                "error_type": call_meta["error_type"],
                "attempts": total_attempts,
                "channel": channel,
            }

        # provider 已响应；JSON 解析失败再试 1 次（解析层问题，不计熔断）
        for parse_attempt in range(1 + self.JSON_RETRY_MAX):
            try:
                last_error_type = "json_parse"
                json_match = re.search(r"\{[\s\S]*\}", response_text)
                if not json_match:
                    raise ValueError("响应中未找到 JSON 对象")
                result = json.loads(json_match.group())
                if not self._is_valid_generalized_payload(result):
                    last_error_type = "schema_invalid"
                    keys = sorted(result) if isinstance(result, dict) else type(result).__name__
                    raise ValueError(f"泛化响应缺少 generalized 或 slots 非对象数组: keys={keys}")
                result.setdefault("metadata", {"chapter": chapter_hint, "tags": []})
                return self._normalize_template_response(result), {
                    "status": "success",
                    "error_type": None,
                    "attempts": total_attempts,
                    "channel": channel,
                }
            except Exception as exc:
                if parse_attempt >= self.JSON_RETRY_MAX:
                    break
                logger.warning(f"泛化响应不合法（{last_error_type}），重试 1 次 (chapter={chapter_hint}): {exc}")
                response_text, retry_meta = await self._call_llm_with_retry(model, prompt)
                total_attempts += retry_meta["attempts"]
                if response_text is None:
                    return None, {
                        "status": "error",
                        "error_type": retry_meta["error_type"],
                        "attempts": total_attempts,
                        "channel": channel,
                    }

        return self._generalize_fallback(text, chapter_hint), {
            "status": "fallback",
            "error_type": last_error_type,
            "attempts": total_attempts,
            "channel": channel,
        }

    @staticmethod
    def _is_valid_generalized_payload(result: Any) -> bool:
        """判断 prompt 通道响应是否符合泛化契约：generalized 非空，slots 必须是对象数组。"""
        if not isinstance(result, dict):
            return False
        generalized = result.get("generalized")
        if not isinstance(generalized, str) or not generalized.strip():
            return False
        slots = result.get("slots", [])
        return isinstance(slots, list) and all(isinstance(slot, dict) for slot in slots)

    def _normalize_template_response(self, response: dict[str, Any]) -> dict[str, Any]:
        """规范化模板泛化响应，确保插槽名称符合命名规则（参考源系统 pipeline.py）

        该方法会：
        1. 验证和修正所有插槽的名称
        2. 更新 generalized 文本中的插槽占位符
        3. 确保插槽信息完整（包含 type, attribute 字段）
        4. 统一使用中文插槽名称
        """
        if not response:
            return response

        generalized = response.get("generalized", "")
        slots = response.get("slots", [])

        response.setdefault("summary", "")
        response.setdefault("key_points", [])

        # [pisuan-custom] W3：L2 归属建议收敛——非法值置 None（无证据），空白 region 视为未产出
        if response.get("scope") not in (None, "universal", "regional", "project"):
            response["scope"] = None
        if response.get("region") is not None and not str(response["region"]).strip():
            response["region"] = None

        if not slots:
            return response

        # 规范化每个插槽
        slot_mapping: dict[str, str] = {}  # 旧名称 -> 新名称的映射

        normalized_slots = []
        # slot type 兜底校验（spec-W1 闭式词表；强转计数上浮至 metadata）
        _valid_types = set(self.VALID_SLOT_TYPES)
        coerced = 0
        for slot in slots:
            if not isinstance(slot, dict):
                continue

            old_name = slot.get("name", "")
            if not old_name:
                continue

            # 规范化插槽名称
            new_name = self._normalize_slot_name(old_name, slot)

            # 如果名称发生变化，记录映射
            if new_name != old_name:
                slot_mapping[old_name] = new_name
                logger.debug(f"规范化插槽名称: {old_name} -> {new_name}")

            # 更新插槽信息
            normalized_slot = {
                "name": new_name,
                "description": slot.get("description", ""),
                "suggested_source": slot.get("suggested_source", ""),
            }

            # 如果原响应包含 type 和 attribute，保留它们
            if "type" in slot:
                normalized_slot["type"] = slot["type"]
                if normalized_slot["type"] not in _valid_types:
                    normalized_slot["type"] = "parameter"
                    coerced += 1
            else:
                normalized_slot.setdefault("type", "parameter")
            if "attribute" in slot:
                normalized_slot["attribute"] = slot["attribute"]
            if "value" in slot:
                normalized_slot["value"] = slot["value"]

            # enum 类型必须有 vocabulary
            if normalized_slot["type"] == "enum" and not normalized_slot.get("vocabulary"):
                normalized_slot["vocabulary"] = slot.get("vocabulary", [])

            normalized_slots.append(normalized_slot)

        if coerced:
            response.setdefault("metadata", {})["slot_type_coerced"] = coerced

        # 更新 generalized 文本中的插槽占位符
        if slot_mapping and generalized:
            for old_name, new_name in slot_mapping.items():
                # 替换 {{old_name}} 为 {{new_name}}（双层大括号）
                generalized = generalized.replace(f"{{{{{old_name}}}}}", f"{{{{{new_name}}}}}")
                # 兼容处理：如果 LLM 返回了单花括号格式，也转换为双层大括号
                generalized = generalized.replace(f"{{{old_name}}}", f"{{{{{new_name}}}}}")

        # 确保所有插槽都使用双层大括号格式
        # 将任何单花括号格式的插槽转换为双层大括号
        if generalized:
            # 匹配单花括号格式的插槽：{SlotName} 或 {中文名称}（排除已经是双层大括号的）
            # 使用负向前瞻确保不匹配已经是双层大括号的情况
            # 支持中文字符、英文字母、数字、下划线的组合
            single_brace_pattern = re.compile(r"(?<!\{)\{([A-Za-z_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff]*)\}(?!\})")
            generalized = single_brace_pattern.sub(r"{{\1}}", generalized)

            # 将模板中的英文插槽名称转换为中文
            # 遍历所有规范化后的插槽，如果模板中还有英文名称，替换为中文
            for slot in normalized_slots:
                slot_name = slot.get("name", "")
                if slot_name:
                    # 检查插槽名称是否是英文格式（包含下划线且没有中文字符）
                    if "_" in slot_name and not any("\u4e00" <= char <= "\u9fff" for char in slot_name):
                        # 如果插槽名称是英文格式，转换为中文
                        chinese_name = self._convert_english_slot_to_chinese(slot_name, slot)
                        if chinese_name != slot_name:
                            # 更新插槽名称
                            slot["name"] = chinese_name
                            # 替换模板中的插槽名称（处理带下划线后缀的情况）
                            slot_name_clean = slot_name.rstrip("_")
                            chinese_name_clean = chinese_name.rstrip("_")
                            # 替换标准格式
                            generalized = generalized.replace(f"{{{{{slot_name_clean}}}}}", f"{{{{{chinese_name_clean}}}}}")
                            generalized = generalized.replace(f"{{{slot_name_clean}}}", f"{{{{{chinese_name_clean}}}}}")
                            # 处理带下划线后缀的情况（如 {{Location_Region}}_）
                            if slot_name.endswith("_"):
                                generalized = generalized.replace(f"{{{{{slot_name}}}}}", f"{{{{{chinese_name_clean}}}}}")
                                generalized = generalized.replace(f"{{{slot_name}}}", f"{{{{{chinese_name_clean}}}}}")

            # 再次扫描模板，查找所有英文格式的插槽并转换为中文
            # 匹配双层大括号中的英文插槽名称（包括带下划线后缀的情况）
            english_slot_pattern = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}(_)?")
            matches = english_slot_pattern.findall(generalized)
            for match_tuple in matches:
                match = match_tuple[0] if isinstance(match_tuple, tuple) else match_tuple
                if "_" in match and not any("\u4e00" <= char <= "\u9fff" for char in match):
                    # 尝试转换为中文
                    chinese_name = self._convert_english_slot_to_chinese(match, None)
                    if chinese_name != match:
                        # 替换模板中的插槽
                        generalized = generalized.replace(f"{{{{{match}}}}}", f"{{{{{chinese_name}}}}}")
                        # 处理带下划线后缀的情况（如 {{Location_Region}}_）
                        if match.endswith("_"):
                            generalized = generalized.replace(f"{{{{{match}}}}}", f"{{{{{chinese_name}}}}}")

        # 更新响应
        response["generalized"] = generalized
        response["slots"] = normalized_slots

        return response

    def _normalize_slot_name(self, slot_name: str, slot_info: dict | None = None) -> str:
        """规范化插槽名称，统一使用中文（参考源系统 pipeline.py）

        命名规则：
        - 统一使用中文名称，格式为：{{中文名称}}
        - 如果输入是英文或下划线分隔的格式，转换为对应的中文名称
        - 如果已经是中文，直接返回
        """
        if not slot_name:
            return "未知值"

        # 移除可能的空格和特殊字符，去除末尾的下划线
        slot_name = slot_name.strip().rstrip("_")

        # 如果已经是中文名称（包含中文字符），直接返回
        if any("\u4e00" <= char <= "\u9fff" for char in slot_name):
            # 如果包含下划线，检查是否是混合格式（中英文混合）
            if "_" in slot_name:
                # 检查是否包含英文部分
                parts = slot_name.split("_")
                has_english = any(part and not any("\u4e00" <= char <= "\u9fff" for char in part) for part in parts)
                if has_english:
                    # 如果是混合格式，尝试转换
                    return self._convert_english_slot_to_chinese(slot_name, slot_info)
            # 纯中文，直接返回
            return slot_name

        # 如果是英文或下划线分隔的格式，转换为中文
        return self._convert_english_slot_to_chinese(slot_name, slot_info)

    def _convert_english_slot_to_chinese(self, slot_name: str, slot_info: dict | None = None) -> str:
        """将英文插槽名称转换为中文名称（参考源系统 pipeline.py）

        Args:
            slot_name: 英文插槽名称（可能包含下划线）
            slot_info: 插槽信息字典

        Returns:
            str: 中文插槽名称
        """
        # 英文到中文的映射表（扩展版）
        english_to_chinese = {
            # 项目相关
            "ProjectName": "项目名称",
            "ProjectName_Name": "项目名称",
            "Project_Name": "项目名称",
            "ProjectNameName": "项目名称",
            # 位置相关
            "Location": "位置",
            "Location_Region": "行政区域",
            "LocationRegion": "行政区域",
            "Location_Name": "位置名称",
            "LocationName": "位置名称",
            "Location_Area": "位置区域",
            # 产能相关
            "Capacity": "产能",
            "Capacity_Value": "产能数值",
            "CapacityValue": "产能数值",
            "Capacity_Unit": "产能单位",
            "CapacityUnit": "产能单位",
            # 距离相关
            "Distance": "距离",
            "Distance_Value": "距离数值",
            "DistanceValue": "距离数值",
            "Distance_Unit": "距离单位",
            "DistanceUnit": "距离单位",
            "Distance_To_Protected_Area": "距离保护目标",
            "DistanceToProtectedArea": "距离保护目标",
            # 保护目标相关
            "TargetName": "保护目标名称",
            "Protected_Area_Name": "保护目标名称",
            "ProtectedAreaName": "保护目标名称",
            "Target_Name": "保护目标名称",
            "TargetNameName": "保护目标名称",
            # 面积相关
            "Area": "面积",
            "Area_Value": "面积数值",
            "AreaValue": "面积数值",
            "Area_Unit": "面积单位",
            "AreaUnit": "面积单位",
            # 时间相关
            "Time": "时间",
            "Time_Value": "时间数值",
            "TimeValue": "时间数值",
            "Time_Unit": "时间单位",
            "TimeUnit": "时间单位",
            # 判定相关
            "Judgment": "判定",
            "Judgment_Conclusion": "判定结论",
            "JudgmentConclusion": "判定结论",
            "Judgment_Result": "判定结果",
            "JudgmentResult": "判定结果",
            # 沉陷相关
            "Subsidence_Influence_Radius": "沉陷影响半径",
            "SubsidenceInfluenceRadius": "沉陷影响半径",
            # 相对方向
            "Relative_Direction": "相对方向",
            "RelativeDirection": "相对方向",
            # 其他常见插槽
            "Value": "数值",
            "Unit": "单位",
            "Name": "名称",
            "Type": "类型",
            "Region": "区域",
            "Conclusion": "结论",
        }

        # 先尝试直接匹配
        if slot_name in english_to_chinese:
            return english_to_chinese[slot_name]

        # 如果包含下划线，尝试分段匹配
        if "_" in slot_name:
            parts = slot_name.split("_")
            # 尝试组合匹配
            if len(parts) >= 2:
                # 尝试匹配完整名称
                full_name = "_".join(parts)
                if full_name in english_to_chinese:
                    return english_to_chinese[full_name]

                # 尝试匹配各个部分
                chinese_parts = []
                for part in parts:
                    if part in english_to_chinese:
                        chinese_parts.append(english_to_chinese[part])
                    else:
                        # 如果无法匹配，尝试从描述中推断
                        if slot_info and slot_info.get("description"):
                            # 使用描述作为中文名称
                            desc = slot_info.get("description", "")
                            if desc:
                                return desc
                        chinese_parts.append(part)

                if chinese_parts:
                    # 组合中文部分，去除重复
                    result = "".join(chinese_parts)
                    return result if result else slot_name

        # 如果无法转换，尝试从描述中获取
        if slot_info:
            description = slot_info.get("description", "")
            if description:
                return description

        # 如果仍然无法转换，返回原名称（可能是中文或特殊格式）
        return slot_name

    def _format_schema_variables(self, variables: list[dict[str, Any]]) -> str:
        """格式化实体变量为提示词文本"""
        lines = []
        for item in variables:
            lines.append(self._format_schema_variable_line(item))
        return "\n".join(lines) if lines else "无特定 Schema 变量，请根据文本内容自动识别"

    @staticmethod
    def _format_schema_variable_line(item: dict[str, Any]) -> str:
        key = str(item.get("key") or "").strip()
        dtype = str(item.get("data_type") or "")
        label = str(item.get("label") or "") or key
        prompt = str(item.get("prompt") or "")
        return f"- {key} ({dtype}): {label}；提取提示：{prompt}"

    @classmethod
    def _build_entity_pool_groups(
        cls,
        entity_variable_pool: list[list[dict[str, Any]]],
        entity_synonyms: dict[str, list[str]] | None = None,
    ) -> list[tuple[str, list[str], set[str]]]:
        """变量池 → [(实体名, [prompt 行], 命名字符集)]；泛化名进 GENERIC 停用表。

        字符集 = 实体名 ∪ 实体级 synonyms 字符，用于段落相关度匹配（方案 C）：
        覆盖率 ≥ CHAR_OVERLAP_THRESHOLD 视为相关——别名让「沉陷」这类短核心词
        直接命中复合名实体（生态影响与沉陷）。
        """
        syn_map = entity_synonyms or {}
        groups: list[tuple[str, list[str], set[str]]] = []
        for ent_vars in entity_variable_pool or []:
            if not ent_vars:
                continue
            name = str(ent_vars[0].get("label") or "").split(".", 1)[0].strip()
            if len(name) < 2 or name in cls.GENERIC_ENTITY_NAMES:
                continue
            chars = set(name)
            for syn in syn_map.get(name) or []:
                chars |= set(syn.strip())
            groups.append((name, [cls._format_schema_variable_line(v) for v in ent_vars], chars))
        return groups

    @classmethod
    def _compose_para_schema_lines(
        cls,
        match_text: str,
        pool_groups: list[tuple[str, list[str], set[str]]],
        base_lines: list[str],
        limit: int,
    ) -> str:
        """段落相关度词表（方案 C）：命中 ≥2 个实体名字符且覆盖率 ≥ 阈值的实体优先
        （主排序命中数降序、辅排序覆盖率降序、每实体至多 6 条），基线轮转词表补足预算；
        总条数不超过 limit。"""
        text_chars = set(match_text)
        scored = []
        for name, lines, chars in pool_groups:
            hits = len(chars & text_chars)
            # 主排序：命中字符数（长复合名命中学多更相关）；辅排序：覆盖率（短名不靠一字命中上位）
            if hits >= 2 and hits / len(chars) >= cls.CHAR_OVERLAP_THRESHOLD:
                scored.append((hits, hits / len(chars), name, lines))
        scored.sort(key=lambda t: (-t[0], -t[1], t[2]))
        selected: list[str] = []
        seen: set[str] = set()

        def _push(line: str) -> bool:
            """返回是否已达预算上限。"""
            if line not in seen:
                seen.add(line)
                selected.append(line)
            return len(selected) >= limit

        for _, _, _, lines in scored[:12]:
            for line in lines[:6]:
                if _push(line):
                    return "\n".join(selected)
        for line in base_lines:
            if _push(line):
                break
        if not selected:
            return "无特定 Schema 变量，请根据文本内容自动识别"
        return "\n".join(selected)

    async def _load_entity_variable_pool(self, domain_code: str | None) -> tuple[list[list[dict[str, Any]]], dict[str, list[str]]]:
        """加载全部实体的变量池与实体级同义词表。

        变量池：外层按分类字典序+实体名排序，内层 required 优先；供
        generalize_paragraphs 做段落相关度注入（方案 C）。同义词表
        {实体名: [别名]} 并入相关度字符集——别名让短核心词直接命中复合名实体。
        属性级 synonyms 并入每条变量的提取提示（「别名 A/B」）。
        与 _load_entity_schema_variables 共享同一原料。
        """
        if not domain_code:
            return [], {}
        from pisuan.modules.domain_factory.repositories.domain_entity_category_repository import DomainEntityCategoryRepository
        from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository

        try:
            repo = DomainEntityRepository()
            entities = await repo.list_all(domain_code=domain_code)
            category_rank = await DomainEntityCategoryRepository().rank_map()
        except Exception as e:
            logger.warning(f"[phase4] 加载实体属性失败 {domain_code}: {e}")
            return [], {}
        entities.sort(key=lambda e: (category_rank.get(e.get("category"), 10**6), e.get("name_cn") or ""))
        per_entity: list[list[dict[str, Any]]] = []
        entity_synonyms: dict[str, list[str]] = {}
        for e in entities:
            ek = e.get("entity_key", "")
            ent_name = e.get("name_cn", "") or ek
            ent_syns = [str(s or "").strip() for s in (e.get("synonyms") or []) if str(s or "").strip()]
            if ent_syns:
                entity_synonyms[ent_name] = ent_syns[:5]
            props = e.get("properties", []) or []
            items = list(props.items()) if isinstance(props, dict) else list(enumerate(props))
            prop_list: list[tuple[int, dict[str, Any]]] = []
            for pk, pv in items:
                if not isinstance(pv, dict):
                    continue
                prop_key = pk if isinstance(props, dict) else (pv.get("key") or "")
                name_cn = (pv.get("name_cn") or prop_key or "").strip()
                if not name_cn:
                    continue
                unit = pv.get("unit")
                hint = pv.get("extraction_hint") or (f"单位 {unit}" if unit else "")
                prop_syns = [str(s or "").strip() for s in (pv.get("synonyms") or []) if str(s or "").strip()]
                if prop_syns:
                    hint = (f"{hint}；" if hint else "") + "别名 " + "/".join(prop_syns[:3])
                prop_list.append(
                    (
                        0 if pv.get("required") else 1,
                        {
                            "key": f"{ek}.{prop_key}" if ek and prop_key else (prop_key or name_cn),
                            "data_type": pv.get("value_type", ""),
                            "label": f"{ent_name}.{name_cn}",
                            "prompt": hint,
                        },
                    )
                )
            if prop_list:
                prop_list.sort(key=lambda t: t[0])
                per_entity.append([v for _, v in prop_list])
        return per_entity, entity_synonyms

    async def _load_entity_schema_variables(self, domain_code: str | None, max_items: int | None = None) -> list[dict[str, Any]]:
        """Phase 4：加载领域实体属性作为泛化 Schema 变量提示（基线词表）。

        让泛化 LLM 优先按已有实体属性名提取 slot（自上而下收敛），而非完全自由提取。
        实体库扩容后（293 实体、7000+ 属性）max_items 预算（默认 200，控制 token 成本）按「实体轮转」分配：
        第一轮每实体注入 1 条属性保证覆盖面，预算未满则第二轮各补第 2 条，依此往复——
        避免排序靠前的实体独占全部名额（旧实现线性遍历，project_basic 头部一发吃满 60）。
        轮内属性排序 required 优先；实体排序按分类字典 sort_order → 实体 name_cn
        （业务优先级决定谁先进第一轮）。
        返回 _format_schema_variables 所需的 {key, data_type, label, prompt} 格式。
        """
        per_entity, _ = await self._load_entity_variable_pool(domain_code)
        return self._round_robin_schema_budget(per_entity, max_items or self.SCHEMA_VARIABLE_BUDGET)

    @staticmethod
    def _round_robin_schema_budget(per_entity: list[list[dict[str, Any]]], max_items: int) -> list[dict[str, Any]]:
        """按实体轮转取变量：第 n 轮各实体出第 n 条属性，直到 max_items 或耗尽。"""
        variables: list[dict[str, Any]] = []
        round_idx = 0
        while len(variables) < max_items:
            took = False
            for lst in per_entity:
                if len(variables) >= max_items:
                    break
                if round_idx < len(lst):
                    variables.append(lst[round_idx])
                    took = True
            if not took:
                break
            round_idx += 1
        return variables

    def _generalize_fallback(self, text: str, domain_label: str = "") -> dict[str, Any]:
        """泛化失败时的回退方法"""
        return {
            "original": text,
            "generalized": re.sub(r"\d+(?:\.\d+)?", "{{数值}}", text, count=1),
            "slots": [{"name": "数值", "type": "NumericValue", "description": "自动抽取数值", "suggested_source": "文本推断"}],
            "metadata": {"chapter": "", "tags": [domain_label] if domain_label else [], "fallback": True},
        }

    async def get_task_detail(self, task_id: str) -> dict[str, Any] | None:
        task = await self.repo.get_task_with_domain(task_id)
        if not task:
            return None

        domain = await self.repo.get_domain_by_id(task.domain_id)
        domain_code = domain.code if domain else None
        variables = await self._get_extraction_variables(domain_code)

        return {
            "id": task.id,
            "file_name": task.file_name,
            "storage_path": task.storage_path,
            "domain": domain.code if domain else None,
            "domain_label": domain.name if domain else None,
            "document_type": task.document_type or "",
            "report_type_code": task.report_type_code or "",
            "status": task.status,
            "ai_confidence": task.ai_confidence,
            "uploaded_at": utc_isoformat(task.created_at),
            "uploaded_by": task.uploaded_by,
            "reviewer": task.reviewer,
            "committed_at": utc_isoformat(task.committed_at),
            "error_message": task.error_message,
            "form_schema": _build_form_schema(variables, task.form_schema_snapshot),
            "base_info": task.base_info or {},
            "structured_blocks": task.structured_blocks or [],
            "template": task.template_payload or {},
            "template_metadata": task.template_metadata,
            "source_paragraphs": task.source_paragraphs or [],
            "raw_markdown": task.raw_markdown,
            "raw_html": getattr(task, "raw_html", None),
            "ingest_task_id": task.ingest_task_id,
            "knowledge_base_id": task.knowledge_base_id,
            "project_name": task.project_name,
            "region_label": task.region_label,
            "region_key": task.region_key,
            "scope": task.scope,
        }

    async def validate_task(self, task_id: str) -> dict[str, Any]:
        """对任务执行 PreCommitValidator + SlotValidationService 校验，返回结构化报告并写入 DB。

        纯只读操作，不修改任务状态，用户可在提交前反复调用。
        """
        from pisuan.modules.domain_factory.services.pre_commit_validator import PreCommitValidator
        from pisuan.modules.domain_factory.services.slot_validation_service import SlotValidationService

        task_detail = await self.get_task_detail(task_id)
        if not task_detail:
            return {"error": "任务不存在", "task_id": task_id}

        paragraphs = task_detail.get("source_paragraphs", [])

        # ---- L1: PreCommitValidator ----
        validator = PreCommitValidator()
        pre_result = await validator.validate(task_detail)
        errors = [{"type": "pre_commit", "message": msg} for msg in pre_result.errors]
        warnings = [{"type": "pre_commit", "message": msg} for msg in pre_result.warnings]

        # ---- L2: SlotValidationService ----
        try:
            svc = SlotValidationService()
            paragraph_slots = [
                {
                    "paragraph_id": p.get("id", ""),
                    "slots": (p.get("template") or {}).get("slots", []),
                }
                for p in paragraphs
                if p.get("classify_type") in DomainFactoryService._PROSE_TYPES and isinstance(p.get("template"), dict)
            ]
            if paragraph_slots:
                val_report = await svc.validate_slots(paragraph_slots, {})
                for c in val_report.get("conflicts", []):
                    warnings.append(
                        {
                            "type": "slot_entity_conflict",
                            "slot_name": c.get("slot_name", ""),
                            "message": c.get("message", ""),
                            "paragraph_ids": c.get("paragraph_ids", []),
                        }
                    )
                if val_report.get("warnings", 0) > 0:
                    warnings.append(
                        {
                            "type": "slot_type_warning",
                            "message": f"{val_report['warnings']} 个 slot-entity 类型不一致",
                        }
                    )
        except Exception as e:
            warnings.append({"type": "slot_validation_error", "message": f"slot 校验异常: {e}"})

        # 组装报告
        report = {
            "passed": len(errors) == 0,
            "summary": {
                "total_errors": len(errors),
                "total_warnings": len(warnings),
                "total_paragraphs": len(paragraphs),
                "prose_paragraphs": sum(1 for p in paragraphs if p.get("classify_type") in DomainFactoryService._PROSE_TYPES),
                "checked_at": None,  # 前端填充
            },
            "errors": errors,
            "warnings": warnings,
        }

        # 写入 DB
        from datetime import datetime

        report["summary"]["checked_at"] = datetime.now(UTC).isoformat()
        await self.repo.update_task(task_id, {"validation_report": report})

        return report

    async def list_pending_tasks(self, domain_code: str | None = None) -> list[dict[str, Any]]:
        domain_id = None
        if domain_code:
            domain = await self.repo.get_domain_by_code(domain_code)
            if domain:
                domain_id = domain.id
        tasks = await self.repo.list_pending_tasks(domain_id)
        return tasks

    async def list_history_tasks(self, domain_code: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        domain_id = None
        if domain_code:
            domain = await self.repo.get_domain_by_code(domain_code)
            if domain:
                domain_id = domain.id
        tasks = await self.repo.list_history_tasks(domain_id, limit)
        return tasks

    async def update_task_form_data(self, task_id: str, form_data: dict[str, Any]) -> dict[str, Any] | None:
        task = await self.repo.get_task_with_domain(task_id)
        if not task:
            return None

        base_info = dict(task.base_info or {})
        base_info.update(form_data)

        update_data = {"base_info": base_info}
        if task.status == "UPLOADED":
            update_data["status"] = "EXTRACTING"

        updated_task = await self.repo.update_task(task_id, update_data)
        return updated_task.to_summary_dict() if updated_task else None

    async def save_task_step(self, task_id: str, step_data: dict[str, Any]) -> dict[str, Any] | None:
        task = await self.repo.get_task_with_domain(task_id)
        if not task:
            return None

        update_fields = {}

        # 处理分步骤数据
        step = step_data.get("step")
        payload = step_data.get("payload", step_data)

        if step == "basic":
            # 基础信息
            if "payload" in step_data:
                update_fields["base_info"] = step_data["payload"]
            else:
                update_fields.update(step_data)
        elif step == "structured":
            # 结构化数据
            structured_blocks = payload.get("structured_blocks") if isinstance(payload, dict) else None
            source_paragraphs = payload.get("source_paragraphs") if isinstance(payload, dict) else None
            if structured_blocks is not None:
                update_fields["structured_blocks"] = structured_blocks
            if source_paragraphs is not None:
                update_fields["source_paragraphs"] = source_paragraphs
        elif step == "template":
            # 模板数据
            template = payload if isinstance(payload, dict) else {"template": payload}
            update_fields["template_payload"] = template.get("template")
            update_fields["template_metadata"] = template.get("metadata", template.get("template_metadata"))
        else:
            # 通用更新
            for field_name in [
                "base_info",
                "structured_blocks",
                "template_payload",
                "form_schema_snapshot",
                "source_paragraphs",
                "raw_markdown",
                "template_metadata",
                "ai_confidence",
                "status",
                "error_message",
            ]:
                if field_name in step_data:
                    update_fields[field_name] = step_data[field_name]

        if "confidence" in step_data:
            update_fields["ai_confidence"] = step_data["confidence"]

        updated_task = await self.repo.update_task(task_id, update_fields)
        return updated_task.to_summary_dict() if updated_task else None

    async def commit_task(self, task_id: str, reviewer: str | None = None, knowledge_base_id: str | None = None) -> dict[str, Any] | None:
        task = await self.repo.get_task_with_domain(task_id)
        if not task:
            return None

        # 与 TASK_STATUS_EDGES 同宽：仅持有 →INGESTING 合法边的状态可发起（WAITING_REVIEW→INGESTING
        # 提交入口；COMMIT_*→INGESTING 同边族），其余状态误发起直接拒绝、不在 worker 侧白耗
        # durable 任务（路由层捕获 ValueError 返回前端）
        if task.status not in ("WAITING_REVIEW", "COMMITTED", "COMMIT_PARTIAL", "COMMIT_FAILED"):
            raise ValueError(f"任务当前状态（{task.status}）不允许发起入库，请先完成解析审核流程")

        if knowledge_base_id:
            await self.repo.assert_kb_attribution_compatible(
                knowledge_base_id,
                task_id=task_id,
                region_key=getattr(task, "region_key", None),
                scope=getattr(task, "scope", None),
                project_name=getattr(task, "project_name", None),
            )

        # 生成入库任务ID（确定性：对齐 reingest_{task_id}，重复发起同 key 幂等）
        ingest_task_id = f"ingest_{task_id}"

        # 注册入库流水线到任务中心，异步执行
        try:
            await enqueue_domain_factory_job(
                name=f"知识工厂入库: {task.file_name}",
                job_type="domain_factory_ingest",
                payload={
                    "task_id": task_id,
                    "domain_factory_task_id": task_id,
                    "knowledge_base_id": knowledge_base_id,
                    "file_name": task.file_name,
                    "reviewer": reviewer,
                    "ingest_task_id": ingest_task_id,
                },
            )
            logger.info(f"已注册入库任务到任务中心: {task_id}")
        except Exception as e:
            logger.warning(f"注册入库任务失败: {task_id}")
            # C-3 同款兜底：不再静默返回 success+死 ingest_task_id；状态不动（发起侧零状态副作用），
            # error_message 留痕 + 向上抛由路由层转可读错误
            await self.repo.update_task(task_id, {"error_message": f"入库任务注册失败，请稍后重试: {e}"})
            raise ValueError(f"入库任务注册失败，请稍后重试: {e}") from e

        result = task.to_summary_dict() if task else None
        if result:
            result["ingest_task_id"] = ingest_task_id
        return result

    async def _upload_original_to_minio(self, kb_id: str, file_id: str, storage_path: str, file_name: str) -> tuple[str, int]:
        """上传原文件到 MinIO(documents 桶),供 KB 预览/下载。返回 (url, size_bytes);失败返回 ("", 0)。"""
        try:
            from pisuan.infrastructure.minio.client import aupload_file_to_minio, get_minio_client

            p = Path(storage_path)
            if not storage_path or not p.exists():
                return "", 0
            data = await asyncio.to_thread(p.read_bytes)
            minio_client = get_minio_client()
            bucket = minio_client.KB_BUCKETS["documents"]
            await asyncio.to_thread(minio_client.ensure_bucket_exists, bucket)
            ext = Path(file_name).suffix.lower() or ".bin"
            object_name = f"{kb_id}/upload/{file_id}{ext}"
            url = await aupload_file_to_minio(bucket, object_name, data)
            return url, len(data)
        except Exception as e:
            logger.warning(f"原文件上传 MinIO 失败(不阻断入库): {e}")
            return "", 0

    def _normalize_report_type_for_graph(self, report_type: str) -> str:
        """ETL 入图谱前归一化 report_type('通用'→'eia_report')。"""
        from pisuan.modules.domain_factory.repositories.domain_factory_repository import _normalize_report_type

        normalized = _normalize_report_type(report_type or "")
        return normalized if normalized else (report_type or "")

    async def _load_entity_relation_rules(self) -> dict[str, dict]:
        """读实体构建器维护的关系推理规则，供图谱构建阶段求值。"""
        from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository

        rows = await DomainEntityRepository().list_all(domain_code=GENERAL_DOMAIN_CODE)
        return {
            row["entity_key"]: {
                "name": row.get("name_cn") or row["entity_key"],
                "category": row.get("category") or "",
                "rules": row.get("relation_rules") or [],
            }
            for row in rows
            if row.get("relation_rules")
        }

    def _dedup_templates_by_hash(self, templates: list[dict]) -> list[dict]:
        """按 text_pattern 去重, source_count 累加。"""
        seen: dict[str, dict] = {}
        for t in templates:
            pattern = t.get("text_pattern", "")
            if pattern in seen:
                seen[pattern]["source_count"] = seen[pattern].get("source_count", 1) + 1
            else:
                t["source_count"] = 1
                seen[pattern] = t
        return list(seen.values())

    async def _merge_cross_report_knowledge(self, task_detail: dict) -> dict:
        """合并当前报告知识到标准13章(聚合 key_points/regulations + 提取大纲模板 content_contract)。"""
        import json

        from pisuan.modules.domain_factory.services.graph_builder import GraphBuilder

        domain = GENERAL_DOMAIN_CODE  # 去领域化：历史任务行 domain 不再透传入图谱
        report_type = self._normalize_report_type_for_graph(task_detail.get("report_type_code") or "eia_report")
        attribution = await self.repo.resolve_attribution_key(
            task_detail.get("knowledge_base_id"),
            task_detail.get("region_key"),
            task_detail.get("scope"),
            task_detail.get("project_name"),
        )
        outline_id = f"OUTLINE_{domain}_{report_type}"
        if attribution:
            outline_id = f"{outline_id}_{attribution}"
        std_prefix = f"CH_{domain}_{report_type}_std_"
        builder = GraphBuilder()
        merged_count = 0
        try:
            driver = builder._get_driver()
            if driver is None:
                return {"status": "skipped", "reason": "no graph driver"}
            with driver.session() as session:
                for order in range(1, 14):
                    std_id = f"CH_{domain}_{report_type}_std_{order}"

                    # 1. 聚合 key_points
                    result = session.run(
                        """
                        MATCH (seed:ChapterTemplate {id: $std_id})
                        OPTIONAL MATCH (dol:DomainOutline {id: $outline_id})-[:HAS_CHAPTER]->(candidate:ChapterTemplate)
                        WHERE candidate.canonical_chapter_key = seed.canonical_chapter_key
                          AND candidate.level = seed.level
                          AND candidate.id <> seed.id
                        WITH seed, candidate
                        ORDER BY candidate.id
                        LIMIT 1
                        WITH coalesce(candidate, seed) AS std
                        OPTIONAL MATCH (std)-[:HAS_CHILD*1..3]->(sub:ChapterTemplate)
                        WHERE sub.key_points IS NOT NULL
                        WITH std, collect(DISTINCT sub.key_points) AS all_kp,
                             collect(DISTINCT sub.regulations) AS all_reg
                        RETURN std.id AS node_id, all_kp, all_reg
                        """,
                        std_id=std_id,
                        outline_id=outline_id,
                    )
                    rec = result.single()
                    if rec is None:
                        continue
                    all_kp = rec["all_kp"] or []
                    all_reg = rec["all_reg"] or []
                    if all_kp:
                        kp_set: list[str] = []
                        seen_kp: set[str] = set()
                        for kp_json in all_kp:
                            try:
                                items = json.loads(kp_json) if isinstance(kp_json, str) else kp_json
                                if isinstance(items, list):
                                    for item in items:
                                        if isinstance(item, str) and item not in seen_kp:
                                            seen_kp.add(item)
                                            kp_set.append(item)
                            except (json.JSONDecodeError, TypeError):
                                continue
                        if kp_set:
                            session.run(
                                "MATCH (std:ChapterTemplate {id: $id}) SET std.key_points = $kp",
                                id=rec["node_id"],
                                kp=json.dumps(kp_set, ensure_ascii=False),
                            )
                            merged_count += 1

                    # 1b. 同法聚合 regulations（子章节的标准依据）：docstring 声明的另一半。
                    #     属性值为 JSON 数组字符串，逐个解析展平；按规范化 JSON 去重
                    #     （字段完全相同的重复引用只留一条，有差异的都保留），空不写。
                    if all_reg:
                        reg_set: list[dict] = []
                        seen_reg: set[str] = set()
                        for reg_json in all_reg:
                            try:
                                items = json.loads(reg_json) if isinstance(reg_json, str) else reg_json
                                if isinstance(items, list):
                                    for item in items:
                                        if isinstance(item, dict):
                                            key = json.dumps(item, ensure_ascii=False, sort_keys=True)
                                            if key not in seen_reg:
                                                seen_reg.add(key)
                                                reg_set.append(item)
                            except (json.JSONDecodeError, TypeError):
                                continue
                        if reg_set:
                            session.run(
                                "MATCH (std:ChapterTemplate {id: $id}) SET std.regulations = $regs",
                                id=rec["node_id"],
                                regs=json.dumps(reg_set, ensure_ascii=False),
                            )

                    # 2. 提取大纲模板: 按报告分组收集子章节, 计算共通/差异
                    template_result = session.run(
                        """
                        MATCH (seed:ChapterTemplate {id: $std_id})
                        OPTIONAL MATCH (dol:DomainOutline {id: $outline_id})-[:HAS_CHAPTER]->(candidate:ChapterTemplate)
                        WHERE candidate.canonical_chapter_key = seed.canonical_chapter_key
                          AND candidate.level = seed.level
                          AND candidate.id <> seed.id
                        WITH seed, candidate
                        ORDER BY candidate.id
                        LIMIT 1
                        WITH coalesce(candidate, seed) AS std
                        OPTIONAL MATCH (std)-[:HAS_CHILD]->(etl:ChapterTemplate)
                        WHERE NOT etl.id STARTS WITH $std_prefix
                          AND etl.canonical_chapter_key IS NOT NULL
                          AND etl.canonical_chapter_key <> ''
                        WITH std, collect(DISTINCT etl.canonical_chapter_key) AS all_sub_keys
                        RETURN std.id AS node_id, all_sub_keys
                        """,
                        std_id=std_id,
                        std_prefix=std_prefix,
                        outline_id=outline_id,
                    )
                    trec = template_result.single()
                    if trec is None:
                        continue
                    sub_keys = [k for k in (trec["all_sub_keys"] or []) if k]
                    if not sub_keys:
                        continue

                    # 统计每个子章节在多少份报告中出现
                    count_result = session.run(
                        """
                        MATCH (seed:ChapterTemplate {id: $std_id})
                        OPTIONAL MATCH (dol:DomainOutline {id: $outline_id})-[:HAS_CHAPTER]->(candidate:ChapterTemplate)
                        WHERE candidate.canonical_chapter_key = seed.canonical_chapter_key
                          AND candidate.level = seed.level
                          AND candidate.id <> seed.id
                        WITH seed, candidate
                        ORDER BY candidate.id
                        LIMIT 1
                        WITH coalesce(candidate, seed) AS std
                        MATCH (std)-[:HAS_CHILD]->(etl:ChapterTemplate)
                        WHERE etl.canonical_chapter_key IS NOT NULL AND etl.canonical_chapter_key <> ''
                        OPTIONAL MATCH (d:Document)-[:CONTAINS_CHAPTER]->(etl)
                        WITH std, etl.canonical_chapter_key AS key,
                             count(DISTINCT COALESCE(d.document_key, d.id)) AS cnt
                        RETURN key, cnt ORDER BY key
                        """,
                        std_id=std_id,
                        outline_id=outline_id,
                    )
                    key_counts = {r["key"]: r["cnt"] for r in count_result}
                    total_docs = session.run(
                        """
                        MATCH (dol:DomainOutline {id: $outline_id})<-[:CONTRIBUTES_TO]-(d:Document)
                        RETURN count(DISTINCT COALESCE(d.document_key, d.id)) AS cnt
                        """,
                        outline_id=outline_id,
                    ).single()
                    doc_count = total_docs["cnt"] if total_docs else 0
                    threshold = doc_count or 1

                    required = [k for k, c in key_counts.items() if c >= threshold]
                    optional = [k for k, c in key_counts.items() if c < threshold]

                    content_contract = {
                        "required_elements": sorted(required),
                        "optional_elements": sorted(optional),
                        "sub_chapter_counts": key_counts,
                        "total_reports": doc_count,
                    }
                    session.run(
                        "MATCH (std:ChapterTemplate {id: $id}) SET std.content_contract = $cc",
                        id=trec["node_id"],
                        cc=json.dumps(content_contract, ensure_ascii=False),
                    )
                    merged_count += 1
            return {"status": "ok", "chapters_merged": merged_count}
        finally:
            builder.close()

    async def _commit_pipeline_async(self, context) -> dict[str, Any]:
        """入库流水线异步执行（由任务中心调度）

        流水线阶段：
        1. 准备 (PREPARING): 更新任务状态为 COMMITTED
        2. 同步 (SYNCING): 通过 manager.index_file 以 Markdown 方案写入知识库
        3. 完成 (COMPLETING): 完成入库

        入库策略：Markdown 方案（ragflow_like 切块）；LightRAG 结构化入库已随 v0.7.0 退役。[pisuan-custom]
        """
        from pisuan.modules.domain_factory.services.domain_factory_service import get_domain_factory_service

        task_id = context.payload.get("task_id")
        reviewer = context.payload.get("reviewer")
        knowledge_base_id = context.payload.get("knowledge_base_id")
        ingest_task_id = context.payload.get("ingest_task_id")

        if not task_id:
            return {"error": "task_id not found"}

        service = get_domain_factory_service()

        # [pisuan-custom] D6: a commit without a target knowledge base would silently
        # skip ingestion and end up COMMITTED with nothing indexed. Fail fast and keep
        # the task in WAITING_REVIEW so the reviewer can pick a KB and resubmit.
        if not knowledge_base_id:
            message = "未指定目标知识库(knowledge_base_id)，已拒绝提交；请在审核工作台选择目标知识库后重新提交"
            await service.repo.update_task(task_id, {"error_message": message})
            await context.set_progress(100.0, "提交中止: 未指定目标知识库")
            await context.set_message("提交中止: 未指定目标知识库")
            return {
                "task_id": task_id,
                "status": "WAITING_REVIEW",
                "error": message,
                "message": "提交中止: 未指定目标知识库",
            }

        # ========== 提交前校验关卡 ==========
        await context.set_progress(2.0, "正在校验数据...")
        await context.set_message("正在校验数据...")
        from pisuan.modules.domain_factory.services.pre_commit_validator import PreCommitValidator

        task_detail = await service.get_task_detail(task_id)
        validator = PreCommitValidator()
        validation = await validator.validate(task_detail)
        if not validation.passed:
            await service.repo.update_task(
                task_id,
                {"status": "COMMIT_FAILED", "error_message": "; ".join(validation.errors)},
            )
            await context.set_progress(100.0, "校验失败,已中止入库")
            await context.set_message("校验失败: " + "; ".join(validation.errors))
            return {
                "task_id": task_id,
                "status": "COMMIT_FAILED",
                "errors": validation.errors,
                "message": "提交前校验失败",
            }

        try:
            # ========== 阶段1: 准备 (PREPARING) ==========
            await context.set_progress(5.0, "正在准备入库...")
            await context.set_message("正在准备入库...")

            # C-1 状态机收敛：先落 INGESTING（归属字段早写）；COMMITTED 只在入库成功后落
            ingest_task = await service.repo.begin_ingest(
                task_id,
                reviewer,
                ingest_task_id=ingest_task_id,
                knowledge_base_id=knowledge_base_id,
            )
            if ingest_task is not None:
                task_detail["knowledge_base_id"] = ingest_task.knowledge_base_id
                task_detail["project_name"] = ingest_task.project_name
                task_detail["region_label"] = ingest_task.region_label
                task_detail["region_key"] = ingest_task.region_key
                task_detail["scope"] = ingest_task.scope

            # ========== 阶段2: 同步到知识库 (SYNCING) ==========
            await context.set_progress(30.0, "正在同步数据到知识库...")
            await context.set_message("正在同步数据到知识库...")

            # task_detail 已在提交前校验阶段获取（复用）

            kb_ingested = False
            if knowledge_base_id:
                try:
                    from pisuan.modules.knowledge.file_status import FileStatus
                    from pisuan.modules.knowledge.runtime import knowledge_base as kb_manager

                    await context.set_progress(40.0, "正在组装入库内容...")
                    await context.set_message("正在组装入库内容...")

                    kb_instance = await kb_manager.get_kb_executor(knowledge_base_id)
                    if not kb_instance:
                        raise ValueError(f"知识库 {knowledge_base_id} 不存在")

                    file_name = task_detail.get("file_name", f"domain_factory_{task_id}.md")
                    # C-1 幂等：确定性 ID 掺 kb_id——同 task 同 KB 重复入库同 key 覆盖；换库重提时
                    # 旧库副本保留为受管可见副本（可在旧库 UI 删除），不再产生检索不可见的孤儿向量
                    file_id = f"df_{hashstr(task_id + '|' + knowledge_base_id, 12)}"

                    # 同时生成 Markdown（用于 MinIO 存档）和结构化文档（用于向量化）
                    ingest_markdown = self._build_ingest_markdown(task_detail)

                    # 1. 保存 Markdown 到 MinIO（供知识库文件列表展示）
                    markdown_url = ""
                    if hasattr(kb_instance, "_save_markdown_to_minio"):
                        markdown_url = await kb_instance._save_markdown_to_minio(knowledge_base_id, file_id, ingest_markdown)

                    # 上传原文件到 MinIO(供预览/下载,path 指向原文件而非 markdown)
                    original_url, original_size = await service._upload_original_to_minio(
                        knowledge_base_id, file_id, task_detail.get("storage_path", ""), file_name
                    )

                    # 2. 创建文件记录，直接设为 PARSED 状态（写入知识库文件表，供 index_file 消费）
                    file_meta = {
                        "file_id": file_id,
                        "kb_id": knowledge_base_id,
                        "filename": file_name,
                        "original_filename": file_name,
                        "file_type": Path(file_name).suffix.lower().lstrip(".") or "bin",
                        "path": original_url or markdown_url,
                        "markdown_file": markdown_url,
                        "status": FileStatus.PARSED,
                        "content_hash": hashstr(ingest_markdown),
                        "size": original_size or len(ingest_markdown),
                        "content_type": "domain_factory",
                        "processing_params": {},
                        "is_folder": False,
                        "created_by": reviewer,
                    }
                    await kb_instance._persist_file_meta(file_id, file_meta)

                    await context.set_progress(50.0, "正在写入知识库...")
                    await context.set_message("正在写入知识库...")

                    # 3. [pisuan-custom] Markdown ingestion only: the structured LightRAG
                    # path was retired in v0.7.0; every KB implementation goes through
                    # manager.index_file (ragflow-like chunking).
                    await kb_manager.index_file(knowledge_base_id, file_id, operator_id=reviewer)
                    logger.info(f"Markdown 入库完成: {task_id} -> {knowledge_base_id}, file_id={file_id}")
                    kb_ingested = True

                except Exception as e:
                    logger.error(f"入库知识库失败: {e}")
                    await service.repo.update_task(
                        task_id,
                        {
                            "status": "COMMIT_FAILED",
                            "error_message": f"知识库入库失败: {e}",
                        },
                    )
                    await context.set_progress(100.0, f"入库失败: {e}")
                    await context.set_message(f"入库失败: {e}")
                    return {"error": f"知识库入库失败: {e}"}

            # ========== 阶段2.4b: slot 事后校验 (新增) ==========
            try:
                from pisuan.modules.domain_factory.services.slot_validation_service import SlotValidationService

                svc = SlotValidationService()
                paragraph_slots = [
                    {
                        "paragraph_id": p.get("id", ""),
                        "slots": (p.get("template") or {}).get("slots", []),
                    }
                    for p in task_detail.get("source_paragraphs", [])
                    if p.get("classify_type") in DomainFactoryService._PROSE_TYPES and isinstance(p.get("template"), dict)
                ]
                if paragraph_slots:
                    val_report = await svc.validate_slots(paragraph_slots, {})
                    if val_report.get("conflicts"):
                        logger.warning(f"slot 校验发现 {len(val_report['conflicts'])} 个冲突: {val_report['conflicts']}")
                    if val_report.get("warnings"):
                        logger.warning(f"slot 校验 {val_report['warnings']} 个警告")
            except Exception as e:
                logger.warning(f"slot 校验失败(不阻断入库): {e}")

            # ========== 阶段2.5: 构建知识图谱 ==========
            # [pisuan-custom] D2: pipeline_status/partial_errors are initialized here
            # (not at stage 2.8) so graph-build degradation can be recorded as
            # COMMIT_PARTIAL instead of being logged as a false success.
            pipeline_status = "COMMITTED"
            partial_errors: list[str] = []
            await context.set_progress(80.0, "正在构建知识图谱...")
            await context.set_message("正在构建知识图谱...")

            try:
                from pisuan.modules.domain_factory.services.graph_builder import GraphBuilder

                graph_builder = GraphBuilder()
                doc_id = f"doc_{task_id}"
                source_paragraphs = task_detail.get("source_paragraphs", [])
                domain_label = task_detail.get("domain_label", "")
                base_info = task_detail.get("base_info", {})
                raw_markdown = task_detail.get("raw_markdown") or ""
                document_key = f"content_{hashstr(raw_markdown)}" if raw_markdown else None

                if source_paragraphs:
                    entity_rules = await self._load_entity_relation_rules()
                    graph_stats = graph_builder.build_knowledge_graph(
                        kb_id=knowledge_base_id or "",
                        doc_id=doc_id,
                        doc_title=task_detail.get("file_name", ""),
                        source_paragraphs=source_paragraphs,
                        domain_label=domain_label,
                        base_info=base_info,
                        domain_code=GENERAL_DOMAIN_CODE,  # 去领域化：图谱 scoping 键恒通用域
                        report_type_code=self._normalize_report_type_for_graph(task_detail.get("report_type_code") or ""),
                        document_key=document_key,
                        project_name=task_detail.get("project_name") or "",
                        region_key=task_detail.get("region_key") or "",
                        scope=task_detail.get("scope") or "",
                        entity_rules=entity_rules,
                        kb_attribution_mode=await self.repo.get_kb_attribution_mode(knowledge_base_id),
                    )
                    # [pisuan-custom] D2: GraphBuilder degrades internally — Neo4j
                    # connection failure returns {"skipped": True} and write errors are
                    # folded into {"error": ...} instead of raising — so inspect the
                    # returned dict rather than assuming success.
                    if graph_stats.get("skipped"):
                        logger.warning(f"图谱构建跳过(Neo4j 不可用): {task_id}")
                        pipeline_status = "COMMIT_PARTIAL"
                        partial_errors.append("图谱构建跳过: Neo4j 连接失败")
                    elif graph_stats.get("error"):
                        logger.error(f"图谱构建失败: {graph_stats['error']}")
                        pipeline_status = "COMMIT_PARTIAL"
                        partial_errors.append(f"图谱构建失败: {graph_stats['error']}")
                    else:
                        logger.info(f"知识图谱构建完成: {graph_stats}")
                    graph_builder.close()
                else:
                    logger.warning(f"任务 {task_id} 无 source_paragraphs，跳过图谱构建")
            except Exception as e:
                logger.exception(f"知识图谱构建失败,任务标记 COMMIT_FAILED: {task_id}")
                await service.repo.update_task(
                    task_id,
                    {"status": "COMMIT_FAILED", "error_message": f"图谱构建失败: {e}"},
                )
                await context.set_progress(100.0, f"图谱构建失败: {e}")
                await context.set_message(f"图谱构建失败: {e}")
                return {
                    "task_id": task_id,
                    "status": "COMMIT_FAILED",
                    "error": f"图谱构建失败: {e}",
                    "message": "图谱构建失败",
                }

            # ========== 阶段2.8: 模板回流 (LEARNED TEMPLATES) ==========
            try:
                await context.set_progress(90.0, "正在回写学习模板...")
                await context.set_message("正在回写学习模板...")
                learned_count = await service._save_learned_templates_from_task(task_detail, task_id)
                logger.info(f"模板回流: {learned_count} 个段落模板已保存")
            except Exception as e:
                logger.warning(f"模板回流失败(标记PARTIAL): {e}")
                pipeline_status = "COMMIT_PARTIAL"
                partial_errors.append(f"模板回流失败: {e}")

            # ========== 阶段2.9: 章节大纲产出 (OUTLINE) ==========
            try:
                await context.set_progress(92.0, "正在产出章节大纲...")
                await context.set_message("正在产出章节大纲...")
                outline_count = await service._produce_outlines_async(
                    task_id,
                    GENERAL_DOMAIN_CODE,  # 去领域化：大纲模板恒通用域
                    service._normalize_report_type_for_graph(task_detail.get("report_type_code") or "eia_report"),
                )
                logger.info(f"章节大纲产出完成: {outline_count} 章")
            except Exception as e:
                logger.warning(f"章节大纲产出失败(标记PARTIAL): {e}")
                pipeline_status = "COMMIT_PARTIAL"
                partial_errors.append(f"大纲产出失败: {e}")

            # ========== 阶段2.10: 跨报告知识合并 (MERGE) ==========
            try:
                await context.set_progress(94.0, "正在合并跨报告知识...")
                await context.set_message("正在合并跨报告知识...")
                merged = await service._merge_cross_report_knowledge(task_detail)
                logger.info(f"跨报告合并完成: {merged}")
            except Exception as e:
                logger.warning(f"跨报告合并失败(不阻断入库): {e}")
                pipeline_status = "COMMIT_PARTIAL"
                partial_errors.append(f"跨报告合并失败: {e}")

            # ========== 阶段3: 完成 (COMPLETING) ==========
            await context.set_progress(95.0, "正在完成入库...")
            await context.set_message("正在完成入库...")

            # 更新最终状态
            await service.repo.update_task(
                task_id,
                {
                    "status": pipeline_status,
                    "knowledge_base_id": knowledge_base_id,
                    # C-1：committed_at 随早落 COMMITTED 移除而迁到终态写；此处仅可达
                    # COMMITTED/COMMIT_PARTIAL（COMMIT_FAILED 路径均提前 return/raise）
                    "committed_at": utc_now(),
                    **({"error_message": "; ".join(partial_errors)} if partial_errors else {}),
                },
            )

            await context.set_progress(100.0, "入库完成" if pipeline_status == "COMMITTED" else "部分入库完成")
            await context.set_message("入库完成" if pipeline_status == "COMMITTED" else "部分入库完成")

            return {
                "task_id": task_id,
                "status": pipeline_status,
                "knowledge_base_id": knowledge_base_id,
                "kb_ingested": kb_ingested,
                "partial_errors": partial_errors,
                "message": "入库流水线执行完成",
            }

        except Exception as e:
            logger.exception(f"入库流水线执行失败: {task_id}")
            # 终态守卫：仅 INGESTING 可落 COMMIT_FAILED（非法边会 ValueError 逃逸 except）；
            # begin_ingest 前崩溃保持 WAITING_REVIEW 可重发，终态后异常不覆盖真实终态
            current = await service.repo.get_task(task_id)
            if current is not None and current.status == "INGESTING":
                await service.repo.update_task(
                    task_id,
                    {"status": "COMMIT_FAILED", "error_message": f"入库流水线执行失败: {e}"},
                )
            else:
                await service.repo.update_task(
                    task_id,
                    {"error_message": f"入库流水线执行失败: {e}"},
                )
            await context.set_progress(100.0, f"入库失败: {str(e)}")
            await context.set_message(f"入库失败: {str(e)}")
            return {"error": str(e)}

    def _build_ingest_markdown(self, task_detail: dict[str, Any]) -> str:
        """将领域工厂的结构化数据组装为知识库可索引的 Markdown

        包含：基础信息表、段落内容（含泛化模板）、结构化表格数据。
        """
        parts: list[str] = []

        file_name = task_detail.get("file_name", "未知文档")
        domain_label = task_detail.get("domain_label", "")
        document_type = task_detail.get("document_type", "")

        # 文档头
        parts.append(f"# {file_name}")
        if domain_label:
            parts.append(f"\n**领域**：{domain_label}")
        if document_type:
            parts.append(f"**文档类型**：{document_type}")

        # 基础信息
        base_info = task_detail.get("base_info", {})
        if base_info:
            parts.append("\n## 基础信息\n")
            parts.append("| 字段 | 值 |")
            parts.append("| --- | --- |")
            for key, value in base_info.items():
                if key.startswith("_") or value is None:
                    continue
                parts.append(f"| {key} | {value} |")

        # 段落内容（含泛化模板）
        paragraphs = task_detail.get("source_paragraphs", [])
        if paragraphs:
            parts.append("\n## 段落内容\n")
            for para in paragraphs:
                title = para.get("title", "")
                content = para.get("content", "")
                section_path = para.get("section_path", [])
                path_hint = ".".join(str(p) for p in section_path) if section_path else ""

                if title:
                    parts.append(f"\n### {path_hint} {title}" if path_hint else f"\n### {title}")

                if content:
                    parts.append(content)

                # 泛化模板
                template = para.get("template", {})
                generalized = template.get("generalized", "") if isinstance(template, dict) else ""
                if generalized:
                    parts.append(f"\n> **泛化模板**：{generalized}")

        # 结构化表格数据
        structured_blocks = task_detail.get("structured_blocks", [])
        if structured_blocks:
            parts.append("\n## 结构化数据\n")
            for block in structured_blocks:
                headers = block.get("headers", [])
                rows = block.get("rows", [])
                html_content = block.get("html_content", "")

                # 优先使用 HTML 表格
                if html_content:
                    parts.append(f"\n{html_content}")
                elif headers and rows:
                    # Markdown 表格
                    parts.append("| " + " | ".join(str(h) for h in headers) + " |")
                    parts.append("| " + " | ".join("---" for _ in headers) + " |")
                    for row in rows:
                        parts.append("| " + " | ".join(str(c) for c in row) + " |")

        # 全局模板
        template_data = task_detail.get("template", {})
        if isinstance(template_data, dict) and template_data:
            generalized = template_data.get("generalized", "")
            slots = template_data.get("slots", [])
            if generalized:
                parts.append("\n## 全局泛化模板\n")
                parts.append(generalized)
            if slots:
                parts.append("\n### 插槽列表\n")
                parts.append("| 插槽名称 | 描述 | 数据来源 |")
                parts.append("| --- | --- | --- |")
                for slot in slots:
                    name = slot.get("name", "")
                    desc = slot.get("description", "")
                    source = slot.get("suggested_source", slot.get("data_source", ""))
                    parts.append(f"| {name} | {desc} | {source} |")

        return "\n".join(parts)

    @staticmethod
    def _group_assets_by_chapter(task_detail: dict) -> dict[str, dict]:
        """按原始章节标题分组 ETL 已抽资产。章节标识取段落 title（去空白），无 title 的归 '未分类'。"""
        groups: dict[str, dict] = {}
        for para in task_detail.get("source_paragraphs", []):
            ch = (para.get("title") or para.get("chapter") or "未分类").strip()
            g = groups.setdefault(
                ch,
                {
                    "templates": [],
                    "paragraphs": [],
                    "legal_refs": [],
                    "entities": [],
                    "tables": [],
                    "formulas": [],
                    "charts": [],
                    "figures": [],
                    "template_chapter_keys": set(),
                },
            )
            g["paragraphs"].append(para)
            tmpl = para.get("template") or {}
            if tmpl.get("generalized") or tmpl.get("slots"):
                g["templates"].append(tmpl)
            # 收集与 _save_learned_templates_from_task 相同的 chapter 标识，供回填精确匹配
            # 兜底取 section_path 最后一级，与 _save_learned_templates_from_task 保持一致
            _sp = para.get("section_path") or []
            pk = (para.get("title") or "").strip() or (_sp[-1] if _sp else "")
            if pk:
                g["template_chapter_keys"].add(pk)
        # 结构化资产按章回填（ETL 抽取产物里若带 chapter/title 则归入对应组）
        for _key, items, target in (
            ("legal_references", task_detail.get("legal_references", []), "legal_refs"),
            ("table_schemas", task_detail.get("table_schemas", []), "tables"),
            ("formulas", task_detail.get("formulas", []), "formulas"),
            ("entities", task_detail.get("entities", []), "entities"),
        ):
            for item in items or []:
                ch = (item.get("chapter") or item.get("title") or "未分类").strip()
                groups.setdefault(
                    ch,
                    {
                        "templates": [],
                        "paragraphs": [],
                        "legal_refs": [],
                        "entities": [],
                        "tables": [],
                        "formulas": [],
                        "charts": [],
                        "figures": [],
                        "template_chapter_keys": set(),
                    },
                )[target].append(item)
        return groups

    @staticmethod
    def _assemble_deterministic_outline(assets: dict) -> dict:
        """从分好组的资产确定性组装大纲的 7 个结构化字段。"""
        slots: list[str] = []
        for tmpl in assets.get("templates", []):
            for s in tmpl.get("slots") or []:
                name = s.get("name") if isinstance(s, dict) else s
                if name and name not in slots:
                    slots.append(name)
        roles = sorted({p.get("classify_type") for p in assets.get("paragraphs", []) if p.get("classify_type")})
        content_requirements = slots + [f"段落类型:{r}" for r in roles]

        regulations = [
            {
                "code": r.get("code"),
                "title": r.get("title"),
                "effective_date": r.get("effective_date"),
                "scope": r.get("scope"),
                "standard_code": r.get("standard_code") or r.get("code"),
            }
            for r in assets.get("legal_refs", [])
        ]
        entity_bindings = [
            {
                "entity_id": e.get("entity_id"),
                "entity_key": e.get("entity_key"),
                "role": e.get("role"),
                "value_type": e.get("value_type"),
                "unit": e.get("unit"),
            }
            for e in assets.get("entities", [])
        ]
        expected_tables = [
            {
                "table_type": t.get("table_type"),
                "purpose": t.get("purpose"),
                "columns": t.get("columns") or [],
                "standard_code": t.get("standard_code"),
            }
            for t in assets.get("tables", [])
        ]
        expected_formulas = [
            {
                "formula_template": f.get("formula_template"),
                "variables": f.get("variables") or [],
                "purpose": f.get("purpose"),
            }
            for f in assets.get("formulas", [])
        ]
        expected_charts = [
            {
                "chart_type": c.get("chart_type"),
                "purpose": c.get("purpose"),
                "data_source": c.get("data_source"),
            }
            for c in assets.get("charts", [])
        ]
        expected_figures = [
            {
                "figure_type": fg.get("figure_type"),
                "purpose": fg.get("purpose"),
                "generation_hint": fg.get("generation_hint"),
            }
            for fg in assets.get("figures", [])
        ]
        # writing_example：取最长 sample_original
        samples = [t.get("sample_original") for t in assets.get("templates", []) if t.get("sample_original")]
        writing_example = max(samples, key=len) if samples else None

        return {
            "content_requirements": content_requirements,
            "regulations": regulations,
            "entity_bindings": entity_bindings,
            "expected_tables": expected_tables,
            "expected_formulas": expected_formulas,
            "expected_charts": expected_charts,
            "expected_figures": expected_figures,
            "writing_example": writing_example,
        }

    CHAPTER_META_PROMPT = """你是煤炭环评报告章节分析专家。为下列章节产出结构化元数据。

章节标题：{title}
该章已抽出的内容要点：{requirements}

【已存在的规范章节名列表（优先复用，避免新建同义名）】
{seed_keys}

严格输出 JSON（不要 markdown 围栏）：
{{
  "canonical_chapter_key": "规范章节名（优先从上面列表选；都不贴切才新建，用简练通用的中文名，如'地下水环境影响预测'）",
  "purpose": "1-2 句：本章在环评中的作用与编写目的",
  "overview": "2-3 句：本章概述",
  "key_points": ["要点1", "要点2", "要点3-5个"],
  "writing_hints": "本章专属写作提示（如：先列现状值再列标准值；用表格呈现监测点位）",
  "extraction_regex": "定位报告 markdown 中本章标题行的正则。兼容编号变体并覆盖标题核心词。只输出正则本体，反斜杠须转义"
}}
"""

    async def _llm_chapter_meta(self, chapter_title: str, deterministic: dict, seed_keys: list[str]) -> dict:
        import json as _json
        import re as _re

        prompt = self.CHAPTER_META_PROMPT.format(
            title=chapter_title,
            requirements=", ".join(deterministic.get("content_requirements", [])[:30]) or "（无）",
            seed_keys=", ".join(seed_keys) or "（首次，无已有规范名）",
        )
        # 回退/字段缺失的 canonical 同样过归一化，消灭带编号 PG key（bug-4167）
        fallback_key = normalize_chapter_key(chapter_title) or chapter_title
        try:
            model = select_model(model_spec=(await system_options.get())["default_model"])
            # commit 阶段必须可结束：provider 挂起时无超时会卡死整个入库流水线，
            # 超时后走下方 except 的确定性 fallback（canonical 用归一化标题），不阻断入库
            response = await asyncio.wait_for(model.call(prompt), timeout=180)
            text = response.content if hasattr(response, "content") else str(response)
            m = _re.search(r"\{[\s\S]*\}", text)
            if not m:
                raise ValueError("LLM 未返回 JSON")
            data = m.group(0)
            parsed = _json.loads(data)
            parsed.setdefault("canonical_chapter_key", fallback_key)
            for k in ("purpose", "overview", "key_points", "writing_hints", "extraction_regex"):
                parsed.setdefault(k, [] if k == "key_points" else None)
            return parsed
        except Exception as e:
            logger.warning(f"章节元数据 LLM 调用失败（不阻断）: {e}")
            return {
                "canonical_chapter_key": fallback_key,
                "purpose": None,
                "overview": None,
                "key_points": [],
                "writing_hints": None,
                "extraction_regex": None,
            }

    async def _produce_outlines_async(self, task_id: str, domain_code: str, report_type_code: str) -> int:
        """commit 阶段：逐章组装大纲 + LLM 归一/散文 → upsert。非阻断由调用方保证。"""
        task_detail = await self.get_task_detail(task_id)
        attribution = await self.repo.resolve_attribution_key(
            task_detail.get("knowledge_base_id"),
            task_detail.get("region_key"),
            task_detail.get("scope"),
            task_detail.get("project_name"),
        )
        groups = self._group_assets_by_chapter(task_detail)
        seed_keys = await self.repo.list_chapter_keys(domain_code, report_type_code, attribution=attribution)
        count = 0
        graph_meta_rows: list[dict[str, Any]] = []
        for chapter_raw, assets in groups.items():
            deterministic = self._assemble_deterministic_outline(assets)
            meta = await self._llm_chapter_meta(chapter_raw, deterministic, seed_keys)
            canonical_key = meta["canonical_chapter_key"]
            graph_meta_rows.append(
                {
                    "key": normalize_chapter_key(canonical_key) or canonical_key,
                    "purpose": meta.get("purpose"),
                    "overview": meta.get("overview"),
                    "key_points": meta.get("key_points") or [],
                    "writing_hints": meta.get("writing_hints"),
                    "extraction_regex": meta.get("extraction_regex"),
                }
            )
            await self.repo.upsert_outline(
                domain_code=domain_code,
                report_type_code=report_type_code,
                canonical_chapter_key=canonical_key,
                chapter_id=chapter_raw.split()[0] if chapter_raw[:1].isdigit() else None,
                chapter_title=chapter_raw,
                purpose=meta.get("purpose"),
                overview=meta.get("overview"),
                key_points=meta.get("key_points") or [],
                **deterministic,
                writing_hints=meta.get("writing_hints"),
                source_task_ids=[task_id],
                source_count=1,
                prose_based_on_source_count=1,
                attribution=attribution,
            )
            # 回填 learned_templates.canonical_chapter_key（供 get_templates 检索）
            await self.repo.backfill_template_chapter_key(
                domain_code,
                report_type_code,
                list(assets.get("template_chapter_keys", [])),
                canonical_key,
                attribution=attribution,
            )
            if canonical_key not in seed_keys:
                seed_keys.append(canonical_key)
            count += 1
        # LLM 算出的 canonical_chapter_key 已通过 ETL 源头(graph_builder Task 1)写入图谱;
        # 此处若需 LLM key 覆盖推导 key,需重建 chapter_id——见 GraphBuilder.backfill_canonical_keys
        # LLM meta 落 PG 后按 (domain, report_type, 归一canonical) 回写图谱节点（只填空值，不覆盖已有 meta），
        # 治 ETL 节点 purpose/overview/key_points 等元数据全空；图谱不可用仅告警跳过，不阻断（bug-4167）
        if graph_meta_rows:
            from pisuan.modules.domain_factory.services.graph_builder import GraphBuilder

            builder = GraphBuilder()
            driver = builder._get_driver()
            try:
                if driver is None:
                    logger.warning("Neo4j 未连接，跳过章节元数据图谱回写")
                else:
                    # 只填空值：现有属性非空则保留（std 种子 meta 不被单任务 LLM 输出覆盖，与治理脚本同语义）
                    set_clause = ", ".join(
                        f"ch.{field} = CASE WHEN ch.{field} IS NULL OR ch.{field} = '' THEN ${field} ELSE ch.{field} END"
                        for field in ("purpose", "overview", "writing_hints", "extraction_regex")
                    )
                    with driver.session() as session:
                        for meta_row in graph_meta_rows:
                            kp = meta_row["key_points"]
                            session.run(
                                f"""
                                MATCH (ch:ChapterTemplate)
                                WHERE ch.domain = $domain AND ch.report_type = $rt
                                  AND ch.canonical_chapter_key = $key
                                  AND ($attribution = '' OR ch.attribution = $attribution)
                                SET {set_clause},
                                    ch.key_points = CASE WHEN ch.key_points IS NULL OR size(ch.key_points) = 0
                                                         THEN $key_points ELSE ch.key_points END
                                """,
                                domain=domain_code,
                                rt=report_type_code,
                                key=meta_row["key"],
                                attribution=attribution,
                                purpose=meta_row["purpose"],
                                overview=meta_row["overview"],
                                key_points=json.dumps(kp, ensure_ascii=False) if kp else None,
                                writing_hints=meta_row["writing_hints"],
                                extraction_regex=meta_row["extraction_regex"],
                            )
            finally:
                builder.close()
        logger.info(f"章节大纲产出: {count} 章, domain={domain_code}, report_type={report_type_code}")
        return count

    async def get_outline_template_detail(self, domain: str, report_type: str, chapter_key: str) -> dict[str, Any] | None:
        """单章大纲模板详情：图谱 meta + PG 大纲行富字段薄装配（读路径对称，bug-4167）。

        PG 透出 overview/content_requirements/entity_bindings/writing_example/source_count（收进 source_data）；
        PG 的 expected_* 仅在图谱侧缺失时兜底。两侧均无返回 None。
        """
        from pisuan.modules.domain_factory.services.graph_query_service import GraphQueryService

        graph_svc = GraphQueryService()
        try:
            outline = await graph_svc.get_chapter_outline(domain, report_type, chapter_key, attribution="")
        finally:
            graph_svc.close()

        raw_key = (chapter_key or "").split("||")[0]
        canonical = normalize_chapter_key(raw_key) or raw_key
        pg = await self.repo.get_outline(domain, report_type, canonical, attribution="") or {}
        if outline is None and not pg:
            return None

        pg_title = pg.get("chapter_title") or canonical
        detail: dict[str, Any] = (
            dict(outline)
            if outline
            else {
                "canonical_chapter_key": canonical,
                # pg-only 分支同样存去编号干净标题，与图谱分支一致（bug-4167）
                "title": normalize_chapter_key(pg_title) or pg_title,
            }
        )
        for field in ("expected_tables", "expected_charts", "expected_formulas"):
            if not detail.get(field):
                detail[field] = pg.get(field) or []
        detail["source_data"] = {
            "overview": pg.get("overview"),
            "content_requirements": pg.get("content_requirements") or [],
            "entity_bindings": pg.get("entity_bindings") or [],
            "writing_example": pg.get("writing_example"),
            "source_count": pg.get("source_count"),
        }
        return detail

    async def extract_outline_preview(self, file_bytes: bytes, filename: str, domain_code: str, report_type_code: str) -> dict[str, Any]:
        """专用大纲提取：python-docx 读 heading 结构 + 每章 LLM 归一化。

        不走 docling 完整解析（含图片加载+VLM描述，对图片密集报告需 10+ 分钟），
        而是用 python-docx 直接读 Word 原生 heading 样式——秒级完成且层级准确。
        每个 heading 并发调一次 _llm_chapter_meta 归一化 canonical/purpose，
        返回层级章节树预览供人工确认后再入库。
        """
        import asyncio
        import os

        suffix = (os.path.splitext(filename)[1] or "").lower()
        if suffix != ".docx":
            raise ValueError(f"大纲提取暂仅支持 .docx，收到 {suffix or '未知'}")

        from pisuan.modules.domain_factory.services.docx_guard import guard_docx_bytes

        file_bytes = guard_docx_bytes(file_bytes, label=filename)
        headings = self._extract_headings_from_docx(file_bytes)
        if not headings:
            logger.warning(f"未提取到 heading: file={filename}")
            return {
                "domain": domain_code,
                "report_type": report_type_code,
                "file_name": filename,
                "total": 0,
                "chapters": [],
            }

        seed_keys = await self.repo.list_chapter_keys(domain_code, report_type_code)

        async def _normalize_heading(h: dict) -> dict[str, Any]:
            reqs = [c for c in h.get("content", [])[:8] if c]
            meta = await self._llm_chapter_meta(h["text"], {"content_requirements": reqs}, seed_keys)
            canonical = meta.get("canonical_chapter_key") or h["text"]
            if canonical not in seed_keys:
                seed_keys.append(canonical)
            return {
                "level": h["level"],
                "chapter_title": h["text"],
                "canonical_chapter_key": canonical,
                "purpose": meta.get("purpose"),
                "overview": meta.get("overview"),
                "key_points": meta.get("key_points") or [],
                "writing_hints": meta.get("writing_hints"),
                "extraction_regex": meta.get("extraction_regex"),
                "paragraph_count": len(h.get("content", [])),
            }

        chapters = list(await asyncio.gather(*[_normalize_heading(h) for h in headings]))
        logger.info(f"大纲提取(python-docx): {len(chapters)} 章, file={filename}")
        return {
            "domain": domain_code,
            "report_type": report_type_code,
            "file_name": filename,
            "total": len(chapters),
            "chapters": chapters,
        }

    def _extract_headings_from_docx(self, file_bytes: bytes) -> list[dict[str, Any]]:
        """用 python-docx 提取 docx 的 heading 结构（不走 docling 图片VLM）。

        直接读 Word 原生 Heading 样式，秒级完成、层级准确。每个 heading 收集其下
        正文段落摘要，供 _llm_chapter_meta 作为归一化上下文。返回 [{level, text, content}]。
        """
        import io

        from docx import Document

        doc = Document(io.BytesIO(file_bytes))
        headings: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None
        for para in doc.paragraphs:
            text = (para.text or "").strip()
            if not text:
                continue
            level = self._docx_heading_level(para.style.name or "")
            if level:
                current = {"level": level, "text": text, "content": []}
                headings.append(current)
            elif current is not None:
                current["content"].append(text[:80])
        return headings

    @staticmethod
    def _docx_heading_level(style_name: str) -> int | None:
        """从 Word 样式名解析 heading 层级：'Heading 2'/'标题 3' → 2/3。"""
        s = (style_name or "").strip()
        if s.startswith("Heading "):
            tail = s[len("Heading ") :].strip()
            if tail.isdigit() and 1 <= int(tail) <= 6:
                return int(tail)
        if s.startswith("标题"):
            tail = s[len("标题") :].strip()
            if tail.isdigit() and 1 <= int(tail) <= 6:
                return int(tail)
        return None

    async def confirm_outline_extract(
        self,
        domain_code: str,
        report_type_code: str,
        chapters: list[dict[str, Any]],
        file_name: str = "",
    ) -> dict[str, Any]:
        """将确认的大纲入库：PG upsert + 图谱归纳（样例/模板分离）。

        复用 GraphBuilder._build_skeleton_aggregation 建 ChapterTemplate 模板节点 +
        计算 frequency/rigidity（多份样例归纳通用性）；Document 作样例标识（供 doc_count）；
        _merge_cross_report_knowledge 算 content_contract。不再直接 MERGE 样例目录。
        """
        import json as _json

        from pisuan.modules.domain_factory.services.graph_builder import GraphBuilder
        from pisuan.shared.hashing import hashstr

        # 1. PG outline upsert（保留，供前端检索/编辑）
        saved = 0
        for ch in chapters:
            canonical = (ch.get("canonical_chapter_key") or "").strip()
            if not canonical:
                continue
            await self.repo.upsert_outline(
                domain_code=domain_code,
                report_type_code=report_type_code,
                canonical_chapter_key=canonical,
                chapter_title=ch.get("chapter_title"),
                purpose=ch.get("purpose"),
                overview=ch.get("overview"),
                key_points=ch.get("key_points") or [],
                writing_hints=ch.get("writing_hints"),
                source_task_ids=["outline_extract"],
                source_count=1,
            )
            saved += 1

        # 2. 图谱归纳（样例 → Document；模板 → ChapterTemplate with frequency/rigidity）
        builder = GraphBuilder()
        graph_synced = 0
        doc_id = ""
        try:
            driver = builder._get_driver()
            if driver is None:
                logger.warning("图谱未连接，跳过归纳（仅 PG 入库）")
                return {"saved": saved, "graph_synced": 0}

            with driver.session() as session:
                std_keys = [
                    r["key"]
                    for r in session.run(
                        "MATCH (c:ChapterTemplate {domain: $d, report_type: $rt}) "
                        "WHERE c.id STARTS WITH 'CH_' + $d + '_' + $rt + '_std_' "
                        "RETURN c.canonical_chapter_key AS key",
                        d=domain_code,
                        rt=report_type_code,
                    )
                    if r["key"]
                ]

            source_paragraphs = self._chapters_to_source_paragraphs(chapters, std_keys)
            doc_id = f"DOC_EXT_{domain_code}_{report_type_code}_{hashstr(file_name or 'extract', 12)}"
            kb_id = f"KB_EXT_{domain_code}_{report_type_code}"
            doc_title = file_name or "outline_extract"
            document_key = f"content_{hashstr(json.dumps(source_paragraphs, ensure_ascii=False, sort_keys=True))}"

            with driver.session() as session:
                # 建 Document（样例标识，供 doc_count 统计）
                session.execute_write(
                    GraphBuilder._create_document_node,
                    kb_id,
                    doc_id,
                    doc_title,
                    domain_code,
                    domain_code,
                    report_type_code,
                    document_key,
                )
                # 骨架归纳：DomainOutline source_count 递增 + ChapterTemplate frequency/rigidity + HAS_CHILD
                session.execute_write(
                    GraphBuilder._build_skeleton_aggregation,
                    kb_id,
                    domain_code,
                    report_type_code,
                    doc_id,
                    doc_title,
                    source_paragraphs,
                    document_key,
                )
                # 回填 LLM 元数据（purpose/key_points/extraction_regex）到归纳出的 ChapterTemplate
                for p in source_paragraphs:
                    purpose = p.get("_purpose")
                    kp = p.get("_key_points") or []
                    regex = p.get("_regex")
                    if not (purpose or kp or regex):
                        continue
                    session.run(
                        """
                        MATCH (ch:ChapterTemplate {domain: $d, report_type: $rt, canonical_chapter_key: $key, level: $level})
                        SET ch.purpose = coalesce($purpose, ch.purpose),
                            ch.key_points = coalesce($kp, ch.key_points),
                            ch.extraction_regex = coalesce($regex, ch.extraction_regex)
                        """,
                        d=domain_code,
                        rt=report_type_code,
                        key=p["title"],
                        level=p["level"],
                        purpose=purpose,
                        kp=_json.dumps(kp, ensure_ascii=False) if kp else None,
                        regex=regex,
                    )
                    graph_synced += 1

            # content_contract 重算（required=所有样例有 / optional=部分）
            try:
                await self._merge_cross_report_knowledge({"domain": domain_code, "report_type_code": report_type_code})
            except Exception as e:
                logger.warning(f"content_contract 重算失败（不阻断）: {e}")
        finally:
            builder.close()

        logger.info(f"大纲确认入库(归纳): saved={saved}, graph_synced={graph_synced}, doc={doc_id}")
        return {"saved": saved, "graph_synced": graph_synced}

    @staticmethod
    def _chapters_to_source_paragraphs(chapters: list[dict[str, Any]], std_keys: list[str]) -> list[dict[str, Any]]:
        """extract chapters → ETL source_paragraphs 适配（喂给 _build_skeleton_aggregation）。

        - section_path 用 level 栈+计数器重建，保证同结构样例路径一致（[1,1,2] 等）；
        - canonical 归一到 std_ 规范名（level 1 挂 std_ 根；跨样例合并）；
        - title 用归一后的 canonical，保证 _derive_canonical_key 结果一致 → frequency 能正确统计。
        """
        std_set = set(std_keys)

        def _norm(s: str) -> str:
            return (s or "").replace("、", "").replace(" ", "").replace("及", "与")

        std_norm = {_norm(k): k for k in std_keys}

        def _resolve(c: str) -> str:
            if not c or c in std_set:
                return c
            cn = _norm(c)
            if cn in std_norm:
                return std_norm[cn]
            for k in std_keys:
                kn = _norm(k)
                if len(kn) >= 4 and (kn in cn or cn in kn):
                    return k
            # 字符重合匹配：处理"评价"vs"预测与评价"等措辞变体（包含匹配漏掉的）
            best_k, best_ratio = None, 0.0
            for k in std_keys:
                kn_chars = set(_norm(k))
                if not kn_chars:
                    continue
                common = sum(1 for ch in cn if ch in kn_chars)
                denom = max(len(cn), len(_norm(k)))
                ratio = common / denom if denom else 0.0
                if ratio > best_ratio:
                    best_ratio, best_k = ratio, k
            if best_ratio >= 0.6:
                return best_k
            return c

        result: list[dict[str, Any]] = []
        path_counter: dict[int, int] = {}
        stack: list[int] = []
        for idx, ch in enumerate(chapters):
            level = int(ch.get("level") or 1)
            stack = stack[: level - 1]
            path_counter[level] = path_counter.get(level, 0) + 1
            for deeper in [k for k in path_counter if k > level]:
                del path_counter[deeper]
            stack.append(path_counter[level])

            canonical = _resolve((ch.get("canonical_chapter_key") or "").strip())
            # level 1 必须归一到 std_ 13 章根；真非导则章(前言/附录等)跳过，不建独立 level 1
            if level == 1 and canonical not in std_set:
                continue
            raw_title = canonical or (ch.get("chapter_title") or "").strip()
            # 图谱节点 canonical_chapter_key 存归一值，meta 回填按此匹配；raw key（带编号/空格）永远打不中（bug-4167）
            title = normalize_chapter_key(raw_title) or raw_title
            result.append(
                {
                    "is_title": True,
                    "section_path": stack[:],
                    "title": title,
                    "id": f"p{idx}",
                    "level": level,
                    "_purpose": ch.get("purpose"),
                    "_key_points": ch.get("key_points") or [],
                    "_regex": ch.get("extraction_regex"),
                }
            )
        return result

    async def generate_standard_extraction_regex(self, domain_code: str, report_type_code: str) -> dict[str, Any]:
        """为图谱标准章节(std_ level=1)批量生成 extraction_regex。

        seed 的标准章节不走 LLM，没有 extraction_regex。此方法遍历 std_ 节点，
        对每个调 _llm_chapter_meta 生成正则，update_chapter_template 写回图谱。
        用于补全标准结构的提取规则。
        """
        import asyncio
        import json

        from pisuan.modules.domain_factory.services.graph_query_service import GraphQueryService

        graph_svc = GraphQueryService()
        try:
            with graph_svc._driver.session() as session:
                result = session.run(
                    """
                    MATCH (ch:ChapterTemplate)
                    WHERE ch.domain = $domain AND ch.report_type = $rt
                      AND ch.level = 1
                      AND ch.id STARTS WITH 'CH_' + $domain + '_' + $rt + '_std_'
                    RETURN ch.canonical_chapter_key AS canonical, ch.key_points AS key_points
                    """,
                    domain=domain_code,
                    rt=report_type_code,
                )
                std_chapters: list[dict[str, Any]] = []
                for r in result:
                    kp = r["key_points"]
                    if isinstance(kp, str):
                        try:
                            kp = json.loads(kp)
                        except (json.JSONDecodeError, TypeError):
                            kp = []
                    canonical = r["canonical"]
                    if canonical:
                        std_chapters.append({"canonical": canonical, "key_points": kp or []})

            if not std_chapters:
                return {"generated": 0, "total": 0, "reason": "未找到标准章节"}

            seed_keys = [c["canonical"] for c in std_chapters]

            async def _gen(ch: dict[str, Any]) -> str | None:
                meta = await self._llm_chapter_meta(
                    ch["canonical"],
                    {"content_requirements": ch.get("key_points", [])},
                    seed_keys,
                )
                regex = meta.get("extraction_regex")
                if regex:
                    await graph_svc.update_chapter_template(domain_code, report_type_code, ch["canonical"], {"extraction_regex": regex})
                return regex

            results = await asyncio.gather(*[_gen(c) for c in std_chapters])
            generated = sum(1 for r in results if r)
            logger.info(f"标准章节 extraction_regex 生成: {generated}/{len(std_chapters)}")
            return {"generated": generated, "total": len(std_chapters)}
        finally:
            graph_svc.close()

    async def _save_learned_templates_from_task(self, task_detail: dict[str, Any], task_id: str) -> int:
        """从已提交任务中提取高质量模板，回流到学习模板库"""
        domain_code = GENERAL_DOMAIN_CODE  # 去领域化：模板回流恒通用域
        report_type_code = task_detail.get("report_type_code")
        attribution = await self.repo.resolve_attribution_key(
            task_detail.get("knowledge_base_id"),
            task_detail.get("region_key"),
            task_detail.get("scope"),
            task_detail.get("project_name"),
        )
        paragraphs = task_detail.get("source_paragraphs", [])
        template_ids: list[int] = []
        saved = 0

        for para in paragraphs:
            template = para.get("template", {})
            if not isinstance(template, dict):
                continue
            generalized = template.get("generalized", "")
            if not generalized or len(generalized) < 20:
                continue

            slots = template.get("slots", [])
            slot_names = sorted(s.get("name", "") for s in slots if isinstance(s, dict))
            slot_signature = "|".join(slot_names)
            section_path = para.get("section_path", [])
            # chapter 标识优先用 title（修复后正文段落已继承所属章节标题）；
            # title 缺失时取 section_path 最后一级（如 ["1","1.2","1.2.2"] → "1.2.2"），
            # 不要全层 join（会得到 "1.1.2.1.2.2" 乱码）。
            chapter = (para.get("title", "") or "").strip() or (section_path[-1] if section_path else "")
            sample_original = para.get("original", para.get("content", ""))
            metadata = template.get("metadata", {})

            template_id = await self.repo.upsert_learned_template(
                domain_code=domain_code,
                chapter=chapter,
                generalized=generalized,
                slots=slots,
                slot_signature=slot_signature,
                sample_original=sample_original,
                extra_meta=metadata,
                report_type_code=report_type_code,
                attribution=attribution,
            )
            if template_id:
                template_ids.append(template_id)
            saved += 1

        if saved > 0:
            # [pisuan-custom] W3：写时聚合——min-permissive + 归因集
            await self._aggregate_template_scopes(template_ids, task_id)
            logger.info(f"模板回流完成: 领域={domain_code}, 保存/更新={saved} 个模板")
        return saved

    async def reingest_task(self, task_id: str, knowledge_base_id: str | None = None) -> dict[str, Any] | None:
        """再入库：重新处理并入库已提交的任务"""
        task = await self.repo.get_task_with_domain(task_id)
        if not task:
            return None

        # 与 TASK_STATUS_EDGES 同宽：再入库要求曾入库，仅 COMMIT_*（→INGESTING reingest 入口边）
        # 可发起；UPLOADED/WAITING_REVIEW 等直接拒绝（路由层捕获 ValueError 返回前端）
        if task.status not in ("COMMITTED", "COMMIT_PARTIAL", "COMMIT_FAILED"):
            raise ValueError(f"任务尚未入库完成（{task.status}），无法再入库")

        # 生成新的入库任务ID
        ingest_task_id = f"reingest_{task_id}"

        if knowledge_base_id:
            await self.repo.assert_kb_attribution_compatible(
                knowledge_base_id,
                task_id=task_id,
                region_key=getattr(task, "region_key", None),
                scope=getattr(task, "scope", None),
                project_name=getattr(task, "project_name", None),
            )

        # 注册到任务中心进行重新入库
        try:
            await enqueue_domain_factory_job(
                name=f"知识工厂再入库: {task.file_name}",
                job_type="domain_factory_reingest",
                payload={
                    "task_id": task_id,
                    "domain_factory_task_id": task_id,
                    "knowledge_base_id": knowledge_base_id,
                    "file_name": task.file_name,
                    "reingest": True,
                },
            )
            logger.info(f"已注册再入库任务到任务中心: {task_id}")
            # C-1：enqueue 成功后才清归属字段（committed_at/reviewer）；失败时任务保持
            # 完整原终态，可再次发起。状态迁移（→INGESTING）仍由 worker 侧入口写点承担
            # （fail_domain_factory_ingest 自 worker 起跑即覆盖收敛）。
            task = await self.repo.update_task(
                task_id,
                {
                    "committed_at": None,
                    "reviewer": None,
                },
            )
        except Exception as e:
            logger.warning(f"注册再入库任务失败: {task_id}")
            raise ValueError(f"再入库任务注册失败，请稍后重试: {e}") from e

        result = task.to_summary_dict() if task else None
        if result:
            result["ingest_task_id"] = ingest_task_id
        return result

    async def _reingest_pipeline_async(self, context) -> dict[str, Any]:
        """再入库流水线异步执行 - Markdown 方案入库（LightRAG 结构化入库已退役）[pisuan-custom]"""
        from pisuan.modules.domain_factory.services.domain_factory_service import get_domain_factory_service

        task_id = context.payload.get("task_id")
        knowledge_base_id = context.payload.get("knowledge_base_id")

        if not task_id:
            return {"error": "task_id not found"}

        service = get_domain_factory_service()
        task = await service.repo.get_task_with_domain(task_id)

        if not task:
            return {"error": "task not found"}

        try:
            # 获取任务详情
            task_detail = await service.get_task_detail(task_id)

            # 使用任务记录中的 knowledge_base_id 作为回退
            if not knowledge_base_id:
                knowledge_base_id = task.knowledge_base_id

            # C-1：再入库同样走 INGESTING 中间态，durable 中断由 fail_domain_factory_ingest 收敛。
            # 有目标库时在同一事务内锁定库归属；无库的纯图重建保留旧行为。
            if knowledge_base_id:
                ingest_task = await service.repo.begin_ingest(
                    task_id,
                    ingest_task_id=f"reingest_{task_id}",
                    knowledge_base_id=knowledge_base_id,
                )
                if ingest_task is not None:
                    task_detail["knowledge_base_id"] = ingest_task.knowledge_base_id
                    task_detail["project_name"] = ingest_task.project_name
                    task_detail["region_label"] = ingest_task.region_label
                    task_detail["region_key"] = ingest_task.region_key
                    task_detail["scope"] = ingest_task.scope
            else:
                await service.repo.update_task(task_id, {"status": "INGESTING"})
            await context.set_progress(10.0, "正在准备再入库...")
            await context.set_message("正在准备再入库...")

            # 执行入库
            if knowledge_base_id:
                await context.set_progress(30.0, "正在组装入库内容...")
                await context.set_message("正在组装入库内容...")

                from pisuan.modules.knowledge.file_status import FileStatus
                from pisuan.modules.knowledge.runtime import knowledge_base as kb_manager

                ingest_markdown = self._build_ingest_markdown(task_detail)

                await context.set_progress(40.0, "正在写入知识库...")
                await context.set_message("正在写入知识库...")

                kb_instance = await kb_manager.get_kb_executor(knowledge_base_id)
                if not kb_instance:
                    raise ValueError(f"知识库 {knowledge_base_id} 不存在")

                file_name = task_detail.get("file_name", f"domain_factory_{task_id}.md")
                # C-1 幂等：确定性 ID 掺 kb_id（同 commit 侧口径，换库重提不产生孤儿向量）
                file_id = f"df_ri_{hashstr(task_id + '|' + knowledge_base_id, 12)}"

                # 1. 保存 Markdown 到 MinIO
                markdown_url = ""
                if hasattr(kb_instance, "_save_markdown_to_minio"):
                    markdown_url = await kb_instance._save_markdown_to_minio(knowledge_base_id, file_id, ingest_markdown)

                # 上传原文件到 MinIO(供预览/下载,path 指向原文件而非 markdown)
                original_url, original_size = await self._upload_original_to_minio(
                    knowledge_base_id, file_id, task_detail.get("storage_path", ""), file_name
                )

                # 2. 创建文件记录，直接设为 PARSED 状态（写入知识库文件表，供 index_file 消费）
                file_meta = {
                    "file_id": file_id,
                    "kb_id": knowledge_base_id,
                    "filename": file_name,
                    "original_filename": file_name,
                    "file_type": Path(file_name).suffix.lower().lstrip(".") or "bin",
                    "path": original_url or markdown_url,
                    "markdown_file": markdown_url,
                    "status": FileStatus.PARSED,
                    "content_hash": hashstr(ingest_markdown),
                    "size": original_size or len(ingest_markdown),
                    "content_type": "domain_factory",
                    "processing_params": {},
                    "is_folder": False,
                }
                await kb_instance._persist_file_meta(file_id, file_meta)

                await context.set_progress(50.0, "正在写入知识库...")
                await context.set_message("正在写入知识库...")

                # 3. [pisuan-custom] Markdown ingestion only (structured LightRAG path retired).
                await kb_manager.index_file(knowledge_base_id, file_id)
                logger.info(f"再入库成功: {task_id} -> 知识库 {knowledge_base_id}, file_id={file_id}")
            else:
                logger.warning(f"再入库任务 {task_id} 未指定目标知识库，跳过入库")

            # 构建知识图谱
            await context.set_progress(80.0, "正在构建知识图谱...")
            await context.set_message("正在构建知识图谱...")

            try:
                from pisuan.modules.domain_factory.services.graph_builder import GraphBuilder

                graph_builder = GraphBuilder()
                doc_id = f"doc_{task_id}"
                source_paragraphs = task_detail.get("source_paragraphs", [])
                domain_label = task_detail.get("domain_label", "")
                base_info = task_detail.get("base_info", {})
                raw_markdown = task_detail.get("raw_markdown") or ""
                document_key = f"content_{hashstr(raw_markdown)}" if raw_markdown else None

                if source_paragraphs:
                    entity_rules = await self._load_entity_relation_rules()
                    graph_stats = graph_builder.build_knowledge_graph(
                        kb_id=knowledge_base_id or "",
                        doc_id=doc_id,
                        doc_title=task_detail.get("file_name", ""),
                        source_paragraphs=source_paragraphs,
                        domain_label=domain_label,
                        base_info=base_info,
                        domain_code=GENERAL_DOMAIN_CODE,  # 去领域化：图谱 scoping 键恒通用域
                        report_type_code=self._normalize_report_type_for_graph(task_detail.get("report_type_code") or ""),
                        document_key=document_key,
                        project_name=task_detail.get("project_name") or "",
                        region_key=task_detail.get("region_key") or "",
                        scope=task_detail.get("scope") or "",
                        entity_rules=entity_rules,
                        kb_attribution_mode=await self.repo.get_kb_attribution_mode(knowledge_base_id),
                    )
                    logger.info(f"知识图谱构建完成: {graph_stats}")
                    graph_builder.close()
            except Exception as e:
                logger.warning(f"知识图谱构建失败（不阻断再入库）: {e}")

            await context.set_progress(90.0, "正在完成...")
            await context.set_message("正在完成...")

            # 更新任务状态
            await service.repo.update_task(
                task_id,
                {
                    "status": "COMMITTED",
                    "ingest_task_id": f"reingest_{task_id}",  # C-1 幂等：确定性标识
                    # C-1：终态时间随 reingest 成功落（对齐 commit 管线终态写）
                    "committed_at": utc_now(),
                },
            )

            await context.set_progress(100.0, "再入库完成")
            await context.set_message("再入库完成")

            return {
                "task_id": task_id,
                "status": "COMMITTED",
                "message": "再入库流水线执行完成",
            }

        except Exception as e:
            logger.exception(f"再入库流水线执行失败: {task_id}")
            # 终态守卫：仅 INGESTING 可落 COMMIT_FAILED（非法边会 ValueError 逃逸 except）；
            # INGESTING 写点前崩溃保持 COMMITTED 可重发，终态后异常不覆盖真实终态
            current = await service.repo.get_task(task_id)
            if current is not None and current.status == "INGESTING":
                await service.repo.update_task(
                    task_id,
                    {"status": "COMMIT_FAILED", "error_message": f"再入库流水线执行失败: {e}"},
                )
            else:
                await service.repo.update_task(
                    task_id,
                    {"error_message": f"再入库流水线执行失败: {e}"},
                )
            await context.set_progress(100.0, f"执行失败: {str(e)}")
            return {"error": str(e)}

    async def delete_task(self, task_id: str) -> bool:
        """删除任务及其可检索的派生数据。

        先清理知识库文件/向量和 Neo4j 文档图，任一失败保留 PostgreSQL task 行，
        让用户重试；最后删除 task 行和本地源文件，避免删除成功后仍被检索命中。
        """
        task = await self.repo.get_task(task_id)
        if not task:
            return False
        if task.status in ("PARSING", "EXTRACTING", "GENERALIZING", "INGESTING"):
            raise ValueError(f"任务正在执行中（{task.status}），请稍后再删除")

        await self._delete_task_kb_copies(task)
        self._delete_task_graph(task_id)

        deleted = await self.repo.delete_task(task_id)
        if not deleted:
            return False

        if task.storage_path:
            try:
                path = Path(task.storage_path)
                if path.exists():
                    path.unlink()
            except Exception as e:
                logger.warning(f"Failed to delete task file {task.storage_path}: {e}")
        return True

    async def _delete_task_kb_copies(self, task: Any) -> None:
        """删除任务在当前知识库中的首次入库与再入库文件副本。"""
        kb_id = getattr(task, "knowledge_base_id", "") or ""
        if not kb_id:
            return

        from pisuan.modules.knowledge.base import KBNotFoundError
        from pisuan.modules.knowledge.runtime import knowledge_base as kb_manager

        for file_id in domain_factory_file_ids(task.id, kb_id):
            try:
                await kb_manager.delete_file(kb_id, file_id)
            except KBNotFoundError:
                logger.warning(f"删除任务 {task.id} 的知识库副本跳过：知识库 {kb_id} 不存在")
                return

    def _delete_task_graph(self, task_id: str) -> None:
        """删除任务的 Neo4j 文档图；Neo4j 不可用时抛错以保留 task 供重试。"""
        from pisuan.modules.domain_factory.services.graph_builder import GraphBuilder

        builder = GraphBuilder()
        try:
            result = builder.delete_document_graph(f"doc_{task_id}")
        finally:
            builder.close()
        if result.get("error"):
            raise RuntimeError(f"删除任务 {task_id} 的图谱失败: {result['error']}")
        if result.get("skipped") and result.get("reason") != "document_not_found":
            raise RuntimeError(f"删除任务 {task_id} 的图谱跳过：Neo4j 不可用")

    async def retry_task(self, task_id: str) -> dict[str, Any] | None:
        task = await self.repo.get_task_with_domain(task_id)
        if not task:
            return None
        # 运行中/入库中任务禁止重复重试（路由层捕获 ValueError 返回给前端）
        if task.status in ("PARSING", "GENERALIZING", "INGESTING"):
            raise ValueError(f"任务正在执行中（{task.status}），请稍后再试")
        # P0-3 断点续跑：FAILED 且熔断时已保存段落 → 只补泛化失败段；无段落（解析失败等）全卷重跑。
        # 续跑资格由数据判定而非独立状态（FAILED_PROVIDER 已砍除）
        resume = task.status == "FAILED" and bool(task.source_paragraphs)
        original_status = task.status  # C-3：入队失败时恢复原状态（保住 FAILED 续跑资格）

        updated_task = await self.repo.update_task(task_id, {"status": "UPLOADED", "error_message": None})

        # 重新提交到 Tasker 队列
        domain = await self.repo.get_domain_by_id(updated_task.domain_id)
        domain_code = domain.code if domain else "unknown"
        try:
            await enqueue_domain_factory_job(
                name=f"知识工厂: {updated_task.file_name}",
                job_type="domain_factory",
                payload={
                    "task_id": task_id,
                    "domain_factory_task_id": task_id,
                    "domain_code": domain_code,
                    "domain_name": domain.name if domain else "",
                    "file_name": updated_task.file_name,
                    "resume": resume,
                },
            )
            logger.info(f"重试任务已注册到任务中心: {task_id}")
        except Exception as e:
            logger.warning(f"重试任务注册任务中心失败: {e}")
            # C-3 兜底：任务已置 UPLOADED 但无人执行，恢复重试前状态原值
            # （原状态 FAILED 且已存段落时，续跑资格由数据保留，不受影响）
            restored = await self.repo.update_task(
                task_id,
                {"status": original_status, "error_message": f"任务队列注册失败，请重试: {e}"},
            )
            if restored is not None:
                updated_task = restored
            return updated_task.to_summary_dict()

        return updated_task.to_summary_dict()

    # ========== Prompt Config ==========

    async def get_prompt_config(self) -> dict[str, Any]:
        default_config = {
            "extract_prompt": "你是一个专业的文档信息提取助手。请从以下文档中提取结构化信息。",
            "template_prompt": "请将以下文本泛化为包含槽位的模板格式。",
            "schema_generation_prompt": "请根据领域知识生成标准的Schema配置。",
        }
        configs = await self.repo.list_prompt_configs()
        if not configs:
            return {"config": default_config}
        result = {}
        for cfg in configs:
            result[f"{cfg['prompt_type']}_prompt"] = cfg.get("template", "")
        if not result:
            result = default_config
        return {"config": result}

    async def save_prompt_config(self, config_data: dict[str, Any]) -> bool:
        try:
            for prompt_type, template in config_data.items():
                # API 键形如 {type}_prompt（与 get_prompt_config 返回键对称），
                # DB/消费端用裸 prompt_type（_load_prompt_templates → 泛化管线
                # templates.get("template")），落库前剥后缀（bug-4244）。
                await self.repo.upsert_prompt_config(None, prompt_type.removesuffix("_prompt"), template)
            self._invalidate_prompt_cache()
            return True
        except Exception as e:
            logger.error(f"Failed to save prompt config: {e}")
            return False

    # ========== Context & Section Routing ==========

    async def get_contexts(self) -> dict[str, Any]:
        # 统计学习模板和实体数
        template_count = await self.repo.count_learned_templates()
        try:
            from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository

            entity_repo = DomainEntityRepository()
            entity_count = len(await entity_repo.list_all())
        except Exception:
            entity_count = 0

        # 锚定通用域行（去领域化：保证 contexts 恒返回通用域单元素，全新库亦成立）
        await self.repo.get_or_create_general_domain()

        # 从数据库查询领域（去领域化：仅暴露通用域，历史域行冻结保留不外露）
        domains = [d for d in await self.repo.list_domains() if d.get("code") == GENERAL_DOMAIN_CODE]

        # 统计每个领域的已入库任务数
        committed_count = 0
        for d in domains:
            committed_count += await self.repo.count_committed_tasks(d.get("code", ""))

        # 从数据库查询报告类型
        report_types = await self.repo.list_report_types()

        # 按 domain_code 分组（仅保留通用域键，历史域编码行不外露）
        report_types_by_domain: dict[str, list] = {}
        for rt in report_types:
            dc = rt.get("domain_code", "")
            if dc == GENERAL_DOMAIN_CODE:
                report_types_by_domain.setdefault(dc, []).append(rt)

        return {
            "domains": domains,
            "report_types": report_types_by_domain,
            "stats": {
                "learned_templates": template_count,
                "entity_count": entity_count,
                "committed_tasks": committed_count,
            },
        }

    # ========== Section Routing ==========

    # ========== Standard Code Mapping ==========

    # ========== Entity Evolution（实体进化回路） ==========

    async def _auto_map_slots_to_entity_properties(self, paragraphs: list[dict], domain_code: str | None = None) -> int:
        """自动映射 slot name 到 entity.property，填充 entity_ref。

        从 DB 读取所有实体及其 properties 列表，对每个空槽做两级确定性匹配
        （唯一精确 → 唯一包含，见 _match_slot_to_property；宁缺勿错）：

        匹配成功 → slot.entity_ref = "entity_key.property_key"（属性 key，非 name_cn）
        """
        from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository

        repo = DomainEntityRepository()
        entities = await repo.list_all(domain_code=domain_code)

        if not entities:
            return 0

        # 构建 property 索引: {prop_name: (entity_key, prop)}
        prop_index: dict[str, list[tuple[str, dict]]] = {}
        for e in entities:
            ek = e.get("entity_key", "")
            if not ek:
                continue
            props = e.get("properties", []) or []
            if isinstance(props, dict):
                # dict 格式: {prop_key: {name_cn, ...}}
                for pk, pv in props.items():
                    name = (pv.get("name_cn") or pk).strip()
                    if name:
                        prop_index.setdefault(name, []).append((ek, pk, pv))
            else:
                # list 格式: [{key, name_cn, value_type, unit, ...}]
                for p in props:
                    if not isinstance(p, dict):
                        continue
                    name = (p.get("name_cn") or "").strip()
                    prop_key = str(p.get("key") or "").strip()
                    if name and prop_key:
                        prop_index.setdefault(name, []).append((ek, prop_key, p))
                        # 同义词索引：与 name_cn 同权参与精确/包含匹配，唯一性门禁不变
                        for syn in p.get("synonyms") or []:
                            sname = str(syn or "").strip()
                            if sname and sname != name:
                                prop_index.setdefault(sname, []).append((ek, prop_key, p))

        if not prop_index:
            return 0

        mapped = 0
        for para in paragraphs:
            tmpl = para.get("template")
            if not isinstance(tmpl, dict):
                continue
            slots = tmpl.get("slots", [])
            for slot in slots:
                if slot.get("entity_ref"):
                    continue  # 已映射
                slot_name = (slot.get("name") or "").strip()
                if not slot_name:
                    continue

                match = self._match_slot_to_property(slot_name, prop_index)
                if match:
                    slot["entity_ref"] = f"{match[0]}.{match[1]}"
                    mapped += 1

        return mapped

    @staticmethod
    def _match_slot_to_property(slot_name: str, prop_index: dict[str, list[tuple[str, str, dict]]]) -> tuple[str, str] | None:
        """确定性匹配：唯一精确 → 唯一包含；宁缺勿错（bug-4288 收紧）。

        1. 精确：slot.name 等于某 property.name_cn，且该属性名全库唯一
        2. 包含：slot.name 与 property.name_cn 互相包含（较短方 ≥3 字），
           且全部命中收敛到唯一 (entity_key, prop_key)

        歧义（多实体同名 / 包含多候选）一律返回 None，留给人工审核与 LLM discover 流；
        原第三级「≥2 字交集模糊匹配」已删除——它按 dict 插入序先到先得，
        是 69.9% 系统性错绑的来源（井田名称→noise_equipment.equipment_name 等）。
        """
        # 1. 精确唯一
        hits = prop_index.get(slot_name)
        if hits:
            unique = {(ek, pk) for ek, pk, _ in hits}
            if len(unique) == 1:
                ek, pk, _ = hits[0]
                return (ek, pk)
            return None  # 精确歧义：≥2 实体拥有同名属性，不猜

        # 2. 包含唯一（较短方 ≥3 字，剔除“数值”类 2 字噪声）
        candidates: set[tuple[str, str]] = set()
        for prop_name, matches in prop_index.items():
            if (prop_name in slot_name or slot_name in prop_name) and min(len(prop_name), len(slot_name)) >= 3:
                candidates.update((ek, pk) for ek, pk, _ in matches)
        if len(candidates) == 1:
            return next(iter(candidates))
        return None

    async def discover_entities_task(self, task_id: str) -> dict[str, Any]:
        """异步后台任务：识别新实体/属性 + 对当前 slot 执行实体属性绑定。

        三步：
        1. 规则匹配：_auto_map_slots_to_entity_properties 直接绑定能命中的 slot
        2. LLM 分析剩余未绑定 slot：建议新实体/属性 + 语义绑定建议
        3. LLM 的 bind_slot 建议直接应用绑定；new_entity/add_property 存 metadata 待人工确认
        """
        detail = await self.get_task_detail(task_id)
        if not detail:
            return {"error": "任务不存在"}

        paragraphs = detail.get("source_paragraphs", [])
        domain_code = GENERAL_DOMAIN_CODE  # 去领域化：实体匹配只认通用域

        # ---- 步骤 1: 规则匹配自动绑定 ----
        rule_bound = await self._auto_map_slots_to_entity_properties(paragraphs, domain_code=domain_code)

        # ---- 步骤 2: 收集仍未绑定的 slot（按名称去重，统计出现频次）----
        slot_freq: dict[str, dict] = {}
        for para in paragraphs:
            tmpl = para.get("template")
            if not isinstance(tmpl, dict):
                continue
            for slot in tmpl.get("slots", []):
                if slot.get("entity_ref"):
                    continue
                name = slot.get("name", "").strip()
                if not name:
                    continue
                if name not in slot_freq:
                    slot_freq[name] = {
                        "name": name,
                        "type": slot.get("type", ""),
                        "description": slot.get("description", ""),
                        "count": 0,
                        "paragraphs": [],
                    }
                slot_freq[name]["count"] += 1
                slot_freq[name]["paragraphs"].append(para.get("title", "")[:60])

        # 置信度过滤：>=3 段落出现
        candidates = [s for s in slot_freq.values() if s["count"] >= 3]

        if not candidates:
            if rule_bound > 0:
                await self.repo.update_task(task_id, {"source_paragraphs": paragraphs})
            return {
                "message": "所有 slot 已绑定或无满足置信度阈值的候选",
                "proposals": [],
                "total": 0,
                "bound": rule_bound,
            }

        # ---- 步骤 3: 加载已有实体（含属性）供 LLM 参考 ----
        from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository

        repo = DomainEntityRepository()
        entities = await repo.list_all(domain_code=domain_code)

        # ---- 步骤 4: LLM 分析 ----
        prompt = self._build_discovery_prompt(candidates, entities, domain_code)
        from pisuan.modules.models.chat import select_model

        model = select_model(model_spec=(await system_options.get())["default_model"])
        response = await model.call(prompt)
        text = response.content if hasattr(response, "content") else str(response)
        proposals = self._parse_discovery_response(text)

        # ---- 步骤 5: bind_slot 建议直接应用绑定，其余存 metadata 待确认 ----
        bind_suggestions = [p for p in proposals if p.get("suggestion_type") == "bind_slot"]
        pending_proposals = [p for p in proposals if p.get("suggestion_type") != "bind_slot"]

        llm_bound = 0
        if bind_suggestions:
            bind_map = {
                b.get("slot_name", ""): b.get("entity_ref", "") for b in bind_suggestions if b.get("slot_name") and b.get("entity_ref")
            }
            for para in paragraphs:
                tmpl = para.get("template")
                if not isinstance(tmpl, dict):
                    continue
                for slot in tmpl.get("slots", []):
                    if slot.get("entity_ref"):
                        continue
                    ref = bind_map.get(slot.get("name", "").strip())
                    if ref:
                        slot["entity_ref"] = ref
                        llm_bound += 1

        # 保存绑定结果
        if rule_bound > 0 or llm_bound > 0:
            await self.repo.update_task(task_id, {"source_paragraphs": paragraphs})

        # 写入 metadata（仅待确认的建议）
        existing_meta = (detail.get("template_metadata") or {}) if isinstance(detail.get("template_metadata"), dict) else {}
        await self.repo.update_task(
            task_id,
            {
                "template_metadata": {
                    **existing_meta,
                    "entity_proposals": pending_proposals,
                    "discovery_status": "completed",
                }
            },
        )

        return {"proposals": pending_proposals, "total": len(pending_proposals), "bound": rule_bound + llm_bound}

    def _build_discovery_prompt(self, candidates: list[dict], entities: list[dict], domain_code: str) -> str:
        """构建 LLM prompt：将候选 slot 匹配到实体/属性"""
        candidate_text = "\n".join(
            f"- {c['name']} (类型={c['type']}, 出现{c['count']}次, 描述={c.get('description', '')})" for c in candidates[:50]
        )

        # 实体列表带属性（供 bind_slot 建议使用）
        entity_lines = []
        for e in entities[:40]:
            props = e.get("properties", []) or []
            prop_names = []
            if isinstance(props, list):
                prop_names = [f"{p.get('key', '')}({p.get('name_cn', '')})" for p in props[:10] if isinstance(p, dict)]
            prop_desc = f" 属性: {', '.join(prop_names)}" if prop_names else ""
            entity_lines.append(f"- {e.get('name_cn', '')} ({e.get('entity_key', '')}) [{e.get('category', '')}]{prop_desc}")
        entity_text = "\n".join(entity_lines)

        CATEGORIES = """entity categories (6):
- project_basic: 基础工程实体 (项目、产能、开采技术、建设性质)
- natural_env: 自然环境实体 (地形、气候、水文、地质、生态、土壤)
- env_quality: 环境质量与污染源实体 (空气、水、噪声、固废、排放)
- sensitive_target: 敏感目标与空间实体 (居民点、红线、文物、保护区)
- measures_regulation: 措施与法规实体 (治理措施、监测计划、法规标准)
- impact_assessment: 环境影响评价实体 (预测模型、评价结论)"""

        return f"""你是煤矿环评领域专家。以下是文档中提取的未绑定 slot 变量，需要将其归类到实体体系。

{CATEGORIES}

已有实体（含属性）:
{entity_text}

候选 slot:
{candidate_text}

请输出 JSON 数组，每个元素可以是以下三种之一：
1. bind_slot: slot 语义上匹配到某个已有实体的已有属性（优先选择此项）
{{"suggestion_type":"bind_slot","slot_name":"候选slot的名称","entity_ref":"entity_key.prop_key","confidence":0.9}}

2. add_property: slot 属于已有实体但需要新增属性
{{"suggestion_type":"add_property","target_entity_key":"已有实体的key","slot_name":"候选slot的名称","proposed_property":{{"key":"prop_key","name_cn":"属性名","value_type":"number|string","unit":"单位"}},"confidence":0.8}}

3. new_entity: 无可归属实体，创建全新实体
{{"suggestion_type":"new_entity","entity_key":"snake_key","name_cn":"中文名","category":"6分类之一","properties":[{{"key":"prop_key","name_cn":"属性中文","value_type":"number|string|boolean","unit":"单位"}}],"confidence":0.8}}

要求：
- 优先 bind_slot（已有属性能语义匹配就绑定），其次 add_property，最后 new_entity
- 每个 slot 必须出现在一条建议中
- 可合并的连续值（如最高值+最低值+单位）合并为一个属性的子字段
- 属性 key 用英文 snake_case
- 严格 JSON 数组格式输出，不要包含注释
"""

    @staticmethod
    def _parse_discovery_response(text: str) -> list[dict]:
        """解析 LLM 返回的 JSON 数组"""
        import json
        import re

        m = re.search(r"\[[\s\S]*\]", text)
        if not m:
            return []
        try:
            return json.loads(m.group())
        except (json.JSONDecodeError, ValueError):
            return []

    def _collect_unrecognized_slots(self, paragraphs: list[dict]) -> list[dict[str, Any]]:
        """从泛化结果中收集未匹配到实体的插槽"""
        seen_names: set[str] = set()
        slots: list[dict[str, Any]] = []
        for para in paragraphs:
            template = para.get("template", {})
            if not isinstance(template, dict):
                continue
            for slot in template.get("slots", []):
                if slot.get("entity_ref"):
                    continue  # 已匹配，跳过
                name = slot.get("name", "")
                if not name or name in seen_names:
                    continue
                seen_names.add(name)
                slots.append(
                    {
                        "name": name,
                        "type": slot.get("type", ""),
                        "description": slot.get("description", ""),
                        "data_source": slot.get("data_source", slot.get("suggested_source", "")),
                        "paragraph_title": para.get("title", ""),
                        "content_preview": para.get("content", "")[:200],
                    }
                )
        return slots

    async def get_proposed_entities(self, task_id: str) -> dict[str, Any]:
        """使用 LLM 将未识别插槽整理为新实体建议，供用户确认后保存到实体库

        分两步处理：
        1. 先匹配已有实体的属性（插槽可能是已有实体缺失的属性）
        2. 剩余的插槽交给 LLM 判断是独立实体还是某个实体的属性
        """
        detail = await self.get_task_detail(task_id)
        if not detail:
            return {"entities": [], "message": "任务不存在"}

        template_metadata = detail.get("template_metadata") or {}
        raw_slots = template_metadata.get("unrecognized_slots", [])
        if not raw_slots:
            return {"entities": [], "message": "没有未识别的插槽"}

        domain_code = GENERAL_DOMAIN_CODE  # 去领域化：实体归属恒通用域

        # 获取领域名称
        domain_obj = await self.repo.get_domain_by_code(domain_code) if domain_code else None
        domain_name_str = domain_obj.name if domain_obj else domain_code or "通用"

        # 获取现有实体完整结构（含属性）
        existing_entities = await self._get_existing_entities_full(domain_code)

        # 第一步：匹配已有实体的属性
        property_proposals, remaining_slots = self._match_slots_to_existing_entities(raw_slots, existing_entities)

        # 第二步：剩余插槽交给 LLM 判断
        entity_proposals = []
        if remaining_slots:
            prompt = self._build_entity_proposal_prompt(remaining_slots, existing_entities, domain_name_str)
            try:
                from pisuan.modules.models.chat import select_model

                model = select_model(model_spec=(await system_options.get())["default_model"])
                response = await model.call(prompt)
                text = response.content if hasattr(response, "content") else str(response)
                entity_proposals = self._parse_entity_proposal_response(text)
            except Exception as e:
                logger.warning(f"LLM 实体建议生成失败: {e}")

        return {
            "entities": property_proposals + entity_proposals,
            "raw_slots": raw_slots,
            "matched_count": len(property_proposals),
            "new_count": len(entity_proposals),
            "domain_code": domain_code,
        }

    async def confirm_proposed_entities(self, task_id: str, entities: list[dict[str, Any]]) -> dict[str, Any]:
        """将用户确认的实体/属性保存到数据库实体库

        支持两种类型：
        - new_entity: 创建新实体
        - add_property: 向已有实体追加属性
        """
        detail = await self.get_task_detail(task_id)
        if not detail:
            return {"saved": 0, "error": "任务不存在"}

        domain_code = GENERAL_DOMAIN_CODE  # 去领域化：实体归属恒通用域

        from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository
        from pisuan.modules.domain_factory.services.domain_entity_service import DomainEntityService, validate_key

        repo = DomainEntityRepository()
        saved = 0
        skipped = 0
        rejected: list[dict[str, str]] = []

        def reject(key: str, reason: str) -> None:
            """统一记账：跳过即留痕，避免前端只看到「已保存」却不知丢了什么。"""
            nonlocal skipped
            skipped += 1
            rejected.append({"key": key, "reason": reason})
            logger.warning(f"实体确认跳过 {key or '-'}: {reason}")

        for entity_data in entities:
            if not entity_data.get("_confirmed"):
                reject(entity_data.get("entity_key", ""), "未经用户确认")
                continue

            suggestion_type = entity_data.get("suggestion_type", "new_entity")

            if suggestion_type == "add_property":
                # 向已有实体追加属性
                target_key = entity_data.get("target_entity_key") or entity_data.get("entity_key", "")
                if not target_key:
                    reject("", "缺少目标实体 key")
                    continue
                existing = await repo.get_by_key(target_key, domain_code=domain_code)
                if not existing:
                    reject(target_key, "目标实体不存在")
                    continue
                proposed_prop = entity_data.get("proposed_property", {})
                if not proposed_prop:
                    reject(target_key, "缺少属性定义")
                    continue
                try:
                    proposed_prop = DomainEntityService.normalize_properties([proposed_prop])[0]
                except ValueError as exc:
                    reject(target_key, str(exc))
                    continue
                current_props = list(existing.properties or [])
                # 去重
                existing_keys = {p.get("key", "") for p in current_props}
                if proposed_prop.get("key", "") not in existing_keys:
                    current_props.append(proposed_prop)
                    await repo.update(existing.entity_id, {"properties": current_props})
                    saved += 1
                    logger.info(f"追加属性到 {existing.name_cn}: {proposed_prop.get('name_cn', '')}")
                else:
                    reject(target_key, f"属性 `{proposed_prop.get('key', '')}` 已存在")

            else:
                # 创建新实体
                entity_key = entity_data.get("entity_key", "")
                name_cn = entity_data.get("name_cn", "")
                if not entity_key or not name_cn:
                    reject(entity_key, "缺少实体 key 或中文名")
                    continue
                try:
                    entity_key = validate_key(entity_key, "entity_key")
                    value_type = DomainEntityService.normalize_value_type(entity_data.get("value_type", "String"))
                    properties = DomainEntityService.normalize_properties(entity_data.get("properties") or [])
                except ValueError as exc:
                    reject(entity_key, str(exc))
                    continue
                existing = await repo.get_by_key(entity_key, domain_code=domain_code)
                if existing:
                    reject(entity_key, "实体已存在（如需改定义请到实体构建器编辑）")
                    continue
                data = {
                    "entity_id": str(uuid.uuid4()),
                    "entity_key": entity_key,
                    "name_cn": name_cn,
                    "category": entity_data.get("category", "其他"),
                    "domain_code": domain_code,
                    "value_type": value_type,
                    "unit": entity_data.get("unit", ""),
                    "is_list_type": entity_data.get("is_list_type", False),
                    "description": entity_data.get("description", ""),
                    "synonyms": entity_data.get("synonyms", []),
                    "properties": properties,
                    "relation_rules": [],
                    "metadata": {
                        "source": "etl_proposal",
                        "task_id": task_id,
                        "confidence": entity_data.get("confidence", 0),
                    },
                }
                await repo.create(data)
                saved += 1
                logger.info(f"保存新实体: {name_cn} ({entity_key})")
                # [pisuan-custom] W3：B 类实体确认 → 区域事实草稿（C 类/非 B 类自动拒绝）
                try:
                    task_row = await self.repo.get_task(task_id)
                    fact_status = await self._insert_facts_for_entity(task_id, task_row, entity_data)
                    if fact_status == "created":
                        logger.info(f"区域事实草稿: {name_cn} ({entity_key})")
                except Exception as fact_err:
                    logger.warning(f"区域事实写入失败（不影响实体保存）: {fact_err}")

        # 触发同领域待审核任务的重映射
        remapped = 0
        try:
            remapped = await self._remap_waiting_review_tasks(domain_code)
            if remapped > 0:
                logger.info(f"实体确认后重映射: {remapped} 个任务已更新")
        except Exception as remap_err:
            logger.warning(f"实体重映射失败（不影响实体保存）: {remap_err}")

        return {"saved": saved, "skipped": skipped, "remapped": remapped, "rejected": rejected}

    async def remap_waiting_review_tasks(self, domain_code: str) -> int:
        """公开入口：实体定义变更后刷新待审核任务的 entity_ref。"""
        return await self._remap_waiting_review_tasks(domain_code)

    async def _remap_waiting_review_tasks(self, domain_code: str) -> int:
        """对同领域 WAITING_REVIEW 任务重新映射插槽的 entity_ref

        匹配来源有两级：
        1. 实体构建页维护的 domain_entity_schemas —— 属性被删/改名后先清空失效引用，
           再按属性名重新绑定；
        2. legacy 17 类型静态表（SlotEntityMapper）—— 保持既有行为，只填空引用。
        """
        from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository
        from pisuan.modules.domain_factory.services.entity_meta_service import SlotEntityMapper

        pending_tasks = await self.repo.list_pending_tasks_by_domain(domain_code)
        if not pending_tasks:
            return 0

        entity_index: dict[str, dict[str, Any]] = {}
        for row in await DomainEntityRepository().list_all(domain_code=domain_code):
            entity_key = str(row.get("entity_key") or "")
            if not entity_key:
                continue
            keys: set[str] = set()
            names: dict[str, str] = {}
            for prop in row.get("properties") or []:
                if not isinstance(prop, dict) or not prop.get("key"):
                    continue
                prop_key = str(prop["key"])
                keys.add(prop_key)
                name = str(prop.get("name_cn") or "").strip()
                if name:
                    names.setdefault(name, prop_key)
            entity_index[entity_key] = {"keys": keys, "names": names}
        mapper = SlotEntityMapper()
        updated = 0

        for task_summary in pending_tasks:
            task_id = task_summary["id"]
            task = await self.repo.get_task(task_id)
            if not task or not task.source_paragraphs:
                continue

            paragraphs = task.source_paragraphs
            changed = False

            # 1) 失效引用清理 + 旧格式归一：entity_ref 第二段必须是属性 key
            for para in paragraphs:
                template = para.get("template", {})
                if not isinstance(template, dict):
                    continue
                for slot in template.get("slots", []) or []:
                    ref = str(slot.get("entity_ref") or "")
                    if "." not in ref:
                        continue
                    entity_key, _, prop = ref.partition(".")
                    known = entity_index.get(entity_key)
                    if known is None:
                        # 点号引用头不在活跃实体库 = 实体已删除/从未落库 → 清空等待重绑。
                        # legacy 静态表引用是裸键（无点号），已在上面 "." not in ref 跳过；
                        # 这里 continue 会让已删实体的点号引用永不清除（悬空头累积）。
                        slot["entity_ref"] = ""
                        changed = True
                        continue
                    if prop in known["keys"]:
                        continue
                    if prop in known["names"]:  # 历史数据用 name_cn 作第二段 → 归一为 key
                        slot["entity_ref"] = f"{entity_key}.{known['names'][prop]}"
                    else:  # 属性已删除或改名 → 清空，等待重新绑定
                        slot["entity_ref"] = ""
                    changed = True

            # 2) legacy 静态表回填（仅空引用）
            for para in paragraphs:
                template = para.get("template", {})
                if not isinstance(template, dict):
                    continue
                raw_slots = template.get("slots", [])
                if not raw_slots:
                    continue

                try:
                    mapped_slots = mapper.map_slots(raw_slots, paragraph_context=para.get("content", ""))
                except Exception:
                    continue

                for i, mapped in enumerate(mapped_slots):
                    if i >= len(raw_slots):
                        break
                    old_ref = raw_slots[i].get("entity_ref", "")
                    new_ref = mapped.get("entity_ref", "")
                    # 静态表引用必须以活跃 DB 实体为准：实体库已删除/未落库的
                    # 静态类型（如规范反例标量）不再回填，留空交步骤 3 按属性绑定
                    if new_ref and not old_ref and new_ref.partition(".")[0] in entity_index:
                        raw_slots[i]["entity_ref"] = new_ref
                        changed = True

            # 3) 实体库属性名匹配（仅空引用）
            if await self._auto_map_slots_to_entity_properties(paragraphs, domain_code=domain_code):
                changed = True

            if changed:
                await self.repo.update_task(task_id, {"source_paragraphs": paragraphs})
                updated += 1

        if updated > 0:
            logger.info(f"实体重映射完成: 领域={domain_code}, 更新={updated} 个任务")
        return updated

    async def _insert_facts_for_entity(self, task_id: str, task_row, entity_data: dict[str, Any]) -> str:
        """[pisuan-custom] W3：B 类确认实体 → 区域事实草稿；非 B 类拒绝。返回 created|skipped|not_b_class。"""
        name_cn = str(entity_data.get("name_cn", ""))
        description = str(entity_data.get("description", ""))
        content = f"{name_cn}：{description}".rstrip("：")
        fact_type = fact_type_for_category(str(entity_data.get("category", "")), content)
        if not fact_type:
            return "not_b_class"
        region_key, scope, project_name = normalize_attribution(task_row.region_key, task_row.scope or "project", task_row.project_name)
        kb_id = str(task_row.knowledge_base_id or "")
        return await self.repo.insert_regional_fact(
            fact_type=fact_type,
            content=content,
            source_task_id=task_id,
            entity_key=str(entity_data.get("entity_key", "")),
            region_key=task_row.region_key if task_row else None,
            year=extract_year(f"{name_cn} {description}"),
            source_ref=str(entity_data.get("source_ref") or ""),
            kb_id=kb_id,
            attribution=await self.repo.resolve_attribution_key(kb_id, region_key, scope, project_name),
        )

    async def confirm_region(
        self,
        task_id: str,
        region_label: str,
        region_key: str | None = None,
        scope: str | None = None,
        project_name: str | None = None,
    ) -> dict[str, Any]:
        """[pisuan-custom] W3 L3：人工归属确认——任务四列落定 + 级联（facts 确认 → 归因集模板重算）。

        scope 决定条件必填：regional 需区域，project 需项目。bound 模式下区域/项目仍参与归属键；
        库级共享模式才会把它们收敛为来源信息。
        """
        if scope is not None and scope not in VALID_SCOPES:
            return {"error": f"scope 非法: {scope}"}
        task = await self.repo.get_task(task_id)
        if task is None:
            return {"error": "任务不存在"}

        label = str(region_label or "").strip()
        key = str(region_key or "").strip() or None
        project = str(project_name or "").strip() or None
        if project_name is None:
            project = (task.project_name or "").strip() or None
        effective_scope = scope if scope is not None else task.scope
        if effective_scope is None:
            if project:
                return {"error": "项目级归属必须显式指定 scope=project"}
            if not label and not key:
                return {"error": "缺少归属层级 scope，且未提供区域"}
        elif effective_scope not in VALID_SCOPES:
            return {"error": f"任务归属层级非法: {effective_scope}"}

        rk = key or (region_key_for_label(label) if label else None)
        if not label and rk:
            label = region_label_for_key(rk) or ""
            if not label:
                return {"error": f"未登记区域标识，请填写 region_label: {rk}"}
        if label and rk is None:
            return {"error": f"未登记区域且未提供 region_key: {label}"}
        if effective_scope == "regional" and not label:
            return {"error": "区域级归属必须填写 region_label"}
        if effective_scope == "project" and not project:
            return {"error": "项目级归属必须填写 project_name"}

        patch: dict[str, Any] = {"region_label": label or None, "region_key": rk}
        if scope:
            patch["scope"] = scope
        if project_name is not None:
            patch["project_name"] = project
        await self.repo.update_task(task_id, patch)
        facts_confirmed = await self.repo.confirm_facts_for_task(task_id, rk)
        templates_recalculated = await self._reaggregate_templates_for_task(task_id)
        logger.info(
            f"归属确认: {task_id} -> region={rk or '-'} project={project or '-'} "
            f"scope={scope or task.scope or '-'} (facts={facts_confirmed}, templates={templates_recalculated})"
        )
        return {
            "region_key": rk,
            "scope": scope or task.scope,
            "project_name": project,
            "facts_confirmed": facts_confirmed,
            "templates_recalculated": templates_recalculated,
        }

    async def retire_regional_facts(self, fact_ids: list[int]) -> int:
        """[pisuan-custom] W3 泄漏处置：批量退役区域事实。"""
        return await self.repo.retire_regional_facts(fact_ids)

    async def _reaggregate_templates_for_task(self, task_id: str) -> int:
        """归因集含 task_id 的模板，按当前任务 scope 证据重算（confirm-region 级联步骤 3）。"""
        templates = await self.repo.get_learned_templates_by_contributing_task(task_id)
        if not templates:
            return 0
        return await self._aggregate_template_scopes([t["id"] for t in templates], task_id)

    async def _aggregate_template_scopes(self, template_ids: list[int], task_id: str) -> int:
        """[pisuan-custom] W3：min-permissive 模板 scope 聚合（归因集落 extra_meta.contributing_task_ids）。

        证据 = 归因集（union 本任务）内任务当前 task.scope；NULL 证据不参与；永不升级。
        """
        templates = await self.repo.get_learned_templates_by_ids(template_ids)
        if not templates:
            return 0
        contributing = sorted({task_id} | {tid for t in templates for tid in (t.get("extra_meta", {}).get("contributing_task_ids") or [])})
        scopes = await self.repo.get_task_scopes(contributing)
        updated = 0
        for t in templates:
            extra = dict(t.get("extra_meta") or {})
            ids = sorted(set(extra.get("contributing_task_ids") or []) | {task_id})
            extra["contributing_task_ids"] = ids
            new_scope = apply_min_permissive(t.get("scope"), [scopes.get(i) for i in ids])
            if new_scope != t.get("scope") or extra != (t.get("extra_meta") or {}):
                await self.repo.update_learned_template_scope(t["id"], new_scope, extra)
                updated += 1
        return updated

    def _match_slots_to_existing_entities(
        self,
        raw_slots: list[dict],
        existing_entities: list[dict],
    ) -> tuple[list[dict], list[dict]]:
        """将未识别插槽匹配到已有实体的属性。

        返回 (属性补充建议列表, 剩余未匹配的插槽列表)。
        匹配规则：插槽名称与实体名称/同义词/已有属性名有交集。
        """
        property_proposals: list[dict] = []
        matched_slot_names: set[str] = set()

        for slot in raw_slots:
            slot_name = slot.get("name", "")
            if not slot_name:
                continue

            # 尝试匹配到已有实体（作为其属性）
            for entity in existing_entities:
                entity_name = entity.get("name_cn", "")
                synonyms = entity.get("synonyms", [])
                existing_props = entity.get("properties", [])
                existing_prop_names = {p.get("name_cn", p.get("key", "")) for p in existing_props}

                # 匹配条件：插槽名出现在实体的名称/同义词的上下文中
                is_related = (
                    slot_name in entity_name
                    or entity_name in slot_name
                    or any(syn in slot_name or slot_name in syn for syn in synonyms)
                    or slot_name in existing_prop_names
                )

                if is_related and slot_name not in existing_prop_names:
                    property_proposals.append(
                        {
                            "suggestion_type": "add_property",
                            "target_entity_id": entity.get("entity_id", ""),
                            "target_entity_key": entity.get("entity_key", ""),
                            "target_entity_name": entity.get("name_cn", ""),
                            "entity_key": entity.get("entity_key", ""),
                            "name_cn": entity.get("name_cn", ""),
                            "category": entity.get("category", ""),
                            "proposed_property": {
                                "key": re.sub(r"[^a-zA-Z0-9_一-鿿]", "_", slot_name),
                                "name_cn": slot_name,
                                "value_type": slot.get("type", "String"),
                                "description": slot.get("description", ""),
                            },
                            "confidence": 0.7,
                            "context": slot.get("paragraph_title", ""),
                        }
                    )
                    matched_slot_names.add(slot_name)
                    break

        remaining = [s for s in raw_slots if s.get("name", "") not in matched_slot_names]
        return property_proposals, remaining

    def _build_entity_proposal_prompt(
        self,
        raw_slots: list[dict],
        existing_entities: list[dict],
        domain_name: str = "",
    ) -> list[dict]:
        """构建 LLM Prompt：将剩余未识别插槽整理为新实体建议

        关键：传入完整实体结构（含属性），让 LLM 准确区分实体与属性。
        """
        slot_lines = []
        for s in raw_slots:
            slot_lines.append(
                f"- 插槽名: {s['name']}"
                f"  类型: {s.get('type', '未知')}"
                f"  描述: {s.get('description', '')}"
                f"  出现段落: {s.get('paragraph_title', '')}"
            )
        slots_text = "\n".join(slot_lines)

        # 构建现有实体结构描述（含属性）
        entity_lines = []
        for e in existing_entities[:30]:
            props = e.get("properties", [])
            prop_desc = ""
            if props:
                prop_names = [p.get("name_cn", p.get("key", "")) for p in props[:8]]
                prop_desc = f"，属性: {', '.join(prop_names)}"
            synonyms = e.get("synonyms", [])
            syn_desc = f"，别名: {', '.join(synonyms[:5])}" if synonyms else ""
            entity_lines.append(f"- {e.get('name_cn', '')} ({e.get('entity_key', '')}) [{e.get('category', '')}]{prop_desc}{syn_desc}")
        existing_text = "\n".join(entity_lines) if entity_lines else "无"

        domain_name = domain_name or "通用"

        system_prompt = (
            "你是一个领域知识建模专家。"
            "你的任务是将 ETL 泛化阶段产生的未识别插槽变量整理为领域实体对象定义。"
            "\n\n关键概念区分：\n"
            "【实体对象】是独立存在的概念，有自己的属性，能在知识图谱中作为独立节点。"
            "例如：煤矿、敏感目标、河流、环保设施、法规标准。\n"
            "【实体属性】不能独立存在，必须依附于某个实体。"
            "例如：产能、面积、距离、浓度、服务年限——这些必须属于某个实体。\n\n"
            "判断规则：\n"
            "1. 如果插槽描述的是某个已有实体的特征、参数、指标，它应该是该实体的属性，而非新实体\n"
            "2. 如果插槽代表的是一个可以被独立引用和建立关系的事物，它才应该是新实体\n"
            "3. 例如「矿区面积」不是实体，它是「矿区」实体的属性；「敏感目标」是实体，因为它可以被独立引用\n"
            "4. 合并语义相近的插槽（如「占地面积」和「矿区面积」合并为一个属性）\n"
            "5. 严格按 JSON 数组格式输出"
        )

        user_prompt = (
            f"## 行业领域: {domain_name}\n\n"
            f"## 已有实体结构:\n{existing_text}\n\n"
            f"## 未识别插槽列表:\n{slots_text}\n\n"
            "## 输出要求:\n"
            "对每个插槽判断它应该是新实体还是已有实体的属性补充，输出 JSON 数组：\n"
            "```json\n"
            "[\n"
            "  {\n"
            '    "suggestion_type": "new_entity",\n'
            '    "entity_key": "snake_case_key",\n'
            '    "name_cn": "实体中文名",\n'
            '    "category": "所属分类",\n'
            '    "value_type": "String|Numeric|Boolean|Date",\n'
            '    "unit": "单位（如有）",\n'
            '    "description": "实体含义描述",\n'
            '    "synonyms": ["别名1", "别名2"],\n'
            '    "confidence": 0.8,\n'
            '    "is_list_type": false,\n'
            '    "properties": []\n'
            "  },\n"
            "  {\n"
            '    "suggestion_type": "add_property",\n'
            '    "target_entity_key": "已有实体的 entity_key",\n'
            '    "target_entity_name": "已有实体名称",\n'
            '    "proposed_property": {\n'
            '      "key": "prop_key",\n'
            '      "name_cn": "属性中文名",\n'
            '      "value_type": "String|Numeric",\n'
            '      "description": "属性说明"\n'
            "    },\n"
            '    "confidence": 0.8\n'
            "  }\n"
            "]\n"
            "```\n"
            "只返回 JSON 数组，不要有其他内容。"
        )

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    def _parse_entity_proposal_response(self, response_text: str) -> list[dict[str, Any]]:
        """解析 LLM 实体建议响应"""
        import json

        raw = response_text.strip()
        # 处理 markdown 代码块
        if raw.startswith("```"):
            lines = raw.split("\n")
            lines = [line for line in lines[1:] if not line.strip().startswith("```")]
            raw = "\n".join(lines)

        # 提取 JSON 数组
        json_match = re.search(r"\[[\s\S]*\]", raw)
        if not json_match:
            logger.warning(f"无法从实体建议响应中提取 JSON: {response_text[:500]}")
            return []

        try:
            result = json.loads(json_match.group())
            if isinstance(result, list):
                return result
            return []
        except json.JSONDecodeError as e:
            logger.warning(f"实体建议 JSON 解析失败: {e}")
            return []

    async def _get_existing_entity_names(self, domain_code: str) -> list[str]:
        """获取指定领域下现有实体名称列表"""
        try:
            from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository

            repo = DomainEntityRepository()
            entities = await repo.list_all(domain_code=domain_code)
            return [e.get("name_cn", "") for e in entities if e.get("name_cn")]
        except Exception:
            return []

    async def _get_existing_entities_full(self, domain_code: str) -> list[dict]:
        """获取指定领域下所有实体的完整结构（含属性、同义词）"""
        try:
            from pisuan.modules.domain_factory.repositories.domain_entity_repository import DomainEntityRepository

            repo = DomainEntityRepository()
            return await repo.list_all(domain_code=domain_code)
        except Exception:
            return []

    # [pisuan-custom] W4 归属管理读接口三件套（只读，读路径不碰写状态）

    async def list_tasks_with_attribution(
        self,
        scope: str | None = None,
        region_key: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """任务归属列表。scope 合法值 universal/regional/project/unassigned。"""
        if scope is not None and scope not in (*VALID_SCOPES, "unassigned"):
            return {"error": f"scope 非法: {scope}"}
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        items, total = await self.repo.list_tasks_with_attribution(
            scope=scope, region_key=region_key, keyword=keyword, page=page, page_size=page_size
        )
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    async def list_kb_attributions(
        self,
        *,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """知识库绑定诊断列表。status 只接受 bound/shared/mixed/retained/legacy，非法即 400。"""
        valid_statuses = ("bound", "shared", "mixed", "retained", "legacy")
        if status is not None and status not in valid_statuses:
            return {"error": f"status 非法: {status}（允许 {'/'.join(valid_statuses)}）"}
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        items, total = await self.repo.list_kb_attributions(keyword=keyword, status=status, page=page, page_size=page_size)
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    async def set_kb_attribution_mode(self, kb_id: str, mode: str | None) -> dict[str, Any]:
        """设置知识库归属模式：shared=共享模板库（跨矿区收样例），bound=一库一归属。

        从 bound 切到 shared 前要求本库没有非空归属存量，避免存量与新写入分裂；
        切回 bound 时若库里已存在多种归属，直接拒绝——先人工清理再恢复一库一归属。
        """
        mode_value = (mode or "").strip()
        if mode_value not in KB_ATTRIBUTION_MODES:
            raise ValueError(f"mode 非法: {mode or '空'}（允许 {'/'.join(KB_ATTRIBUTION_MODES)}）")
        if not (kb_id or "").strip():
            raise ValueError("kb_id 不能为空")
        return await self.repo.set_kb_attribution_mode(kb_id.strip(), mode_value)

    async def list_regional_facts(
        self,
        region_key: str | None = None,
        fact_type: str | None = None,
        status: str | None = None,
        kb_id: str | None = None,
        attribution: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """区域事实列表。fact_type 四类、status 三态，非法即 400。"""
        valid_types = ("monitoring", "sensitive_target", "measure", "constraint")
        if fact_type is not None and fact_type not in valid_types:
            return {"error": f"fact_type 非法: {fact_type}"}
        if status is not None and status not in ("draft", "confirmed", "retired"):
            return {"error": f"status 非法: {status}"}
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        items, total = await self.repo.list_regional_facts(
            region_key=region_key,
            fact_type=fact_type,
            status=status,
            kb_id=kb_id,
            attribution=attribution,
            page=page,
            page_size=page_size,
        )
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    async def build_region_board(self) -> dict[str, Any]:
        """聚合看板（只读）：统计卡 + 模板明细（region 由归因集派生）+ 区域树。

        「模板 × 层级」按**归属隔离范围**计：归属键为空（共享模板库、存量模板）即跨区域共用，
        计入通用级；有归属键才按 `scope` 列的证据层级计。证据层级另存
        `templates_by_evidence_scope`，用于解释模板为何被判某个层级，不直接参与指标带。

        树节点 template_count 只计派生 region 恰等于该 region 的模板；mixed 模板只进明细；
        派生 None 进未归属伪节点（region_key=None）。region>6 个时前端 T1 布局换 T2 形态，接口不变。
        """
        raw = await self.repo.get_region_board_raw()

        # 证据层级（模板 scope 列）原样保留一份，供排查「为什么这条模板被判区域级」；
        # 指标带用的是下面的隔离口径 templates_by_scope。
        templates_by_evidence_scope = {"universal": 0, "regional": 0, "project": 0, "unassigned": 0}
        for key, cnt in raw["templates_by_scope"].items():
            templates_by_evidence_scope[key if key in templates_by_evidence_scope else "unassigned"] += cnt

        facts_by_status = {"draft": 0, "confirmed": 0, "retired": 0}
        for row in raw["facts_by_region_type_status"]:
            if row["status"] in facts_by_status:
                facts_by_status[row["status"]] += row["count"]

        facts_by_attribution: dict[str, dict[str, int]] = {}
        for row in raw["facts_by_region_type_status"]:
            key = row.get("attribution") or ""
            item = facts_by_attribution.setdefault(key, {"draft": 0, "confirmed": 0, "retired": 0, "total": 0})
            item[row["status"]] = item.get(row["status"], 0) + row["count"]
            item["total"] += row["count"]

        templates_by_attribution: dict[str, int] = {}

        tasks_by_region = [
            {"region_key": r["region_key"], "region_label": r["region_label"], "count": r["count"]} for r in raw["tasks_by_region"]
        ]

        templates = []
        # 指标带口径：按归属隔离键判「模板实际能不能跨区域共用」，不按样例证据层级。
        # 共享模板库与存量空归属模板的归属键为空，检索时不按区域过滤，一律计入通用级。
        templates_by_scope = {"universal": 0, "regional": 0, "project": 0, "unassigned": 0}
        for t in raw["templates"]:
            region = derive_template_region(t["contributing_task_ids"], raw["task_regions"])
            attribution = t.get("attribution") or ""
            scope = template_effective_scope(t["scope"], attribution)
            templates_by_scope[scope or "unassigned"] += 1
            templates.append(
                {
                    "id": t["id"],
                    "chapter": t["chapter"],
                    "scope": t["scope"],
                    "effective_scope": scope,
                    "attribution": attribution,
                    "region": region,
                    "contributing_count": len(t["contributing_task_ids"]),
                    "updated_at": t["updated_at"],
                }
            )
            templates_by_attribution[attribution or "legacy"] = templates_by_attribution.get(attribution or "legacy", 0) + 1
        templates.sort(key=lambda x: x["updated_at"] or "", reverse=True)

        def _node(rk: str | None, rl: str | None = None) -> dict[str, Any]:
            return {
                "region_key": rk,
                "region_label": rl,
                "task_count": 0,
                "fact_count": 0,
                "fact_counts_by_type": {"monitoring": 0, "sensitive_target": 0, "measure": 0, "constraint": 0},
                "template_count": 0,
            }

        tree: dict[str | None, dict[str, Any]] = {}
        for row in tasks_by_region:
            node = tree.setdefault(row["region_key"], _node(row["region_key"], row["region_label"]))
            node["task_count"] += row["count"]
            if row["region_label"] and not node["region_label"]:
                node["region_label"] = row["region_label"]
        for row in raw["facts_by_region_type_status"]:
            node = tree.setdefault(row["region_key"], _node(row["region_key"]))
            node["fact_count"] += row["count"]
            if row["fact_type"] in node["fact_counts_by_type"]:
                node["fact_counts_by_type"][row["fact_type"]] += row["count"]
        for t in templates:
            if t["region"] == "mixed":
                continue
            node = tree.setdefault(t["region"], _node(t["region"], region_label_for_key(t["region"]) or t["region"]))
            node["template_count"] += 1
            node.setdefault("attribution_counts", {})
            node["attribution_counts"][t["attribution"] or "legacy"] = node["attribution_counts"].get(t["attribution"] or "legacy", 0) + 1

        # 未归属伪节点固定殿后，其余按任务数降序
        nodes = sorted(tree.values(), key=lambda n: (n["region_key"] is None, -n["task_count"], -n["fact_count"]))

        return {
            "stats": {
                "templates_by_scope": templates_by_scope,
                "templates_by_evidence_scope": templates_by_evidence_scope,
                "tasks_by_region": tasks_by_region,
                "facts_by_status": facts_by_status,
                "facts_by_attribution": facts_by_attribution,
                "templates_by_attribution": templates_by_attribution,
            },
            "kb_attributions": raw.get("kb_attributions", []),
            "templates": templates,
            "region_tree": nodes,
        }


def get_domain_factory_service() -> DomainFactoryService:
    """获取 DomainFactoryService 单例"""
    return DomainFactoryService()


# [pisuan-custom] 任务中心持久 Handler：worker 进程按 task_type 从注册表导入这些模块级函数，
# 从 BackgroundJobContext.payload 重建参数后委托给服务方法（旧栈 per-call coroutine 传递已废弃）。
async def run_domain_factory_etl(context: BackgroundJobContext) -> dict[str, Any]:
    """任务中心 Handler：知识工厂数据源 ETL（解析/切分/提取/泛化）。"""
    return await get_domain_factory_service()._etl_pipeline_async(context)


async def run_domain_factory_ingest(context: BackgroundJobContext) -> dict[str, Any]:
    """任务中心 Handler：知识工厂审核通过后入库。"""
    return await get_domain_factory_service()._commit_pipeline_async(context)


async def run_domain_factory_reingest(context: BackgroundJobContext) -> dict[str, Any]:
    """任务中心 Handler：知识工厂重新入库。"""
    return await get_domain_factory_service()._reingest_pipeline_async(context)


async def fail_domain_factory_etl(session, task_record, error: str) -> None:
    """任务失败收敛（[pisuan-custom] P0.1 / bug-341）：durable 层失败时把执行态残留的 ETL 任务落为 FAILED。

    未注册 failure handler 时，lease 过期/任务取消只会终结 durable 记录，
    domain 行会永久停留在 GENERALIZING（僵尸态），用户既看不到失败也无法重试。
    """
    from sqlalchemy import select

    from pisuan.modules.domain_factory.models.domain_factory import DomainFactoryTask

    task_id = (task_record.payload or {}).get("task_id")
    if not task_id:
        return
    task = await session.scalar(select(DomainFactoryTask).where(DomainFactoryTask.id == task_id).with_for_update())
    if task is None or task.status not in ("UPLOADED", "PARSING", "GENERALIZING"):
        return  # 已进入 WAITING_REVIEW/提交链等后续状态的，不覆盖既有结果
    task.status = "FAILED"
    task.error_message = f"任务执行中断（durable 收敛）：{error}"
    logger.warning(f"ETL 任务 {task_id} 执行态残留，durable 收敛落为 FAILED: {error}")


async def finish_domain_factory_ingest(session, task_record, result) -> Any:
    """任务成功钩子：入库流水线以 return 值表达业务失败时，把 durable 终态修正为 failed。

    背景：`_commit_pipeline_async` 的失败分支是 `return {"error": ...}` 而非抛异常，
    durable 层只认异常，于是把「知识库入库失败」写成 `success / 任务已完成`。
    用户在任务中心看到「已完成」，文件表里却是红色「重试入库」，两套状态互相矛盾。

    这里在终态提交前读取 handler 返回值：带 error 就是失败，message 直出可读原因，
    让任务中心与领域行（COMMIT_FAILED）说同一句话。
    """
    from pisuan.modules.domain_factory.jobs import TaskHookOutcome

    payload = task_record.payload or {}
    if not isinstance(result, dict):
        return None

    error = result.get("error")
    if error:
        return TaskHookOutcome(status="failed", message=f"入库失败: {error}")

    # 无 error：按 handler 返回的领域状态给出可观察结论（COMMITTED / COMMIT_PARTIAL）
    status = result.get("status")
    if status == "COMMIT_PARTIAL":
        partial = result.get("partial_errors") or []
        detail = f"（{len(partial)} 项告警）" if partial else ""
        return TaskHookOutcome(status="success", message=f"报告已入库，部分阶段有警告{detail}")
    if status == "WAITING_REVIEW":
        return TaskHookOutcome(status="failed", message=result.get("message") or "入库未执行")
    if status == "COMMITTED":
        return TaskHookOutcome(status="success", message="报告已入库完成")
    logger.warning(f"入库任务 {payload.get('task_id')} 返回未知终态: {status}")
    return None


async def fail_domain_factory_ingest(session, task_record, error: str) -> None:
    """任务失败收敛（C-1）：durable 层失败时把 INGESTING 残留的入库/再入库任务落为 COMMIT_FAILED。

    domain_factory_ingest / domain_factory_reingest 此前未注册 failure handler，
    worker lease 过期等异常终止会让任务滞留 INGESTING（或 COMMITTED 假象），用户不可见也无法重试。
    """
    from sqlalchemy import select

    from pisuan.modules.domain_factory.models.domain_factory import DomainFactoryTask

    task_id = (task_record.payload or {}).get("task_id")
    if not task_id:
        return
    task = await session.scalar(select(DomainFactoryTask).where(DomainFactoryTask.id == task_id).with_for_update())
    if task is None or task.status != "INGESTING":
        return
    task.status = "COMMIT_FAILED"
    task.error_message = f"入库执行中断（durable 收敛）：{error}"
    logger.warning(f"入库任务 {task_id} INGESTING 残留，durable 收敛落为 COMMIT_FAILED: {error}")


def _build_form_schema(variables: list[dict[str, Any]], snapshot: dict[str, Any] | None) -> list[dict[str, Any]]:
    """根据实体变量列表构建表单字段列表，带上 AI 建议值和置信度"""
    if not variables:
        return []

    form_schema = []
    for var in variables:
        key = var.get("key", "")
        value = None
        confidence = None
        warning = None

        if snapshot and isinstance(snapshot, dict):
            value = snapshot.get(key)
            confidence = snapshot.get(f"_confidence_{key}")
            warning = snapshot.get(f"_warning_{key}")

        form_schema.append(
            {
                "key": key,
                "label": var.get("label", key),
                "type": var.get("data_type", "string"),
                "widget": var.get("widget", "Input"),
                "unit": var.get("unit", ""),
                "group": var.get("group", ""),
                "required": var.get("required", False),
                "prompt": var.get("prompt", ""),
                "confidence": confidence,
                "warning": warning,
                "suggestion": value,
                "anchor_id": snapshot.get(f"_anchor_{key}") if snapshot else None,
            }
        )
    return form_schema
