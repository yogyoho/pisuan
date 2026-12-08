"""领域工厂的计算工具：A 值法大气容量、一维稳态水质模型、沉陷参数查表。

[pisuan-custom] 来自 localized 的 test_tools.py。上游 0.8 不再有「列出系统里全部知识库」的接口，
沉陷查表改为只在当前会话可见的 milvus 库里检索，这里补了对应的用例。
"""

import asyncio
from unittest.mock import AsyncMock

import pytest

import pisuan.modules.extensions.tools.domain_factory_tools as tools_mod
from test.unit.support.domain_factory_tools import make_runtime, patch_visible_knowledge_bases

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
async def _drain_usage_tracking():
    yield
    await asyncio.gather(*list(tools_mod._tracking_tasks), return_exceptions=True)


# ========== calculate_a_value ==========


def test_calculate_a_value_computes_basic_case():
    """A=3.5, Ci=0.07, Si=100 → capacity = 3.5*0.07*100/10000 = 0.00245"""
    result = asyncio.run(tools_mod.calculate_a_value.ainvoke({"A": 3.5, "Ci": 0.07, "Si": 100.0}))
    assert result["capacity"] == 0.0025  # round(0.00245, 4) = 0.0025
    assert result["unit"] == "10⁴ t/a"
    assert "C = A × Ci × Si" in result["formula"]


def test_calculate_a_value_handles_zero_area():
    """Si=0 时返回 capacity=0，不应崩溃。"""
    result = asyncio.run(tools_mod.calculate_a_value.ainvoke({"A": 3.5, "Ci": 0.07, "Si": 0.0}))
    assert result["capacity"] == 0.0


def test_calculate_a_value_handles_large_values():
    """大面积矿区返回合理的大容量值。"""
    result = asyncio.run(tools_mod.calculate_a_value.ainvoke({"A": 4.0, "Ci": 0.15, "Si": 500.0}))
    assert result["capacity"] > 0
    assert result["unit"] == "10⁴ t/a"
    assert len(result["steps"]) == 2


# ========== calculate_water_capacity ==========


def test_calculate_water_capacity_basic():
    """C0=10, K=0.15, x=1000, u=0.5 → 浓度应衰减。"""
    result = asyncio.run(tools_mod.calculate_water_capacity.ainvoke({"C0": 10.0, "K": 0.15, "x": 1000.0, "u": 0.5}))
    assert 0 < result["Cx"] < 10.0
    assert result["unit"] == "mg/L"
    assert len(result["steps"]) == 3


def test_calculate_water_capacity_fast_flow_no_decay():
    """快速流动（u 极大）时几乎不衰减。"""
    result = asyncio.run(tools_mod.calculate_water_capacity.ainvoke({"C0": 10.0, "K": 0.01, "x": 10.0, "u": 100.0}))
    assert abs(result["Cx"] - 10.0) < 0.1


def test_calculate_water_capacity_stagnant_full_decay():
    """静止水体（u 极小）长距离后几乎完全降解。"""
    result = asyncio.run(tools_mod.calculate_water_capacity.ainvoke({"C0": 10.0, "K": 1.0, "x": 50000.0, "u": 0.001}))
    assert result["Cx"] < 1.0


# ========== lookup_subsidence_params ==========

MILVUS_WORLD = (
    {"kb_id": "kb_a", "name": "规范库", "description": None, "kb_type": "milvus"},
    {"kb_id": "kb_b", "name": "模板库", "description": None, "kb_type": "milvus"},
    {"kb_id": "kb_c", "name": "他人库", "description": None, "kb_type": "milvus"},
)


def _patch_retrieve(monkeypatch, retrieve):
    import pisuan.modules.knowledge.runtime as runtime_module

    monkeypatch.setattr(runtime_module.knowledge_base, "retrieve", retrieve)


@pytest.mark.parametrize(
    "world",
    [
        (),
        ({"kb_id": "kb_x", "name": "dify库", "description": None, "kb_type": "dify"},),
    ],
    ids=["没有知识库", "只有非 milvus 库"],
)
async def test_lookup_subsidence_params_without_milvus_kb(monkeypatch, world):
    """没有可用的 milvus 库 → 返回 hint，不崩溃。"""
    patch_visible_knowledge_bases(monkeypatch, world=world)
    retrieved = AsyncMock()
    _patch_retrieve(monkeypatch, retrieved)

    result = await tools_mod.lookup_subsidence_params.ainvoke(
        {"depth": "300-500m", "coal_seam": "2-5m", "angle": "0-15°", "runtime": make_runtime()}
    )
    assert result["matched"] is None
    assert "milvus" in result["hint"]
    retrieved.assert_not_awaited()


async def test_lookup_subsidence_params_merges_hits_from_visible_milvus_kbs(monkeypatch):
    """逐个检索会话可见的 milvus 库并合并命中（每库至多 3 条），带来源标注。"""
    visibility_calls = patch_visible_knowledge_bases(monkeypatch, world=MILVUS_WORLD)
    retrieved = []

    async def retrieve(kb_id, query):
        retrieved.append((kb_id, query))
        if kb_id == "kb_c":
            raise AssertionError("不在会话范围内的知识库不得被检索")
        if kb_id == "kb_a":
            return {"results": [{"file_id": f"f{i}", "content": f"下沉系数 0.6{i}"} for i in range(1, 5)]}
        return {"results": [{"file_id": "g1", "content": "倾角 10°"}]}

    _patch_retrieve(monkeypatch, retrieve)
    runtime = make_runtime(knowledges=["kb_a", "kb_b"], uid="user-7")

    result = await tools_mod.lookup_subsidence_params.ainvoke(
        {"depth": "300-500m", "coal_seam": "2-5m", "angle": "0-15°", "runtime": runtime}
    )

    assert [kb_id for kb_id, _ in retrieved] == ["kb_a", "kb_b"]
    assert retrieved[0][1] == "地表沉陷预测 采深300-500m 煤层2-5m 倾角0-15°"
    assert len(result["matched"]) == 4, "kb_a 取前 3 条，kb_b 1 条"
    assert result["matched"][0] == {"content": "下沉系数 0.61", "source": "规范库(f1)"}
    assert result["matched"][3]["content"] == "倾角 10°"
    assert "核对适用条件" in result["note"]
    assert visibility_calls == [("user-7", ["kb_a", "kb_b"])]


async def test_lookup_subsidence_params_caps_total_hits(monkeypatch):
    """合并后的命中至多返回 6 条。"""
    patch_visible_knowledge_bases(monkeypatch, world=MILVUS_WORLD[:2])

    async def retrieve(kb_id, query):
        return {"results": [{"file_id": f"{kb_id}-{i}", "content": f"{kb_id} 第 {i} 条"} for i in range(5)]}

    _patch_retrieve(monkeypatch, retrieve)
    result = await tools_mod.lookup_subsidence_params.ainvoke(
        {"depth": "300-500m", "coal_seam": "2-5m", "angle": "0-15°", "runtime": make_runtime(knowledges=["kb_a", "kb_b"])}
    )
    assert len(result["matched"]) == 6


async def test_lookup_subsidence_params_without_match_returns_hint(monkeypatch):
    patch_visible_knowledge_bases(monkeypatch, world=MILVUS_WORLD[:1])
    _patch_retrieve(monkeypatch, AsyncMock(return_value={"results": []}))

    result = await tools_mod.lookup_subsidence_params.ainvoke(
        {"depth": "300-500m", "coal_seam": "2-5m", "angle": "0-15°", "runtime": make_runtime(knowledges=["kb_a"])}
    )
    assert result["matched"] is None
    assert "未找到匹配的地质条件" in result["hint"]


async def test_lookup_subsidence_params_reports_query_failure(monkeypatch):
    """检索本身出错时返回结构化错误，由模型如实转告。"""
    patch_visible_knowledge_bases(monkeypatch, world=MILVUS_WORLD[:1])
    _patch_retrieve(monkeypatch, AsyncMock(side_effect=RuntimeError("milvus down")))

    result = await tools_mod.lookup_subsidence_params.ainvoke(
        {"depth": "300-500m", "coal_seam": "2-5m", "angle": "0-15°", "runtime": make_runtime(knowledges=["kb_a"])}
    )
    assert result["matched"] is None
    assert "KB 查询失败" in result["error"]


# ========== check_content_contract ==========


def test_check_content_contract_all_covered():
    """所有 key_elements 都在 content_md 中出现 → 空 warnings。"""
    contract = {"key_elements": ["气候类型", "气温", "降水"]}
    markdown = "本区气候类型为温带季风气候,年平均气温12.5℃,年降水量600mm。"
    assert tools_mod.check_content_contract(markdown, contract) == []


def test_check_content_contract_missing_elements():
    """部分 key_elements 未出现 → warning 列出缺失项。"""
    contract = {"key_elements": ["气候类型", "气温", "降水", "风向风速"]}
    markdown = "本区气候类型为温带季风气候,年平均气温12.5℃。"
    warnings = tools_mod.check_content_contract(markdown, contract)
    assert len(warnings) == 1
    assert "降水" in warnings[0]
    assert "风向风速" in warnings[0]


@pytest.mark.parametrize(
    "contract",
    [None, {"min_word_count": 800}, {"key_elements": []}],
    ids=["没有契约", "没有 key_elements", "key_elements 为空"],
)
def test_check_content_contract_without_elements(contract):
    """没有可校验的要素时返回空列表。"""
    assert tools_mod.check_content_contract("内容", contract) == []
