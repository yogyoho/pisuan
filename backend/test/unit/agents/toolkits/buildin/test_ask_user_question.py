"""测试内置 ask_user_question 工具的格式契约。"""

import json

import pytest

from pisuan.agents.toolkits.buildin import tools


def test_ask_user_question_interrupt_payload_and_result_format(monkeypatch):
    captured_payloads = []
    expected_answer = {"style": "simple"}
    questions = [
        {
            "question_id": "style",
            "question": "选择界面风格",
            "options": [
                {"label": "简洁 (Recommended)", "value": "simple"},
                {"label": "详细", "value": "detailed"},
            ],
            "multi_select": False,
            "allow_other": False,
        }
    ]

    def fake_interrupt(payload):
        captured_payloads.append(payload)
        return expected_answer

    monkeypatch.setattr(tools, "interrupt", fake_interrupt)

    result = tools.ask_user_question.func(questions=questions)

    assert captured_payloads == [{"questions": questions, "source": "ask_user_question"}]
    assert result == {"questions": questions, "answer": expected_answer}


def test_ask_user_question_accepts_json_string_questions(monkeypatch):
    captured_payloads = []

    monkeypatch.setattr(tools, "interrupt", lambda payload: captured_payloads.append(payload) or {"q-1": "A"})

    result = tools.ask_user_question.func(
        questions=json.dumps(
            [
                {
                    "question": "选择一个选项",
                    "options": ["A", "B"],
                    "allow_other": False,
                }
            ],
            ensure_ascii=False,
        )
    )

    assert captured_payloads[0]["source"] == "ask_user_question"
    assert captured_payloads[0]["questions"] == [
        {
            "question_id": "q-1",
            "question": "选择一个选项",
            "options": [{"label": "A", "value": "A"}, {"label": "B", "value": "B"}],
            "multi_select": False,
            "allow_other": False,
        }
    ]
    assert result["answer"] == {"q-1": "A"}


def test_ask_user_question_accepts_free_text_question_without_options(monkeypatch):
    assert "纯问答不提供 options" in tools.ASK_USER_QUESTION_DESCRIPTION
    assert "一张单页表单同时展示并一次提交" in tools.ASK_USER_QUESTION_DESCRIPTION
    assert "默认折叠为 3 行并可展开" in tools.ASK_USER_QUESTION_DESCRIPTION

    captured_payloads = []
    expected_answer = {"destination": "杭州"}
    monkeypatch.setattr(tools, "interrupt", lambda payload: captured_payloads.append(payload) or expected_answer)

    result = tools.ask_user_question.func(
        questions=[{"question_id": "destination", "question": "你想去哪个城市？"}]
    )

    assert captured_payloads == [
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
    assert result["answer"] == expected_answer


def test_ask_user_question_rejects_empty_questions():
    with pytest.raises(ValueError, match="questions 至少需要包含一个有效问题"):
        tools.ask_user_question.func(questions=[])


@pytest.mark.parametrize(
    "description",
    [
        "原 7 插槽。结构：发文日期 → 文件名称 → 控制指标。",
        (
            "原 7 插槽。结构：发文日期 → 文件名称 → 控制指标。\n\n"
            "详情：\n完整模板：{{发文日期}}，{{发文机关}}下发了《{{政策文件名称}}》。"
        ),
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
        "原文：\u200b\u0301\n插槽：0 项",
        "原文：表头含序号、指标名称、数值、单位，行项为总用水量。插槽 7 项。",
        "原文：",
        "",
        "原文：结构：发文日期 → 文件名称。\n插槽：0 项",
        "原文：本模板无插槽，结构：A → B → C。",
        "原文：表头含序号、指标名称、数值、单位，共 20 个插槽。",
        (
            "原文：表 6.1-3，单位：万m³/a。\n插槽：\n"
            "来源：模板库｜插槽：0 项"
        ),
        (
            "原文：表 6.1-2，单位：万m³/a。\n\n"
            "详情：\n结构：...\n适用：...\n插槽：0 项"
        ),
    ],
)
def test_template_option_requires_actual_template_text(description):
    """模板选项只写结构摘要、详情或元占位时拒绝发卡，逼出可比较的模板原文。"""
    with pytest.raises(ValueError, match="模板原文"):
        tools.ask_user_question.func(
            questions=[
                {
                    "question": "6.1.3 用哪份模板？",
                    "options": [
                        {
                            "label": "单一目标年控制指标段",
                            "value": "TPL_PARA_3708e05dd483",
                            "description": description,
                        }
                    ],
                    "allow_other": False,
                }
            ]
        )


def test_template_option_accepts_text_pattern_and_slot_counts(monkeypatch):
    """长首行、无插槽、无文本占位但有槽、详情元占位均可放行。"""
    monkeypatch.setattr(tools, "interrupt", lambda payload: {"q-1": "TPL_PARA_3708e05dd483"})

    result = tools.ask_user_question.func(
        questions=[
            {
                "question": "选一份模板",
                "options": [
                    {
                        "label": "模板库｜XX矿区叙述段",
                        "value": "TPL_PARA_3708e05dd483",
                        "description": (
                            "模板原文：" + "项目概况与主要环境问题" * 12
                            + "{{发文日期}}，{{发文机关}}下发了《{{政策文件名称}}》。"
                        ),
                    },
                    {
                        "label": "题注行",
                        "value": "TPL_PARA_5dd5748a3d36",
                        "description": "原文：表 6.1-2，单位：万m³/a。\n插槽：0 项",
                    },
                    {
                        "label": "原文带详情",
                        "value": "TPL_PARA_5dd5748a3d38",
                        "description": (
                            "原文：{{发文日期}}，{{发文机关}}下发了《{{政策文件名称}}》。\n\n"
                            "详情：\n结构：... {{插槽}}"
                        ),
                    },
                    {
                        "label": "无文本占位有槽",
                        "value": "TPL_PARA_5dd5748a3d39",
                        "description": (
                            "原文：[叙述标记: 该段落主要为表格结构定义，包含章节索引、表格编号、"
                            "计量单位及表格主体数据区]\n插槽：2 项"
                        ),
                    },
                ],
                "allow_other": False,
            }
        ]
    )

    assert result["answer"] == {"q-1": "TPL_PARA_3708e05dd483"}


def test_template_option_accepts_summary_words_inside_real_text(monkeypatch):
    """真实正文中的「工程结构：」和箭头不按摘要前缀误拒。"""
    monkeypatch.setattr(tools, "interrupt", lambda payload: {"q-1": "TPL_PARA_5dd5748a3d40"})

    result = tools.ask_user_question.func(
        questions=[
            {
                "question": "选一份模板",
                "options": [
                    {
                        "label": "真实工程段",
                        "value": "TPL_PARA_5dd5748a3d40",
                        "description": (
                            "原文：项目工程结构：主要包括主体工程、辅助工程和公用工程；"
                            "工艺流程为原煤→筛分→洗选→产品。\n插槽：2 项"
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
    monkeypatch.setattr(tools, "interrupt", lambda payload: {"q-1": "TPL_PARA_816b9758da27"})

    result = tools.ask_user_question.func(
        questions=[
            {
                "question": "选一份模板",
                "options": [
                    {
                        "label": "生产用水段",
                        "value": "TPL_PARA_816b9758da27",
                        "description": (
                            "原文：（1）生产用水 生产用水优先取用{{优先水源来源}}，"
                            "不足部分取用{{补充水源来源}}。\n插槽：2 项"
                        ),
                    }
                ],
                "allow_other": False,
            }
        ]
    )

    assert result["answer"] == {"q-1": "TPL_PARA_816b9758da27"}


def test_template_option_rejects_example_label():
    """模板选项 label 仍不能写「示例：」这类格式说明。"""
    with pytest.raises(ValueError, match="示例占位"):
        tools.ask_user_question.func(
            questions=[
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


def test_non_template_option_rejects_xx_label():
    """普通选项的 XX 示例占位仍拒绝。"""
    with pytest.raises(ValueError, match="示例占位"):
        tools.ask_user_question.func(
            questions=[
                {
                    "question": "选一份参照",
                    "options": [
                        {
                            "label": "XX矿区参照",
                            "value": "SAMPLE_REF_1",
                            "description": "结构摘要",
                        }
                    ],
                    "allow_other": False,
                }
            ]
        )


def test_non_paragraph_template_value_is_not_guarded(monkeypatch):
    """非 TPL_PARA_ 值不进入段落模板原文 guard；当前范围限制固定。"""
    monkeypatch.setattr(tools, "interrupt", lambda payload: {"q-1": "SAMPLE_REF_123"})

    result = tools.ask_user_question.func(
        questions=[
            {
                "question": "选一份参照",
                "options": [
                    {
                        "label": "参照",
                        "value": "SAMPLE_REF_123",
                        "description": "结构摘要",
                    }
                ],
                "allow_other": False,
            }
        ]
    )

    assert result["answer"] == {"q-1": "SAMPLE_REF_123"}
