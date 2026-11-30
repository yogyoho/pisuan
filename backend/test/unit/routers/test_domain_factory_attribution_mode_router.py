"""知识库归属模式路由：区分请求错误（400）与业务冲突（409）。"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from server.routers import domain_factory_router as mod


class _FakeService:
    def __init__(self, *, result=None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.calls: list[tuple[str, str]] = []

    async def set_kb_attribution_mode(self, kb_id: str, mode: str | None):
        self.calls.append((kb_id, mode or ""))
        if self.error:
            raise self.error
        return self.result


def _client(service: _FakeService) -> TestClient:
    app = FastAPI()
    app.include_router(mod.domain_factory)
    app.dependency_overrides[mod.get_admin_user] = lambda: object()
    return TestClient(app)


def test_mode_conflict_maps_to_409(monkeypatch):
    service = _FakeService(result={"error": "仍有非空归属存量"})
    monkeypatch.setattr(mod, "get_domain_factory_service", lambda: service)

    response = _client(service).put("/domain-factory/kb-attributions/kb-test/mode", json={"mode": "shared"})

    assert response.status_code == 409
    assert response.json()["detail"] == "仍有非空归属存量"
    assert service.calls == [("kb-test", "shared")]


def test_invalid_mode_maps_to_400(monkeypatch):
    service = _FakeService(error=ValueError("mode 非法: bad"))
    monkeypatch.setattr(mod, "get_domain_factory_service", lambda: service)

    response = _client(service).put("/domain-factory/kb-attributions/kb-test/mode", json={"mode": "bad"})

    assert response.status_code == 400
    assert response.json()["detail"] == "mode 非法: bad"


def test_mode_success_returns_updated(monkeypatch):
    service = _FakeService(result={"kb_id": "kb-test", "mode": "shared", "updated": True})
    monkeypatch.setattr(mod, "get_domain_factory_service", lambda: service)

    response = _client(service).put("/domain-factory/kb-attributions/kb-test/mode", json={"mode": "shared"})

    assert response.status_code == 200
    assert response.json() == {"kb_id": "kb-test", "mode": "shared", "updated": True}
