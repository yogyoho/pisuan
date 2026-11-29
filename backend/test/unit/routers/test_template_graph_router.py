"""模板图谱路由的参数装配、错误映射与 admin 依赖契约。"""

from __future__ import annotations

import inspect

import pytest
from fastapi import HTTPException

from server.routers import domain_factory_router
from server.utils.auth_middleware import get_admin_user


class _FakeGraphQueryService:
    calls: list[dict] = []

    async def get_template_graph(self, *args, **kwargs):
        self.calls.append({"args": args, "kwargs": kwargs})
        return {"nodes": [], "edges": [], "stats": {}, "truncated": False}

    def close(self) -> None:
        pass


class _RejectingGraphQueryService(_FakeGraphQueryService):
    async def get_template_graph(self, *args, **kwargs):
        raise ValueError("不支持的 scope: bad")


async def test_template_graph_route_passes_filters_and_closes(monkeypatch):
    _FakeGraphQueryService.calls = []
    monkeypatch.setattr(
        "pisuan.services.graph_query_service.GraphQueryService",
        _FakeGraphQueryService,
    )

    result = await domain_factory_router.get_template_graph(
        report_type="eia_report",
        scope="corpus",
        attribution="attr-1",
        kb_id="kb-1",
        max_nodes=120,
        node_types="chapter,role",
        search="承载力",
        focus_id="",
        focus_depth=2,
        quality_issues=True,
        current_user=None,
    )

    assert result["nodes"] == []
    assert _FakeGraphQueryService.calls == [
        {
            "args": (domain_factory_router.GENERAL_DOMAIN_CODE, "eia_report"),
            "kwargs": {
                "scope": "corpus",
                "attribution": "attr-1",
                "kb_id": "kb-1",
                "max_nodes": 120,
                "node_types": "chapter,role",
                "search": "承载力",
                "focus_id": "",
                "focus_depth": 2,
                "quality_issues": True,
            },
        }
    ]


async def test_template_graph_route_maps_value_error_to_400(monkeypatch):
    monkeypatch.setattr(
        "pisuan.services.graph_query_service.GraphQueryService",
        _RejectingGraphQueryService,
    )

    with pytest.raises(HTTPException) as exc_info:
        await domain_factory_router.get_template_graph(current_user=None)

    assert exc_info.value.status_code == 400
    assert "scope" in exc_info.value.detail


def test_template_graph_route_requires_admin_dependency():
    parameter = inspect.signature(domain_factory_router.get_template_graph).parameters["current_user"]
    assert parameter.default.dependency is get_admin_user
