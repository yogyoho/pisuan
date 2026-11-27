from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from pisuan.knowledge.base import KBNotFoundError
from pisuan.services.domain_factory_region import domain_factory_file_ids
from pisuan.services.domain_factory_service import DomainFactoryService


def _task(status: str = "COMMITTED", kb_id: str = "kb_test") -> SimpleNamespace:
    return SimpleNamespace(id="task-1", status=status, knowledge_base_id=kb_id, storage_path="")


def _service(task: SimpleNamespace) -> DomainFactoryService:
    service = DomainFactoryService.__new__(DomainFactoryService)
    service.repo = MagicMock()
    service.repo.get_task = AsyncMock(return_value=task)
    service.repo.delete_task = AsyncMock(return_value=True)
    return service


def _patch_kb(monkeypatch, delete_file: AsyncMock) -> SimpleNamespace:
    fake = SimpleNamespace(delete_file=delete_file)
    monkeypatch.setattr("pisuan.knowledge.runtime.knowledge_base", fake)
    return fake


def _patch_graph(monkeypatch, result: dict | None = None, side_effect=None):
    builder = MagicMock()
    builder.delete_document_graph.return_value = result or {"skipped": False}
    if side_effect is not None:
        builder.delete_document_graph.side_effect = side_effect
    monkeypatch.setattr("pisuan.services.graph_builder.GraphBuilder", MagicMock(return_value=builder))
    return builder


async def test_delete_task_cleans_kb_graph_before_postgres(monkeypatch):
    calls: list[tuple[str, str]] = []
    service = _service(_task())

    async def delete_file(kb_id: str, file_id: str) -> None:
        calls.append(("kb", f"{kb_id}:{file_id}"))

    _patch_kb(monkeypatch, AsyncMock(side_effect=delete_file))
    builder = _patch_graph(monkeypatch)
    builder.delete_document_graph.side_effect = lambda doc_id: calls.append(("graph", doc_id)) or {"skipped": False}
    service.repo.delete_task.side_effect = lambda task_id: calls.append(("pg", task_id)) or True

    assert await service.delete_task("task-1") is True

    assert calls == [
        ("kb", f"kb_test:{domain_factory_file_ids('task-1', 'kb_test')[0]}"),
        ("kb", f"kb_test:{domain_factory_file_ids('task-1', 'kb_test')[1]}"),
        ("graph", "doc_task-1"),
        ("pg", "task-1"),
    ]
    builder.close.assert_called_once()


async def test_delete_task_keeps_postgres_row_when_kb_cleanup_fails(monkeypatch):
    service = _service(_task())
    _patch_kb(monkeypatch, AsyncMock(side_effect=RuntimeError("milvus down")))

    with pytest.raises(RuntimeError, match="milvus down"):
        await service.delete_task("task-1")

    service.repo.delete_task.assert_not_awaited()


async def test_delete_task_keeps_postgres_row_when_graph_cleanup_fails(monkeypatch):
    service = _service(_task())
    _patch_kb(monkeypatch, AsyncMock())
    _patch_graph(monkeypatch, result={"error": "neo4j down"})

    with pytest.raises(RuntimeError, match="图谱失败"):
        await service.delete_task("task-1")

    service.repo.delete_task.assert_not_awaited()


@pytest.mark.parametrize("status", ["PARSING", "EXTRACTING", "GENERALIZING", "INGESTING"])
async def test_delete_task_rejects_running_task(monkeypatch, status):
    service = _service(_task(status=status))
    delete_file = AsyncMock()
    _patch_kb(monkeypatch, delete_file)

    with pytest.raises(ValueError, match="任务正在执行中"):
        await service.delete_task("task-1")

    delete_file.assert_not_awaited()
    service.repo.delete_task.assert_not_awaited()


async def test_delete_task_allows_missing_graph_document(monkeypatch):
    service = _service(_task())
    _patch_kb(monkeypatch, AsyncMock())
    _patch_graph(monkeypatch, result={"skipped": True, "reason": "document_not_found"})

    assert await service.delete_task("task-1") is True
    service.repo.delete_task.assert_awaited_once_with("task-1")


async def test_delete_task_treats_missing_neo4j_as_failure(monkeypatch):
    service = _service(_task())
    _patch_kb(monkeypatch, AsyncMock())
    _patch_graph(monkeypatch, result={"skipped": True})

    with pytest.raises(RuntimeError, match="Neo4j 不可用"):
        await service.delete_task("task-1")

    service.repo.delete_task.assert_not_awaited()


async def test_delete_task_skips_kb_when_task_has_no_knowledge_base(monkeypatch):
    service = _service(_task(kb_id=""))
    delete_file = AsyncMock()
    _patch_kb(monkeypatch, delete_file)
    _patch_graph(monkeypatch)

    assert await service.delete_task("task-1") is True

    delete_file.assert_not_awaited()
    service.repo.delete_task.assert_awaited_once_with("task-1")


async def test_delete_task_continues_when_knowledge_base_is_gone(monkeypatch):
    service = _service(_task())
    _patch_kb(monkeypatch, AsyncMock(side_effect=KBNotFoundError("missing")))
    _patch_graph(monkeypatch)

    assert await service.delete_task("task-1") is True
    service.repo.delete_task.assert_awaited_once_with("task-1")
