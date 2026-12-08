"""领域工厂工具测试共用：知识库可见范围的替身与最小的运行上下文。"""

from langgraph.prebuilt.tool_node import ToolRuntime

DEFAULT_WORLD = (
    {"kb_id": "kb", "name": "测试库", "description": None, "kb_type": "milvus"},
    {"kb_id": "kb_hengcheng", "name": "横城矿区库", "description": None, "kb_type": "milvus"},
)


def patch_visible_knowledge_bases(monkeypatch, world=None):
    """以固定的知识库世界替身 visible_knowledge_bases。

    与真实实现一致：会话选择 "all" 时返回用户可见的全部，列表时取交集，空选择看不到任何库。
    返回调用记录 [(uid, selection)]，供断言工具把身份与范围原样传给了权限判定。
    """
    summaries = DEFAULT_WORLD if world is None else world
    calls = []

    async def fake(uid, *, selection="all"):
        calls.append((uid, selection))
        selected = None if selection == "all" else set(selection or [])
        return [dict(kb) for kb in summaries if selected is None or kb["kb_id"] in selected]

    monkeypatch.setattr("pisuan.modules.knowledge.services.access.visible_knowledge_bases", fake)
    return calls


def make_runtime(*, knowledges="all", uid="user-1", with_workdir=False):
    """构造领域工具用的 ToolRuntime；with_workdir 时带上报告工具写文件所需的 Project Workdir。"""
    context = {"uid": uid, "thread_id": "thread-1", "knowledges": knowledges}
    if with_workdir:
        context["workdir_relative_path"] = "projects/w1"
    return ToolRuntime(
        state={},
        context=context,
        config={},
        stream_writer=lambda *args, **kwargs: None,
        tool_call_id="tc_test",
        store=None,
    )
