"""lookup_regional_fact 工具测试（写手消费区域事实仓库）。

归属管理页裁决产物（confirmed 事实）此前没有任何写手工具消费；本工具是唯一只读通道：
region_key 必填（一地区一库，不跨区混供）、仅 confirmed、q 子串过滤、无匹配给结构化 hint、
取用走 _track_usage 埋点。仓库契约（status 下推过滤）以替身忠实模拟。
"""

import asyncio

import pytest

import pisuan.modules.extensions.tools.domain_factory_tools as tools_mod
from test.unit.support.domain_factory_tools import make_runtime, patch_visible_knowledge_bases
from pisuan.modules.extensions.tools.registry import get_all_tool_instances

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _visible_knowledge_bases(monkeypatch):
    """会话可见的知识库世界：kb 与 kb_hengcheng。"""
    return patch_visible_knowledge_bases(monkeypatch)


@pytest.fixture(autouse=True)
async def _drain_usage_tracking():
    yield
    await asyncio.gather(*list(tools_mod._tracking_tasks), return_exceptions=True)


def _fake_repo(monkeypatch, rows, capture=None):
    """以仓库契约模拟 list_regional_facts：KB / 归属 / region / type / status 过滤下推。"""

    async def get_kb_attribution(self, kb_id):
        return {"bound": True, "mixed": False, "attribution": "attr_hengcheng"}

    async def _list(self, region_key=None, fact_type=None, status=None, kb_id=None, attribution=None, page=1, page_size=20):
        if capture is not None:
            capture.update(
                region_key=region_key,
                fact_type=fact_type,
                status=status,
                kb_id=kb_id,
                attribution=attribution,
                page_size=page_size,
            )
        out = [
            r
            for r in rows
            if (status is None or r["status"] == status)
            and (region_key is None or r["region_key"] == region_key)
            and (fact_type is None or r["fact_type"] == fact_type)
        ]
        return out, len(out)

    repo = type("R", (), {"get_kb_attribution": get_kb_attribution, "list_regional_facts": _list})
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", repo)


def _fact(i, status="confirmed", content="事实内容", fact_type="monitoring", region_key="宁夏/横城"):
    return {
        "id": i,
        "fact_type": fact_type,
        "region_key": region_key,
        "content": content,
        "status": status,
        "year": 2023,
        "source_task_id": "t1",
        "source_task_file_name": "a.docx",
        "source_ref": "详查报告 §4.2",
        "created_at": "2026-10-12T00:00:00",
        "updated_at": None,
        "kb_id": "kb_hengcheng",
        "attribution": "attr_hengcheng",
    }


def _runtime(kb_id="kb_hengcheng"):
    return make_runtime(knowledges=[kb_id] if kb_id else [])


def test_registered_in_registry():
    """工具注册在全局工具注册表里，可被任何智能体选用。"""
    assert tools_mod.lookup_regional_fact in get_all_tool_instances()


async def test_requires_region_key(monkeypatch):
    """region_key 缺省不跨区混供：报错并引导先确认矿区，仓库不被调用。"""
    calls = {}
    _fake_repo(monkeypatch, [], capture=calls)
    out = await tools_mod.lookup_regional_fact.ainvoke({"fact_type": "monitoring", "runtime": _runtime()})
    assert "error" in out
    assert calls == {}


async def test_rejects_invalid_fact_type(monkeypatch):
    calls = {}
    _fake_repo(monkeypatch, [], capture=calls)
    out = await tools_mod.lookup_regional_fact.ainvoke({"fact_type": "whatever", "region_key": "宁夏/横城", "runtime": _runtime()})
    assert "error" in out
    assert calls == {}


async def test_returns_confirmed_only_with_projection(monkeypatch):
    """仅 confirmed：status 下推仓库过滤，draft 恒不外露；输出按写作需要投影。"""
    capture = {}
    rows = [
        _fact(1),
        _fact(2, status="draft", content="草稿事实"),
        _fact(3, status="retired", content="已退役事实"),
    ]
    _fake_repo(monkeypatch, rows, capture=capture)
    out = await tools_mod.lookup_regional_fact.ainvoke({"fact_type": "monitoring", "region_key": "宁夏/横城", "runtime": _runtime()})
    assert capture["status"] == "confirmed"
    assert capture["kb_id"] == "kb_hengcheng"
    assert capture["attribution"] == "attr_hengcheng"
    assert capture["region_key"] == "宁夏/横城"
    assert capture["fact_type"] == "monitoring"
    assert [f["content"] for f in out["facts"]] == ["事实内容"]
    assert set(out["facts"][0]) == {"fact_type", "region_key", "kb_id", "content", "year", "source_ref"}
    assert out["total"] == 1
    assert "source_ref" in out["note"]


async def test_q_filters_by_content_substring(monkeypatch):
    rows = [
        _fact(1, content="3 煤层涌水量长期观测数据"),
        _fact(2, content="河流水质本底监测"),
    ]
    _fake_repo(monkeypatch, rows)
    out = await tools_mod.lookup_regional_fact.ainvoke(
        {"fact_type": "monitoring", "region_key": "宁夏/横城", "q": "涌水量", "runtime": _runtime()}
    )
    assert out["total"] == 1
    assert out["facts"][0]["content"] == "3 煤层涌水量长期观测数据"


async def test_no_match_returns_structured_hint(monkeypatch):
    """无匹配 → 结构化 hint（引导类比矿 / 业主数据路径），不是裸空结果。"""
    _fake_repo(monkeypatch, [])
    out = await tools_mod.lookup_regional_fact.ainvoke({"fact_type": "monitoring", "region_key": "未知区", "runtime": _runtime()})
    assert out["facts"] == []
    assert out["total"] == 0
    assert "hint" in out


async def test_usage_tracked(monkeypatch):
    """取用走 _track_usage 埋点（result_count 为命中数）。"""
    _fake_repo(monkeypatch, [_fact(1, fact_type="measure")])
    seen = {}
    monkeypatch.setattr(tools_mod, "_track_usage", lambda name, **kwargs: seen.update(name=name, **kwargs))
    await tools_mod.lookup_regional_fact.ainvoke({"fact_type": "measure", "region_key": "宁夏/横城", "runtime": _runtime()})
    assert seen["name"] == "lookup_regional_fact"
    assert seen["result_count"] == 1
    assert seen["args_summary"]["region_key"] == "宁夏/横城"
    assert seen["args_summary"]["kb_id"] == "kb_hengcheng"


async def test_requires_provable_knowledge_base_scope(monkeypatch):
    """零库、显式不可见库都不得查询事实；事实必须绑定会话可见知识库。"""
    calls = {}
    _fake_repo(monkeypatch, [], capture=calls)
    with pytest.raises(ValueError, match="没有启用知识库"):
        await tools_mod.lookup_regional_fact.ainvoke({"fact_type": "monitoring", "region_key": "宁夏/横城", "runtime": _runtime("")})
    with pytest.raises(ValueError, match="可见范围"):
        await tools_mod.lookup_regional_fact.ainvoke(
            {"fact_type": "monitoring", "region_key": "宁夏/横城", "kb_id": "kb-other", "runtime": _runtime()}
        )
    assert calls == {}
