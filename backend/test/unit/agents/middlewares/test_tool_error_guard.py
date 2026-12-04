from __future__ import annotations

from types import SimpleNamespace

from langchain_core.messages import ToolMessage

from pisuan.agents.middlewares.tool_error_guard import ToolErrorGuardMiddleware


def _request(tool_name: str = "ask_user_question", tool_call_id: str = "call-1"):
    return SimpleNamespace(tool_call={"name": tool_name, "id": tool_call_id})


def _run(exc: Exception, tool_name: str = "ask_user_question") -> ToolMessage:
    mw = ToolErrorGuardMiddleware()
    result = mw.wrap_tool_call(_request(tool_name), lambda _request: (_ for _ in ()).throw(exc))
    assert isinstance(result, ToolMessage)
    assert result.status == "error"
    assert result.tool_call_id == "call-1"
    assert result.name == tool_name
    return result


def test_value_error_message_is_passed_through():
    """校验类异常的 message 是面向模型写的自纠错指引，必须带回。"""
    result = _run(ValueError("模板选项「样例A」的 description 首个非空行不是模板原文；请改写后重新调用。"))
    assert "首个非空行不是模板原文" in result.text
    assert "ValueError" in result.text


def test_type_error_message_is_passed_through():
    result = _run(TypeError("missing 1 required positional argument: 'report_type'"))
    assert "report_type" in result.text


def test_unknown_exception_hides_message():
    """其余异常的 message 可能含凭据或私有路径，只保留类型名。"""
    result = _run(RuntimeError("password=secret path=/home/gem/user-data/x"))
    assert "secret" not in result.text
    assert "RuntimeError" in result.text


def test_message_is_truncated_and_newlines_flattened():
    long_message = "校验失败：" + "很长的提示" * 200 + "\n第二行"
    result = _run(ValueError(long_message))
    assert len(result.text) < 700
    assert "\n第二行" not in result.text.split("\n")[0]


def test_hint_always_present():
    result = _run(ValueError("x"))
    assert "请分析报错原因后继续" in result.text
