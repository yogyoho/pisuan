"""拥有提问参数契约并保存标准等待点。

[pisuan-custom] 在上游版本上合并了领域写作的两项扩展（来自 localized 开发线）：
1. 插槽表单：``kind="slot"`` 的问题项描述一个待填/已预填插槽，``form`` 给出表单上下文，
   供插槽填写对话框（SlotFormDialog.vue）渲染。
2. 卡片校验：拒绝「填写项做成选择题」「模板选项不给原文」等反模式（bug-4011 页面实测）。
合并方式是保留上游的 Pydantic 严格契约（``extra="forbid"``），把扩展表达为模型字段与校验器，
而不是回到 0.7 线「裸 dict + 宽松清洗」的入口。
"""

import re
import unicodedata
from typing import Literal, Self

from langgraph.types import interrupt
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from pisuan.modules.extensions.tools.registry import tool

# ── 卡片校验用 ───────────────────────────────────────────────────────────────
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

# ── 插槽表单的长度上限（与 0.7 线一致）。这些是展示层的防御性限制，不是数据完整性约束：
#    超长一律截断而非报错——为一句 help 多了几十个字就拒绝整次提问、让模型重试，代价大于收益。
_SLOT_TEXT_LIMIT = 500
_SLOT_LABEL_LIMIT = 40
_SLOT_LIST_LIMIT = 12
_SLOT_ITEM_LIMIT = 120
_SLOT_FIELD_LIMITS = {
    "unit": _SLOT_ITEM_LIMIT,
    "example": _SLOT_ITEM_LIMIT,
    "help": _SLOT_TEXT_LIMIT,
    "origin": _SLOT_ITEM_LIMIT,
    "confidence": _SLOT_ITEM_LIMIT,
    "value": _SLOT_TEXT_LIMIT,
}
_SLOT_FORM_LIMITS = {
    "title": _SLOT_TEXT_LIMIT,
    "kicker": _SLOT_TEXT_LIMIT,
    "section": _SLOT_TEXT_LIMIT,
    "note": _SLOT_TEXT_LIMIT,
    "submit_label": _SLOT_LABEL_LIMIT,
    "cancel_label": _SLOT_LABEL_LIMIT,
}


def _clip(text: str | None, limit: int) -> str | None:
    return text[:limit] if text else text


def _clip_list(items: list[str] | None) -> list[str] | None:
    """列表保留前 12 项，每项截到 120 字；空列表归一为 None（不输出键）。"""
    if not items:
        return None
    return [item[:_SLOT_ITEM_LIMIT] for item in items[:_SLOT_LIST_LIMIT]]


class QuestionOption(BaseModel):
    """选择题的标准选项。"""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    label: str = Field(min_length=1, description="向用户展示的选项名称")
    value: str = Field(min_length=1, description="提交答案时使用的选项值")
    description: str | None = Field(
        default=None,
        description="可选的简短说明；必要时解释选项含义、适用场景或关键取舍，含义明确时省略，避免重复 label",
    )


class SlotFormTemplate(BaseModel):
    """插槽表单所指的写作模板。三个字段各自独立可选，与前端 normalizeSlotForm 一致。"""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, description="模板名称")
    stages: list[str] | None = Field(default=None, description="模板所属的写作阶段")
    slot_count: int | None = Field(default=None, ge=0, description="模板的插槽总数")

    @field_validator("name")
    @classmethod
    def _clip_name(cls, value: str | None) -> str | None:
        return _clip(value, _SLOT_TEXT_LIMIT)

    @field_validator("stages")
    @classmethod
    def _clip_stages(cls, value: list[str] | None) -> list[str] | None:
        return _clip_list(value)


class SlotForm(BaseModel):
    """插槽表单的上下文：标题、章节位置与提交文案。"""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, description="表单标题")
    kicker: str | None = Field(default=None, min_length=1, description="标题上方的小标签")
    section: str | None = Field(default=None, min_length=1, description="所属章节")
    breadcrumb: list[str] | None = Field(default=None, description="章节面包屑")
    template: SlotFormTemplate | None = Field(default=None, description="所指的写作模板")
    note: str | None = Field(default=None, min_length=1, description="填写说明")
    submit_label: str | None = Field(default=None, min_length=1, description="提交按钮文案")
    cancel_label: str | None = Field(default=None, min_length=1, description="取消按钮文案")

    @field_validator("title", "kicker", "section", "note", "submit_label", "cancel_label")
    @classmethod
    def _clip_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        return _clip(value, _SLOT_FORM_LIMITS[info.field_name])

    @field_validator("breadcrumb")
    @classmethod
    def _clip_breadcrumb(cls, value: list[str] | None) -> list[str] | None:
        return _clip_list(value)

    @model_validator(mode="after")
    def form_has_recognizable_content(self) -> Self:
        """form 至少要有一个可识别字段；空的 template / breadcrumb 不算内容（与 0.7 线行为一致）。"""
        if self.template is not None and not self.template.model_dump(exclude_none=True):
            self.template = None
        if not self.model_dump(exclude_none=True):
            raise ValueError("form 未包含可识别字段；请按 title/section/template 等格式重新传入")
        return self


class UserQuestion(BaseModel):
    """标准问题及显示策略。"""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    question: str = Field(min_length=1, description="需要用户回答的问题；slot 项只写字段中文名")
    question_id: str | None = Field(default=None, min_length=1, description="可选的唯一问题 ID；省略时生成")
    options: list[QuestionOption] = Field(default_factory=list, max_length=5, description="纯问答留空，选择题提供选项")
    multi_select: bool = Field(default=False, description="是否允许多选")
    allow_other: bool = Field(default=True, description="选择题是否允许自行填写")
    operation: str | None = Field(default=None, min_length=1, description="可选的操作说明")

    # ── 插槽表单扩展（kind="slot" 时有意义）──
    kind: Literal["question", "slot"] = Field(default="question", description="问题类型；插槽表单用 slot")
    unit: str | None = Field(default=None, min_length=1, description="slot 项的单位")
    example: str | None = Field(default=None, min_length=1, description="slot 项的填写示例")
    help: str | None = Field(default=None, min_length=1, description="slot 项的填写说明")
    required: bool = Field(default=True, description="slot 项是否必填")
    wide: bool = Field(default=False, description="slot 项是否占整行")
    value: str | None = Field(default=None, min_length=1, description="slot 项已预填的值")
    origin: str | None = Field(default=None, min_length=1, description="预填值的来源（template/kb/conversation）")
    confidence: str | None = Field(default=None, min_length=1, description="预填值的可信度（高/中/低）")

    @field_validator("unit", "example", "help", "value", "origin", "confidence")
    @classmethod
    def _clip_slot_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        return _clip(value, _SLOT_FIELD_LIMITS[info.field_name])

    @model_validator(mode="after")
    def slot_has_no_options(self) -> Self:
        """插槽是填写项，不能提供选项。"""
        if self.kind == "slot" and self.options:
            raise ValueError(f"插槽「{self.question}」带有 options；插槽是填写项，不能提供选项。请删除 options 后重新调用。")
        return self


class AskUserQuestionInput(BaseModel):
    """在工具入口校验问题并确定回答键。"""

    model_config = ConfigDict(extra="forbid", strict=True)

    questions: list[UserQuestion] = Field(min_length=1, max_length=5, description="需要用户回答的 1-5 个问题")
    form: SlotForm | None = Field(
        default=None,
        description=(
            "slot 表单上下文：{title, kicker, section, breadcrumb, template, note, submit_label, cancel_label}；仅与全 slot 问题一起使用"
        ),
    )

    @model_validator(mode="after")
    def assign_question_ids(self) -> Self:
        """补齐确定性 ID，拒绝回答键冲突。"""
        ids: set[str] = set()
        for index, question in enumerate(self.questions, start=1):
            question.question_id = question.question_id or f"q-{index}"
            if question.question_id in ids:
                raise ValueError(f"重复的 question_id: {question.question_id}")
            ids.add(question.question_id)
        return self

    @model_validator(mode="after")
    def slot_form_is_consistent(self) -> Self:
        """slot 项不能与普通问题混用；form 只能与全 slot 问题一起使用。"""
        slot_count = sum(1 for question in self.questions if question.kind == "slot")
        if slot_count and slot_count != len(self.questions):
            raise ValueError('slot 项不能与普通问题混用；请把整张卡都改为 kind="slot" 后重新调用')
        if self.form is not None and not slot_count:
            raise ValueError("form 只能与全 slot 问题一起使用；普通问答请不要传 form")
        return self

    @model_validator(mode="after")
    def question_cards_are_well_formed(self) -> Self:
        """拒绝填写项做成选择题、模板选项不给原文等反模式卡片（bug-4011 页面实测）。"""
        for question in self.questions:
            if not question.options:
                continue
            _validate_question_card(question)
        return self


def _template_text_ok(description: str | None) -> bool:
    """模板选项的说明：首个非空行是模板原文；无文本占位时第二行须给插槽数。"""
    non_empty_lines = [line.strip() for line in (description or "").splitlines() if line.strip()]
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
    if not any(not char.isspace() and unicodedata.category(char)[0] not in {"P", "S", "Z", "C", "M"} for char in visible_text):
        return False
    if placeholders:
        return True
    slot_line = non_empty_lines[1] if len(non_empty_lines) > 1 else ""
    return bool(_TEMPLATE_SLOT_COUNT_RE.match(slot_line))


def _validate_question_card(question: UserQuestion) -> None:
    """校验一张带选项的问题卡。填写类数据项必须逐项自由文本提问；选择题的 options 只允许真实枚举值。"""
    slot_lines = [line for line in question.question.splitlines() if _FILLIN_SLOT_RE.match(line) and line.rstrip().endswith(("：", ":"))]
    if len(slot_lines) >= 2:
        raise ValueError(
            f"问题「{question.question[:30]}」是逐项填写说明，却附带 options 选择项；"
            "填写类数据项禁做成选择题（用户只能选不能填）。"
            "请改写：每个数据项单独一条自由文本问题（不提供 options）后重新调用。"
        )
    for option in question.options:
        label, value, description = option.label, option.value, option.description or ""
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
   "(Recommended)"；前端识别这些标记对推荐项高亮渲染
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
跳过的问题不会出现在 answer 中。answer 的值可能是 string（纯问答或单选）、
list（多选）或 object（选择题的自行填写文本）。
"""


_SLOT_ONLY_FIELDS = ("kind", "required", "wide")


def _dump_question(question: UserQuestion) -> dict:
    """输出等待点里的一条问题。

    普通问题不携带任何 slot 专属键（与上游 payload 逐键一致）：kind/required/wide 在模型上有默认值，
    仅靠 exclude_none 排不掉，会作为噪声进入等待点、checkpoint 与工具返回值。
    """
    data = question.model_dump(exclude_none=True)
    if question.kind != "slot":
        for key in _SLOT_ONLY_FIELDS:
            data.pop(key, None)
    return data


@tool(
    category="builtin",
    tags=["交互"],
    display_name="向用户提问",
    description=ASK_USER_QUESTION_DESCRIPTION,
    args_schema=AskUserQuestionInput,
)
def ask_user_question(questions: list[UserQuestion], form: SlotForm | None = None) -> dict:
    """保存入口校验后的问题并等待用户回答。"""
    normalized_questions = [_dump_question(question) for question in questions]
    interrupt_payload: dict = {
        "questions": normalized_questions,
        "source": "ask_user_question",
    }
    normalized_form = form.model_dump(exclude_none=True) if form is not None else {}
    if normalized_form:
        interrupt_payload["form"] = normalized_form
    answer = interrupt(interrupt_payload)

    return {
        "questions": normalized_questions,
        "answer": answer,
    }
