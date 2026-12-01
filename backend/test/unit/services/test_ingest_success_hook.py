"""入库任务成功钩子：把 return {"error"} 的业务失败还原成 durable 层的 failed 终态。

回归背景：`_commit_pipeline_async` 的失败分支是 `return {"error": ...}` 而非抛异常，
durable 层只认异常，于是 2026-12-01 本地三个文件的入库失败被写成
`success / 任务已完成`，而文件表里是 `error_indexing`，两套状态互相矛盾。
"""

from types import SimpleNamespace

import pytest

from pisuan.services.domain_factory_service import finish_domain_factory_ingest


def _record(task_id="t1"):
    return SimpleNamespace(payload={"task_id": task_id})


@pytest.mark.asyncio
async def test_result_error_becomes_failed_outcome():
    outcome = await finish_domain_factory_ingest(
        None,
        _record(),
        {"error": "知识库入库失败: Client error '402 Payment Required'"},
    )

    assert outcome is not None
    assert outcome.status == "failed"
    assert "402" in outcome.message


@pytest.mark.asyncio
async def test_committed_result_stays_success():
    outcome = await finish_domain_factory_ingest(
        None,
        _record(),
        {"status": "COMMITTED", "knowledge_base_id": "kb1", "kb_ingested": True},
    )

    assert outcome is not None
    assert outcome.status == "success"
    assert "已入库" in outcome.message


@pytest.mark.asyncio
async def test_commit_partial_reports_warning_count():
    outcome = await finish_domain_factory_ingest(
        None,
        _record(),
        {"status": "COMMIT_PARTIAL", "partial_errors": ["outline 生成失败"]},
    )

    assert outcome is not None
    assert outcome.status == "success"
    assert "1 项告警" in outcome.message


@pytest.mark.asyncio
async def test_waiting_review_is_not_reported_as_success():
    """未指定目标知识库时 handler 不落 COMMIT_FAILED，任务中心也不能说成功。"""
    outcome = await finish_domain_factory_ingest(
        None,
        _record(),
        {"status": "WAITING_REVIEW", "error": "未指定目标知识库", "message": "提交中止"},
    )

    assert outcome is not None
    assert outcome.status == "failed"


@pytest.mark.asyncio
async def test_non_dict_result_leaves_terminal_status_untouched():
    assert await finish_domain_factory_ingest(None, _record(), None) is None
