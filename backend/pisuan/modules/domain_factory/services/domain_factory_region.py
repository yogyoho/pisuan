"""[pisuan-custom] W3 scope×region 归属判定纯函数模块

词表 + L1 规则 + min-permissive 聚合。零 I/O、零外部依赖，供四处复用：
- classify_paragraphs               → extract_region_signal / extract_fact_signal（段落并列键）
- _etl_pipeline_async（service）    → l1_task_attribution（任务级归属，L1 优先）
- _save_learned_templates_from_task → apply_min_permissive（模板 scope 聚合）
- backfill_task_scope.py            → l1_task_attribution（存量回填）

词表为人工维护常量：新矿区随 L3 confirm-region 落定后回填此处。
键只收矿区/规划区/煤田等「区域身份」名——项目名（如「伊泰煤矿」）不入表，
否则正文引用矿区名的项目报告会被误判 regional（Q2 语义）。
"""

import re

from pisuan.shared.hashing import hashstr

# 矿区/规划区名（取自 35 份语料文件名，2026-10-06 普查）→ slug 键（一地区一KB 分库键）
REGION_VOCAB: dict[str, str] = {
    "横城矿区": "hengcheng",
    "伊宁矿区北区": "yining-beiqu",
    "五间房矿区": "wujianfang",
    "淖毛湖矿区": "naomaohu",
    "沙井子矿区": "shajingzi",
    "三塘湖矿区": "santanghu",
    "灵台矿区": "lingtai",
    "伊敏矿区": "yimin",
    "胜利矿区": "shengli",
    "韦州矿区": "weizhou",
    "华亭矿区": "huating",
    "高头窑矿区": "gaotouyao",
    "鹤岗煤炭矿区": "hegang",
    "纳林希里矿区": "nalinxili",
    "七台河矿区": "qitaihe",
    "牙克石-五九煤田矿区": "yakeshi-wujiu",
    "东胜煤田": "dongsheng",
}

# [pisuan-custom] W4：行政区辅助词表（县/乡镇级，3+6 条，仅任务级 L1 二级查找用）
# 来源：4 份矿区总规环评全文提取（2026-10-07），证据与排除清单见 W4 spec §3/§8-6。
# 与 REGION_VOCAB 的关系：矿区名主命中优先；无主命中才查本表，命中同通道判 regional。
# 陷阱备忘：「横城村」属银川市兴庆区不收；「灵武市」与灵武矿区同域（歧义交 L3 改判纠正）。
ADMIN_REGION_VOCAB: dict[str, str] = {
    "灵武市": "hengcheng",  # 强：归属链核心县级市（歧义：灵武矿区同域，L3 纠）
    "临河镇": "hengcheng",  # 强：「属灵武市临河镇管辖」
    "宁东镇": "hengcheng",  # 强：「矿区位于灵武市宁东镇」多语境
    "伊宁县": "yining-beiqu",  # 强：矿区主体所在县
    "伊宁市": "yining-beiqu",  # 中：紧邻北郊，部分设施在伊宁市界内
    "霍城县": "yining-beiqu",  # 中：保护区/水源地紧邻
    "喀拉亚尕奇乡": "yining-beiqu",  # 强：伊宁县辖
    "英也尔乡": "yining-beiqu",  # 中：伊宁市辖，井田相关
    "曲鲁海乡": "yining-beiqu",  # 中：伊宁县辖，水源地
}

VALID_SCOPES: tuple[str, ...] = ("universal", "regional", "project")
_SCOPE_ORDER: dict[str, int] = {"project": 0, "regional": 1, "universal": 2}

# measures_regulation 拆分词表：命中 → constraint（标准限值/法规禁止），否则 measure
_CONSTRAINT_KEYWORDS: tuple[str, ...] = (
    "标准",
    "限值",
    "法规",
    "条例",
    "规定",
    "禁止",
    "不得",
    "严禁",
    "应符合",
    "执行标准",
)
_MEASURE_KEYWORDS: tuple[str, ...] = ("治理", "措施", "监测计划", "方案", "修复", "保护")

# B 类 category → 事实类型直映；measures_regulation 关键词拆分；C 类（project_basic 等）不落事实
_B_CATEGORY_DIRECT: dict[str, str] = {
    "natural_env": "monitoring",
    "env_quality": "monitoring",
    "sensitive_target": "sensitive_target",
    "impact_assessment": "constraint",
}

_YEAR_RE = re.compile(r"(?:19|20)\d{2}")


def region_key_for_label(label: str) -> str | None:
    """展示名 → slug；未登记返回 None（L3 需显式传入新 slug，不静默造键）。"""
    return REGION_VOCAB.get(label.strip())


def region_label_for_key(key: str) -> str | None:
    """slug → 展示名（主词表反查优先，再查行政区辅助词表；查不到返回 None）。"""
    for name, k in REGION_VOCAB.items():
        if k == key:
            return name
    for name, k in ADMIN_REGION_VOCAB.items():
        if k == key:
            return name
    return None


def _longest_vocab_hit(text: str, vocab: dict[str, str]) -> dict[str, str] | None:
    """词表扫描：多命中取最长名（防前缀遮蔽，如伊宁矿区北区）。"""
    hit: tuple[str, str] | None = None
    for name, key in vocab.items():
        if name in text and (hit is None or len(name) > len(hit[0])):
            hit = (name, key)
    return {"region_label": hit[0], "region_key": hit[1]} if hit else None


def extract_region_signal(text: str) -> dict[str, str] | None:
    """文本 → region 信号；词表多命中取最长名（防前缀遮蔽，如伊宁矿区北区）。"""
    return _longest_vocab_hit(text, REGION_VOCAB)


def extract_admin_region_signal(text: str) -> dict[str, str] | None:
    """[pisuan-custom] W4：行政区辅助信号（县/乡镇级）。只在任务级 L1 主命中缺席时使用，
    不进段落级 classify（region_signals 行为零变动）。"""
    return _longest_vocab_hit(text, ADMIN_REGION_VOCAB)


def extract_fact_signal(text: str) -> str | None:
    """文本 → fact 倾向信号（constraint/measure 词表拆分的段落级证据）。"""
    if any(k in text for k in _CONSTRAINT_KEYWORDS):
        return "constraint"
    if any(k in text for k in _MEASURE_KEYWORDS):
        return "measure"
    return None


def extract_year(text: str) -> int | None:
    """文本 → 合理年份（1900-2100，取首个命中）。"""
    m = _YEAR_RE.search(text)
    if not m:
        return None
    year = int(m.group())
    return year if 1900 <= year <= 2100 else None


def fact_type_for_category(category: str, content: str) -> str | None:
    """实体 category + 内容 → fact_type；非 B 类返回 None（C 类禁令）。"""
    if category == "measures_regulation":
        return "constraint" if any(k in content for k in _CONSTRAINT_KEYWORDS) else "measure"
    return _B_CATEGORY_DIRECT.get(category)


def l1_task_attribution(doc: dict) -> dict | None:
    """任务级 L1 归属：文档身份（文件名/文档类型/报告类型）词表命中 → regional。

    只认文档身份、不扫正文——正文引用矿区名的项目报告（如伊敏项目提「伊敏矿区」）
    不得误判。主词表（REGION_VOCAB 矿区名）优先；无主命中时查行政区辅助词表
    （ADMIN_REGION_VOCAB，W4），命中同通道判 regional，region_label 取 slug 反查的
    主词表展示名（保持同 region 展示一致）。未命中返回 None（scope 留 NULL 交 L2/兜底）。
    """
    identity = " ".join(str(doc.get(k) or "") for k in ("file_name", "document_type", "report_type_code"))
    signal = extract_region_signal(identity)
    if signal is None:
        signal = extract_admin_region_signal(identity)
        if signal is not None:
            canonical = region_label_for_key(signal["region_key"])
            if canonical:
                signal["region_label"] = canonical
    if signal is None:
        return None
    return {**signal, "scope": "regional"}


def min_permissive_scope(evidences: list[str | None]) -> str | None:
    """证据集 → 目标 scope；窄序 project < regional < universal；空证据 None。"""
    vals = [v for v in evidences if v in _SCOPE_ORDER]
    if not vals:
        return None
    if "project" in vals:
        return "project"
    if "regional" in vals:
        return "regional"
    return "universal"


def apply_min_permissive(current: str | None, evidences: list[str | None]) -> str | None:
    """模板现值 + 证据 → 落定 scope：永不升级，空证据不动，现值 NULL 直接取目标。"""
    target = min_permissive_scope(evidences)
    if target is None:
        return current
    if current not in _SCOPE_ORDER:
        return target
    return target if _SCOPE_ORDER[target] < _SCOPE_ORDER[current] else current


def template_effective_scope(scope: str | None, attribution: str | None) -> str | None:
    """模板在「归属层级」统计里的实际口径（与 `scope` 列的证据层级分离）。

    `scope` 列是 min-permissive 聚合出的**样例证据层级**：归因集里只要有一条区域级任务，
    模板就会被判 regional。但共享模板库（`shared`）与存量模板的归属键为空，检索时不按区域
    过滤，实际是跨区域共用——按 regional 计数会虚增「区域级」并暗示模板被区域隔离。

    因此统计口径以归属隔离键为准：归属键为空 → 通用级（跨区域共用）；有归属键才按证据层级
    计；有归属键却无层级证据 → None（未判定）。
    """
    if not (attribution or "").strip():
        return "universal"
    return scope if scope in VALID_SCOPES else None


def derive_template_region(contributing_task_ids: list[str] | None, task_regions: dict[str, str | None]) -> str | None:
    """[pisuan-custom] W4：模板 region 派生（LearnedTemplate 无 region 列，由归因集推出）。

    归因集任务的 region_key 去重非空——恰一个 → 该值；多个 → "mixed"；空集/全 NULL → None
    （显示「未归属」）。NULL 证据不参与，与 min-permissive 同语义。
    """
    keys = {task_regions.get(str(tid)) for tid in (contributing_task_ids or [])}
    keys.discard(None)
    if not keys:
        return None
    if len(keys) == 1:
        return next(iter(keys))
    return "mixed"


def normalize_attribution(
    region_key: str | None,
    scope: str | None,
    project_name: str | None,
) -> tuple[str | None, str | None, str | None]:
    """归一化归属三元组；空串按未归属处理，供知识库绑定与图谱身份共用。"""
    return (
        (region_key or "").strip() or None,
        (scope or "").strip() or None,
        (project_name or "").strip() or None,
    )


def attribution_scope_key(
    kb_id: str | None,
    region_key: str | None,
    scope: str | None,
    project_name: str | None,
) -> str:
    """返回需要写入图谱身份的隔离键；无任何归属时返回空串以兼容存量节点。

    归属存在时把知识库也纳入身份：同一地区若被误写进两个库，也不共享模板节点。
    """
    region, scope_value, project = normalize_attribution(region_key, scope, project_name)
    if not (region or scope_value or project):
        return ""
    payload = "|".join((str(kb_id or "").strip(), region or "", scope_value or "", project or ""))
    return hashstr(payload, 12)


# 知识库归属模式：bound=一库一归属（默认）；shared=共享模板库，跨矿区收样例并共用一套模板
KB_ATTRIBUTION_MODE_BOUND = "bound"
KB_ATTRIBUTION_MODE_SHARED = "shared"
KB_ATTRIBUTION_MODES: tuple[str, ...] = (KB_ATTRIBUTION_MODE_BOUND, KB_ATTRIBUTION_MODE_SHARED)


def effective_attribution(
    region_key: str | None,
    scope: str | None,
    project_name: str | None,
    *,
    kb_attribution_mode: str | None = None,
) -> tuple[str | None, str | None, str | None]:
    """按知识库归属模式收敛任务归属三元组。

    共享模板库（`shared`）的语义是「跨矿区共用一套章节/段落模板」，因此入库时归属必须
    固定为空——否则不同矿区的样例各自成键，既查不到存量模板，也会让同一套模板分裂成
    多份。这里在归属源头收敛，下游 `attribution_scope_key` 自然得到空串，与存量
    211 条模板 / 632 条大纲的空归属一致。
    """
    if (kb_attribution_mode or "").strip() == KB_ATTRIBUTION_MODE_SHARED:
        return (None, None, None)
    return normalize_attribution(region_key, scope, project_name)


def domain_factory_file_ids(task_id: str, kb_id: str) -> list[str]:
    """知识工厂入库文件的确定性 ID；与 commit/reingest 写入口径保持一致。"""
    if not task_id or not kb_id:
        return []
    return [
        f"df_{hashstr(task_id + '|' + kb_id, 12)}",
        f"df_ri_{hashstr(task_id + '|' + kb_id, 12)}",
    ]
