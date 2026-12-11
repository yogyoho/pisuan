"""等待点投影对插槽表单上下文（form）的透传。

[pisuan-custom] 插槽填写表单的 ask_user_question 等待点带一个 form（标题 / 章节 / 面包屑 / 模板 /
按钮文案）。上游 0.8 把中断投影成固定结构的载荷与持久等待点，原本只带 questions / source，form 会
在服务端被丢弃——对话框能弹出但表头全空。本文件守住两件事：

1. 有 form 时，三处投影（载荷、持久等待点、对象形态中断的归一）都原样带上它；
2. 没有 form 时，结构回到上游原样——不出现 form 键，审批与协作类等待点不受影响。

与同目录上游的 test_chat_stream_interrupt.py 分开存放，避免同步上游时冲突。
"""

from types import SimpleNamespace

import pytest

import pisuan.modules.agents.services.execution as svc
import pisuan.modules.agents.state_projection as interrupt_projection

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
_SLOT_QUESTIONS = [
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
        "required": False,
        "wide": False,
        "value": "2026年",
        "origin": "template",
        "confidence": "高",
    },
]
_PLAIN_QUESTIONS = [{"question_id": "q-1", "question": "你想去哪个城市？", "options": [], "multi_select": False, "allow_other": True}]


def _slot_interrupt(**overrides) -> dict:
    payload = {"questions": _SLOT_QUESTIONS, "source": "ask_user_question", "form": _SLOT_FORM}
    payload.update(overrides)
    return payload


# ── 有 form：三处投影都带上 ─────────────────────────────────────────────────


def test_payload_carries_form_for_slot_form_waitpoint():
    result = svc.build_pending_interrupt_payload([SimpleNamespace(value=_slot_interrupt())], "thread-1")
    assert result["status"] == "ask_user_question_required"
    assert result["form"] == _SLOT_FORM
    assert result["form"] is _SLOT_FORM  # 原样投影，不重新规范化、不拷贝
    assert result["questions"] is _SLOT_QUESTIONS
    # slot 专属字段随 question 原样到达前端（对话框靠 kind === 'slot' 判别）
    assert all(question["kind"] == "slot" for question in result["questions"])
    assert result["questions"][1]["value"] == "2026年"


def test_waitpoint_carries_form_for_answer_kind():
    waitpoint = svc._waitpoint_from_interrupt(_slot_interrupt(), "run-1")
    assert waitpoint["kind"] == "answer"
    assert waitpoint["form"] == _SLOT_FORM
    assert waitpoint["questions"] is _SLOT_QUESTIONS
    assert waitpoint["calls"] == []
    assert waitpoint["run_id"] == "run-1"


def test_object_interrupt_is_coerced_with_form():
    coerced = interrupt_projection._coerce_interrupt_payload(SimpleNamespace(questions=_SLOT_QUESTIONS, source="ask_user_question", form=_SLOT_FORM))
    assert coerced == {"questions": _SLOT_QUESTIONS, "source": "ask_user_question", "form": _SLOT_FORM}


def test_form_survives_the_whole_projection_chain():
    """中断 → 载荷 → 等待点，端到端：form 与 slot 字段都还在。"""
    payload = svc.build_pending_interrupt_payload([SimpleNamespace(value=_slot_interrupt())], "thread-1")
    waitpoint = svc._waitpoint_from_interrupt(payload, "run-1")
    assert waitpoint["kind"] == "answer"
    assert waitpoint["form"] == _SLOT_FORM
    assert [question["kind"] for question in waitpoint["questions"]] == ["slot", "slot"]


# ── 没有 form：结构回到上游原样 ──────────────────────────────────────────────


def test_plain_question_payload_has_no_form_key():
    result = svc.build_pending_interrupt_payload(
        [SimpleNamespace(value={"questions": _PLAIN_QUESTIONS, "source": "ask_user_question"})], "thread-1"
    )
    assert result == {
        "status": "ask_user_question_required",
        "questions": _PLAIN_QUESTIONS,
        "source": "ask_user_question",
        "thread_id": "thread-1",
    }


@pytest.mark.parametrize("form", [None, {}, "not a dict", []])
def test_empty_or_invalid_form_is_not_projected(form):
    """空 form、非对象 form 一律不带上——上游载荷不因无效输入而多出键。"""
    payload = {"questions": _PLAIN_QUESTIONS, "source": "ask_user_question", "form": form}
    assert "form" not in svc.build_pending_interrupt_payload([SimpleNamespace(value=payload)], "thread-1")
    assert "form" not in svc._waitpoint_from_interrupt(payload, "run-1")
    coerced = interrupt_projection._coerce_interrupt_payload(SimpleNamespace(questions=_PLAIN_QUESTIONS, source="ask_user_question", form=form))
    assert "form" not in coerced


def test_plain_question_waitpoint_has_no_form_key():
    waitpoint = svc._waitpoint_from_interrupt({"questions": _PLAIN_QUESTIONS, "source": "ask_user_question"}, "run-1")
    assert set(waitpoint) == {"id", "run_id", "kind", "calls", "questions"}


def test_approval_waitpoint_never_carries_form():
    """审批类等待点即使载荷里混入了 form 也不带：form 只属于回答类等待点。"""
    approval = {
        "status": "human_approval_required",
        "approval": {
            "action_requests": [{"name": "execute", "args": {"command": "ls"}}],
            "review_configs": [{"allowed_decisions": ["approve", "reject"]}],
        },
        "form": _SLOT_FORM,
    }
    waitpoint = svc._waitpoint_from_interrupt(approval, "run-1")
    assert waitpoint["kind"] == "approval"
    assert "form" not in waitpoint
    assert set(waitpoint) == {"id", "run_id", "kind", "calls", "questions"}


def test_cooperation_waitpoint_unchanged():
    """协作类等待点不经过回答分支，结构与上游一致。"""
    waitpoint = svc._waitpoint_from_interrupt({"status": "cooperation_waiting", "waits": []}, "run-1")
    assert set(waitpoint) == {"id", "run_id", "kind", "waits"}
    assert waitpoint["kind"] == "cooperation"


# ── 回答校验：插槽表单的回答要满足的约束 ───────────────────────────────────


def test_resume_validation_ignores_form_and_keeps_question_order_rule():
    """回答校验只看 kind 与 questions；form 的存在不改变「回答须覆盖全部问题并保持顺序」的规则。

    这条约束决定了前端必须为选填插槽也提交一条 answer（可以是空值），不能跳过。
    """
    from pisuan.modules.agents.services.turns import InvalidInputError, _validate_resume_response

    waitpoint = svc._waitpoint_from_interrupt(_slot_interrupt(), "run-1")
    full = {"type": "answer", "answers": [{"question_id": "q-1", "answer": "XX矿"}, {"question_id": "q-2", "answer": ""}]}
    assert _validate_resume_response(waitpoint, full) == {"q-1": "XX矿", "q-2": ""}

    skipped_optional = {"type": "answer", "answers": [{"question_id": "q-1", "answer": "XX矿"}]}
    with pytest.raises(InvalidInputError, match="回答必须覆盖等待点全部问题并保持顺序"):
        _validate_resume_response(waitpoint, skipped_optional)
