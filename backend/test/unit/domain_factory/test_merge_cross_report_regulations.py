"""跨报告知识合并的 regulations 聚合契约。

[pisuan-custom] bug 修复的回归测试：_merge_cross_report_knowledge 的 docstring 写明
「聚合 key_points/regulations」，但原实现只合并了 key_points，从图里聚合出来的 all_reg
取了不用——子章节的标准依据从来合不到标准章节点上。
"""

import json
from types import SimpleNamespace

import pytest

from pisuan.modules.domain_factory.services.domain_factory_service import DomainFactoryService
from pisuan.modules.domain_factory.services.graph_builder import GraphBuilder

pytestmark = pytest.mark.unit

REG_A = {"code": "GB 3838-2002", "title": "地表水环境质量标准", "effective_date": "2002-06-01", "scope": "全国"}
REG_C = {"code": "GB/T 14848-2017", "title": "地下水质量标准", "effective_date": "2017-10-01", "scope": "全国"}


class _FakeResult:
    def __init__(self, record=None, rows=None):
        self._record = record
        self._rows = rows or []

    def single(self):
        return self._record

    def __iter__(self):
        return iter(self._rows)


class _FakeSession:
    """按语句片段分发替身返回；记录全部 SET 语句的参数供断言。"""

    def __init__(self, records):
        self.records = records
        self.set_params = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def run(self, statement, **params):
        if "SET std." in statement:
            self.set_params.append((statement, params))
        for fragment, result in self.records.items():
            if fragment in statement:
                return result
        return _FakeResult()

    def close(self):
        pass


def _install(monkeypatch, session, regulations_json):
    """装配合并函数的全部外部依赖；返回待测的服务实例。

    只有 key_points 聚合查询返回数据（all_kp 空、all_reg 携带子章节的标准依据），
    其余查询走空返回，函数只走 key_points / regulations 合并这一段。
    """
    records = {
        "collect(DISTINCT sub.key_points)": _FakeResult({"node_id": "std-node-1", "all_kp": [], "all_reg": regulations_json}),
    }
    session.records = records
    monkeypatch.setattr(GraphBuilder, "_get_driver", lambda self: SimpleNamespace(session=lambda: session))
    monkeypatch.setattr(GraphBuilder, "close", lambda self: None)

    async def fake_attribution(*args, **kwargs):
        return "attr"

    instance = DomainFactoryService()
    monkeypatch.setattr(instance.repo, "resolve_attribution_key", fake_attribution)
    return instance


def regulation_writes(session):
    return [params for statement, params in session.set_params if "SET std.regulations" in statement]


async def test_sub_chapter_regulations_are_merged_into_the_standard_chapter(monkeypatch):
    """子章节的 regulations 合并写回标准章节点：JSON 数组形态、字段全保留。"""
    regulations_json = [json.dumps([REG_A], ensure_ascii=False)]
    session = _FakeSession({})
    instance = _install(monkeypatch, session, regulations_json)

    out = await instance._merge_cross_report_knowledge({"report_type_code": "eia_report"})

    assert out["status"] == "ok"
    writes = regulation_writes(session)
    assert writes, "子章节的 regulations 应被合并写回标准章节点"
    assert json.loads(writes[0]["regs"]) == [REG_A]


async def test_duplicate_regulations_are_deduplicated(monkeypatch):
    """两个子章节引用同一部标准（字段一致）时只保留一条；字段有差异的都保留。"""
    regulations_json = [json.dumps([REG_A], ensure_ascii=False), json.dumps([REG_A, REG_C], ensure_ascii=False)]
    session = _FakeSession({})
    instance = _install(monkeypatch, session, regulations_json)

    await instance._merge_cross_report_knowledge({"report_type_code": "eia_report"})

    writes = regulation_writes(session)
    assert writes, "regulations 应被合并写回"
    assert json.loads(writes[0]["regs"]) == [REG_A, REG_C]


async def test_no_regulations_produces_no_write(monkeypatch):
    """没有标准依据时不写 regulations（与 key_points 的「空不写」同纪律）。"""
    session = _FakeSession({})
    instance = _install(monkeypatch, session, [])

    await instance._merge_cross_report_knowledge({"report_type_code": "eia_report"})

    assert regulation_writes(session) == []
