"""提问工具的领域写作扩展：模板选项卡片校验与插槽表单。

[pisuan-custom] 这些用例对应上游版本之外的定制能力，与同目录上游的
test_ask_user_question.py（严格参数契约）分开存放，避免同步上游时冲突。

来源分两部分：
- 卡片校验用例迁自 localized 开发线的 test_ask_user_question.py。其中「接受 JSON 字符串 /
  裸字符串选项 / 别名字段」的旧用例未迁入：那是上游 0.7 的宽松入口，0.8 改为 Pydantic 严格
  契约并明确断言这些输入必须拒绝（见上游用例 test_invalid_question_parameters_fail_before_interrupt）。
- 插槽表单用例为新增：localized 有此功能但没有测试覆盖。
"""

import importlib

import pytest
from pydantic import ValidationError

tools = importlib.import_module("pisuan.modules.extensions.tools.builtin.ask_user_question")


def _capture(monkeypatch, answer=None):
    """替换等待点，返回 (捕获到的 payload 列表, 给定的回答)。"""
    captured: list[dict] = []
    monkeypatch.setattr(tools, "interrupt", lambda payload: captured.append(payload) or (answer or {}))
    return captured


def _template_option(description: str) -> dict:
    """一个带模板原文说明的模板选项。"""
    return {"label": "单一目标年控制指标段", "value": "TPL_PARA_3708e05dd483", "description": description}


def _ask(questions: list[dict], form: dict | None = None) -> dict:
    args: dict = {"questions": questions}
    if form is not None:
        args["form"] = form
    return tools.ask_user_question.invoke(args)


# ── 基本行为 ─────────────────────────────────────────────────────────────────


def test_free_text_question_carries_default_fields_in_payload(monkeypatch):
    """纯问答不带 options；payload 里仍带默认的 options/multi_select/allow_other（前端契约）。"""
    assert "一张单页表单同时展示并一次提交" in tools.ASK_USER_QUESTION_DESCRIPTION
    assert "默认折叠为 3 行并可展开" in tools.ASK_USER_QUESTION_DESCRIPTION

    captured = _capture(monkeypatch, {"destination": "杭州"})
    result = _ask([{"question_id": "destination", "question": "你想去哪个城市？"}])

    assert captured == [
        {
            "questions": [
                {
                    "question_id": "destination",
                    "question": "你想去哪个城市？",
                    "options": [],
                    "multi_select": False,
                    "allow_other": True,
                }
            ],
            "source": "ask_user_question",
        }
    ]
    assert result["answer"] == {"destination": "杭州"}


def test_empty_questions_are_rejected_before_interrupt(monkeypatch):
    """空问题列表在入口拒绝，不产生等待点。"""
    monkeypatch.setattr(tools, "interrupt", lambda _payload: pytest.fail("空问题不应产生等待点"))
    with pytest.raises(ValidationError):
        _ask([])


# ── 卡片校验：模板选项必须给出可比较的原文 ─────────────────────────────────


@pytest.mark.parametrize(
    "description",
    [
        "原 7 插槽。结构：发文日期 → 文件名称 → 控制指标。",
        ("原 7 插槽。结构：发文日期 → 文件名称 → 控制指标。\n\n详情：\n完整模板：{{发文日期}}，{{发文机关}}下发了《{{政策文件名称}}》。"),
        "原文：{{插槽}}",
        "原文：{{ 插槽 }} {{发文日期}}",
        "原文：{{字段}} {{发文日期}}",
        "原文：{{占位}} {{发文日期}}",
        "原文：{{插槽名}}，{{待填内容}}。",
        "原文：本项目{{填写内容}}。",
        "原文：本项目{{待补充}}。",
        "原文：本项目{{填入}}。",
        "原文：{{发文日期}}，{{发文机关}}。",
        "原文：——\n插槽：0 项",
        "原文：​́\n插槽：0 项",
        "原文：表头含序号、指标名称、数值、单位，行项为总用水量。插槽 7 项。",
        "原文：",
        "",
        "原文：结构：发文日期 → 文件名称。\n插槽：0 项",
        "原文：本模板无插槽，结构：A → B → C。",
        "原文：表头含序号、指标名称、数值、单位，共 20 个插槽。",
        ("原文：表 6.1-3，单位：万m³/a。\n插槽：\n来源：模板库｜插槽：0 项"),
        ("原文：表 6.1-2，单位：万m³/a。\n\n详情：\n结构：...\n适用：...\n插槽：0 项"),
    ],
)
def test_template_option_requires_actual_template_text(monkeypatch, description):
    """模板选项只写结构摘要、详情或元占位时拒绝发卡，逼出可比较的模板原文。"""
    monkeypatch.setattr(tools, "interrupt", lambda _payload: pytest.fail("不合规的模板选项不应产生等待点"))
    with pytest.raises(ValidationError, match="模板原文"):
        _ask([{"question": "6.1.3 用哪份模板？", "options": [_template_option(description)], "allow_other": False}])


def test_template_option_accepts_text_pattern_and_slot_counts(monkeypatch):
    """长首行、无插槽、无文本占位但有槽、详情元占位均可放行。"""
    captured = _capture(monkeypatch, {"q-1": "TPL_PARA_3708e05dd483"})
    result = _ask(
        [
            {
                "question": "选一份模板",
                "options": [
                    {
                        "label": "模板库｜XX矿区叙述段",
                        "value": "TPL_PARA_3708e05dd483",
                        "description": "模板原文："
                        + "项目概况与主要环境问题" * 12
                        + "{{发文日期}}，{{发文机关}}下发了《{{政策文件名称}}》。",
                    },
                    {"label": "题注行", "value": "TPL_PARA_5dd5748a3d36", "description": "原文：表 6.1-2，单位：万m³/a。\n插槽：0 项"},
                    {
                        "label": "原文带详情",
                        "value": "TPL_PARA_5dd5748a3d38",
                        "description": "原文：{{发文日期}}，{{发文机关}}下发了《{{政策文件名称}}》。\n\n详情：\n结构：... {{插槽}}",
                    },
                    {
                        "label": "无文本占位有槽",
                        "value": "TPL_PARA_5dd5748a3d39",
                        "description": (
                            "原文：[叙述标记: 该段落主要为表格结构定义，包含章节索引、表格编号、计量单位及表格主体数据区]\n插槽：2 项"
                        ),
                    },
                ],
                "allow_other": False,
            }
        ]
    )
    assert result["answer"] == {"q-1": "TPL_PARA_3708e05dd483"}
    assert len(captured[0]["questions"][0]["options"]) == 4


def test_template_option_accepts_summary_words_inside_real_text(monkeypatch):
    """真实正文中的「工程结构：」和箭头不按摘要前缀误拒。"""
    _capture(monkeypatch, {"q-1": "TPL_PARA_5dd5748a3d40"})
    result = _ask(
        [
            {
                "question": "选一份模板",
                "options": [
                    {
                        "label": "真实工程段",
                        "value": "TPL_PARA_5dd5748a3d40",
                        "description": (
                            "原文：项目工程结构：主要包括主体工程、辅助工程和公用工程；工艺流程为原煤→筛分→洗选→产品。\n插槽：2 项"
                        ),
                    }
                ],
                "allow_other": False,
            }
        ]
    )
    assert result["answer"] == {"q-1": "TPL_PARA_5dd5748a3d40"}


def test_template_option_accepts_real_supplementary_field(monkeypatch):
    """以「补充」开头的真实字段不能被当成元占位拒绝。"""
    _capture(monkeypatch, {"q-1": "TPL_PARA_816b9758da27"})
    result = _ask(
        [
            {
                "question": "选一份模板",
                "options": [
                    {
                        "label": "生产用水段",
                        "value": "TPL_PARA_816b9758da27",
                        "description": "原文：（1）生产用水 生产用水优先取用{{优先水源来源}}，不足部分取用{{补充水源来源}}。\n插槽：2 项",
                    }
                ],
                "allow_other": False,
            }
        ]
    )
    assert result["answer"] == {"q-1": "TPL_PARA_816b9758da27"}


def test_template_option_rejects_example_label(monkeypatch):
    """模板选项 label 仍不能写「示例：」这类格式说明。"""
    monkeypatch.setattr(tools, "interrupt", lambda _payload: pytest.fail("示例占位不应产生等待点"))
    with pytest.raises(ValidationError, match="示例占位"):
        _ask(
            [
                {
                    "question": "选一份模板",
                    "options": [
                        {
                            "label": "模板库｜示例：叙述段",
                            "value": "TPL_PARA_3708e05dd483",
                            "description": "原文：表 6.1-2，单位：万m³/a。\n插槽：0 项",
                        }
                    ],
                    "allow_other": False,
                }
            ]
        )


def test_non_template_option_rejects_xx_label(monkeypatch):
    """普通选项的 XX 示例占位仍拒绝。"""
    monkeypatch.setattr(tools, "interrupt", lambda _payload: pytest.fail("示例占位不应产生等待点"))
    with pytest.raises(ValidationError, match="示例占位"):
        _ask([{"question": "选一份参照", "options": [{"label": "XX矿区参照", "value": "SAMPLE_REF_1"}], "allow_other": False}])


def test_non_paragraph_template_value_is_not_guarded(monkeypatch):
    """非 TPL_PARA_ 值不进入段落模板原文 guard；当前范围限制固定。"""
    _capture(monkeypatch, {"q-1": "SAMPLE_REF_123"})
    result = _ask([{"question": "选一份参照", "options": [{"label": "参照", "value": "SAMPLE_REF_123"}], "allow_other": False}])
    assert result["answer"] == {"q-1": "SAMPLE_REF_123"}


def test_fill_in_items_must_not_be_turned_into_choices(monkeypatch):
    """逐项填写说明配选项：用户只能选不能填，拒绝。"""
    monkeypatch.setattr(tools, "interrupt", lambda _payload: pytest.fail("填写项做成选择题不应产生等待点"))
    with pytest.raises(ValidationError, match="填写类数据项禁做成选择题"):
        _ask(
            [
                {
                    "question": "1、单位名称：\n2、文号：",
                    "options": [{"label": "A", "value": "a"}, {"label": "B", "value": "b"}],
                }
            ]
        )


# ── 插槽表单 ─────────────────────────────────────────────────────────────────

_SLOT_FORM = {
    "title": "填写章节插槽",
    "kicker": "插槽补全",
    "section": "1.1 项目概况",
    "breadcrumb": ["第一章", "1.1 项目概况"],
    "template": {"name": "项目概况段", "stages": ["总则"], "slot_count": 2},
    "note": "带 * 的为必填",
    "submit_label": "提交",
    "cancel_label": "取消",
}


def test_slot_form_is_passed_through_to_the_interrupt_payload(monkeypatch):
    """全 slot 问题 + form：payload 带 questions（含 slot 字段）与 form。"""
    captured = _capture(monkeypatch, {"q-1": "XX矿", "q-2": "2026年"})
    result = _ask(
        [
            {"question": "矿井名称", "kind": "slot", "required": True, "wide": True},
            {
                "question": "发文日期",
                "kind": "slot",
                "unit": "年",
                "example": "2026年",
                "help": "取文件落款日期",
                "required": False,
                "value": "2026年",
                "origin": "template",
                "confidence": "高",
            },
        ],
        form=_SLOT_FORM,
    )

    assert captured[0]["source"] == "ask_user_question"
    assert captured[0]["questions"] == [
        {
            "question_id": "q-1",
            "question": "矿井名称",
            "options": [],
            "multi_select": False,
            "allow_other": True,
            "kind": "slot",
            "required": True,
            "wide": True,
        },
        {
            "question_id": "q-2",
            "question": "发文日期",
            "options": [],
            "multi_select": False,
            "allow_other": True,
            "kind": "slot",
            "unit": "年",
            "example": "2026年",
            "help": "取文件落款日期",
            "required": False,
            "wide": False,
            "value": "2026年",
            "origin": "template",
            "confidence": "高",
        },
    ]
    assert captured[0]["form"] == _SLOT_FORM
    assert result["answer"] == {"q-1": "XX矿", "q-2": "2026年"}


def test_slot_form_without_context_has_no_form_key(monkeypatch):
    """slot 问题不带 form 时，payload 里不出现 form 键。"""
    captured = _capture(monkeypatch, {"q-1": "XX矿"})
    _ask([{"question": "矿井名称", "kind": "slot"}])
    assert "form" not in captured[0]
    assert captured[0]["questions"][0]["kind"] == "slot"


def test_slot_question_cannot_carry_options(monkeypatch):
    """插槽是填写项，不能提供选项。"""
    monkeypatch.setattr(tools, "interrupt", lambda _payload: pytest.fail("带选项的插槽不应产生等待点"))
    with pytest.raises(ValidationError, match="插槽是填写项"):
        _ask([{"question": "矿井名称", "kind": "slot", "options": [{"label": "A", "value": "a"}]}])


def test_slot_questions_cannot_mix_with_plain_questions(monkeypatch):
    """slot 项不能与普通问题混用。"""
    monkeypatch.setattr(tools, "interrupt", lambda _payload: pytest.fail("混用不应产生等待点"))
    with pytest.raises(ValidationError, match="slot 项不能与普通问题混用"):
        _ask([{"question": "矿井名称", "kind": "slot"}, {"question": "选一个", "options": [{"label": "A", "value": "a"}]}])


def test_form_requires_all_slot_questions(monkeypatch):
    """form 只能与全 slot 问题一起使用。"""
    monkeypatch.setattr(tools, "interrupt", lambda _payload: pytest.fail("普通问答带 form 不应产生等待点"))
    with pytest.raises(ValidationError, match="form 只能与全 slot 问题一起使用"):
        _ask([{"question": "选一个", "options": [{"label": "A", "value": "a"}]}], form=_SLOT_FORM)


def test_form_rejects_unknown_fields(monkeypatch):
    """form 的字段是封闭的：未识别的字段整体拒绝，不静默丢弃。"""
    monkeypatch.setattr(tools, "interrupt", lambda _payload: pytest.fail("带未知字段的 form 不应产生等待点"))
    with pytest.raises(ValidationError):
        _ask([{"question": "矿井名称", "kind": "slot"}], form={**_SLOT_FORM, "unexpected": "x"})


def test_slot_text_is_trimmed_and_overlong_text_is_clipped(monkeypatch):
    """slot 文本字段去首尾空白；超长截断而非报错（展示层限制，与 0.7 线一致）。"""
    captured = _capture(monkeypatch, {"q-1": "m³/d"})
    _ask([{"question": "  用水量  ", "kind": "slot", "unit": "  m³/d  "}])
    assert captured[0]["questions"][0]["question"] == "用水量"
    assert captured[0]["questions"][0]["unit"] == "m³/d"

    captured = _capture(monkeypatch, {"q-1": "长"})
    _ask(
        [{"question": "用水量", "kind": "slot", "help": "长" * 501, "unit": "单" * 121}],
        form={**_SLOT_FORM, "breadcrumb": ["章"] * 13, "submit_label": "提" * 41},
    )
    question, form = captured[0]["questions"][0], captured[0]["form"]
    assert len(question["help"]) == 500
    assert len(question["unit"]) == 120
    assert len(form["breadcrumb"]) == 12
    assert len(form["submit_label"]) == 40


def test_form_fields_are_independently_optional(monkeypatch):
    """template 的 name/stages/slot_count 各自独立可选；空 template 与空列表不输出键。"""
    captured = _capture(monkeypatch, {"q-1": "A"})
    _ask([{"question": "矿井名称", "kind": "slot"}], form={"template": {"slot_count": 0}, "breadcrumb": []})
    assert captured[0]["form"] == {"template": {"slot_count": 0}}

    with pytest.raises(ValidationError, match="form 未包含可识别字段"):
        _ask([{"question": "矿井名称", "kind": "slot"}], form={"template": {}})


def test_plain_questions_are_not_detected_as_slot_form(monkeypatch):
    """前端用 every(q => q.kind === 'slot') 判断插槽表单：普通问题的 kind 不能是 slot。"""
    captured = _capture(monkeypatch, {"q-1": "A"})
    _ask([{"question": "选一个", "options": [{"label": "A", "value": "a"}]}])
    assert all(question.get("kind") != "slot" for question in captured[0]["questions"])
