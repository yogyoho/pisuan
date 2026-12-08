"""查标准限值工具 lookup_standard_indicator：从 standard_indicators 查污染物的限值。

[pisuan-custom] 来自 localized 的 test_lookup_standard_indicator.py。0.7 线把法规库当可选扩展，
带「扩展未安装」的兜底；上游 0.8 里法规库是领域工厂模块的固有部分，该兜底已移除。
"""

import pytest

import pisuan.modules.domain_factory.regulation_library.enrichment_service as enrichment_service
from pisuan.modules.extensions.tools.domain_factory_tools import lookup_standard_indicator

pytestmark = pytest.mark.unit

ROW = {
    "doc_code": "GB 3095-2012",
    "unit_no": "4.2",
    "pollutant": "SO2",
    "metric": "年平均浓度限值",
    "limit_value": 60,
    "unit": "μg/m³",
    "condition": "二类区",
}


async def test_lookup_returns_matching_indicators(monkeypatch):
    """命中 → 返回 matched 列表 + count + note；污染物名去掉首尾空白后再查。"""
    seen = []

    async def fake_query(doc_code=None, pollutant=None):
        seen.append((doc_code, pollutant))
        return [dict(ROW)]

    monkeypatch.setattr(enrichment_service, "query_indicators", fake_query)

    out = await lookup_standard_indicator.ainvoke({"pollutant": " SO2 ", "doc_code": "GB 3095-2012"})

    assert seen == [("GB 3095-2012", "SO2")]
    assert out["count"] == 1
    assert out["matched"] == [ROW]
    assert "doc_code" in out["note"]


async def test_lookup_caps_returned_rows_but_reports_total(monkeypatch):
    """返回给模型的至多 20 行，count 仍是命中总数。"""
    rows = [{**ROW, "unit_no": f"表{i}"} for i in range(30)]

    async def fake_query(doc_code=None, pollutant=None):
        return rows

    monkeypatch.setattr(enrichment_service, "query_indicators", fake_query)

    out = await lookup_standard_indicator.ainvoke({"pollutant": "SO2"})

    assert len(out["matched"]) == 20
    assert out["count"] == 30


async def test_lookup_no_match_returns_hint(monkeypatch):
    """无匹配 → matched=[] + hint 引导用 query_kb。"""

    async def fake_query(doc_code=None, pollutant=None):
        return []

    monkeypatch.setattr(enrichment_service, "query_indicators", fake_query)

    out = await lookup_standard_indicator.ainvoke({"pollutant": "罕见污染物"})

    assert out["matched"] == []
    assert "query_kb" in out["hint"]
    assert "全部" in out["hint"]


async def test_lookup_requires_pollutant():
    """pollutant 必填。"""
    out = await lookup_standard_indicator.ainvoke({"pollutant": "   "})
    assert "pollutant 必填" in out["error"]


async def test_lookup_reports_query_failure_as_error(monkeypatch):
    """查询本身出错时返回结构化错误，由模型如实转告。"""

    async def broken_query(doc_code=None, pollutant=None):
        raise RuntimeError("db down")

    monkeypatch.setattr(enrichment_service, "query_indicators", broken_query)

    out = await lookup_standard_indicator.ainvoke({"pollutant": "SO2"})

    assert out == {"matched": [], "error": "查询失败: db down"}
