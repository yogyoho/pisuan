"""取用率埋点：台账表仓库方法与工具侧的 _track_usage 接线。"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

import pisuan.modules.domain_factory.repositories.domain_factory_repository as repository_module
import pisuan.modules.extensions.tools.domain_factory_tools as tools_mod

pytestmark = pytest.mark.unit


class _FakeSession:
    def __init__(self):
        self.added = []

    def add(self, row):
        self.added.append(row)


def _fake_pg(monkeypatch, session):
    context_manager = MagicMock()
    context_manager.__aenter__ = AsyncMock(return_value=session)
    context_manager.__aexit__ = AsyncMock(return_value=False)
    fake_pg = MagicMock()
    fake_pg.get_async_session_context = MagicMock(return_value=context_manager)
    monkeypatch.setattr(repository_module, "pg_manager", fake_pg)
    return repository_module


async def test_record_tool_usage_inserts_row(monkeypatch):
    session = _FakeSession()
    module = _fake_pg(monkeypatch, session)
    repo = module.DomainFactoryRepository()
    await repo.record_tool_usage(
        tool_name="get_templates",
        domain="coal",
        report_type="planning_eia",
        args_summary={"canonical_chapter_key": "地表沉陷"},
        result_count=3,
        source="graph",
    )
    assert len(session.added) == 1
    row = session.added[0]
    assert row.tool_name == "get_templates"
    assert row.domain == "coal"
    assert row.report_type == "planning_eia"
    assert row.result_count == 3
    assert row.source == "graph"
    assert row.args_summary == {"canonical_chapter_key": "地表沉陷"}


async def test_record_tool_usage_defaults(monkeypatch):
    """缺省参数落库为 0 / {}，不抛错。"""
    session = _FakeSession()
    module = _fake_pg(monkeypatch, session)
    repo = module.DomainFactoryRepository()
    await repo.record_tool_usage(tool_name="list_report_types")
    row = session.added[0]
    assert row.result_count == 0
    assert row.args_summary == {}
    assert row.source is None


async def test_track_usage_failure_does_not_propagate(monkeypatch):
    """fire-and-forget 铁律：record_tool_usage 抛错也不外溢到工具调用方。"""

    async def _boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(tools_mod.DomainFactoryRepository, "record_tool_usage", _boom)
    tools_mod._track_usage("get_templates", domain="coal", result_count=1)
    await asyncio.gather(*tools_mod._tracking_tasks)
    assert not tools_mod._tracking_tasks
