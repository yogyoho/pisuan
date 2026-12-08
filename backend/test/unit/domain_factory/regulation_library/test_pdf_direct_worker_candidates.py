"""原文直连 worker 的表格角色与指标候选测试。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import pisuan.modules.domain_factory.regulation_library.pdf_direct_worker as worker
from pisuan.modules.domain_factory.jobs import TaskHookOutcome
from pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction import DirectExtractReport, DirectTableCandidate


@pytest.mark.asyncio
async def test_worker_classifies_review_pending_table_and_extracts_limit_rows():
    report = DirectExtractReport(
        file_id="file-1",
        engine_id="deepseek_ocr",
        kb_id="kb-1",
        doc_code="GB 12356-2026",
        filename="test.pdf",
        pdf_pages=1,
        text_layer=True,
        candidate_pages=[1],
        page_scores=[],
        tables=[
            DirectTableCandidate(
                page_number=1,
                page_numbers=[1],
                unit_no="表1",
                title="第一类污染物限值",
                table_role="review_pending",
                table_html="<table><tr><td>COD</td><td>20</td></tr></table>",
                markdown_chars=100,
                table_rows=1,
                source_text="",
                indicators=[],
                continuation=False,
            )
        ],
        clauses=[],
        started_at=0.0,
        finished_at=0.0,
        errors=[],
    )

    class FakeClassifier:
        async def classify(self, *args, **kwargs):
            return "limit"

    async def fake_extract_indicators(doc_code, unit_no, table_content):
        assert doc_code == "GB 12356-2026"
        assert unit_no == "表1"
        assert "COD" in table_content
        return [{"pollutant": "COD", "metric": "最高允许浓度", "limit_value": 20.0}]

    worker.TableRoleClassifier = lambda: FakeClassifier()
    worker.extract_indicators = fake_extract_indicators

    await worker._classify_and_extract_indicator_candidates(report, doc_code="GB 12356-2026")

    assert report.tables[0].table_role == "limit"
    assert report.tables[0].indicators[0]["pollutant"] == "COD"
    assert report.errors == []


@pytest.mark.asyncio
async def test_failure_hook_routes_cancelled_job_to_cancel_convergence(monkeypatch):
    """上游 0.8 的取消路径复用失败钩子：作业记录带取消标记时必须走取消收敛。"""
    task = SimpleNamespace(id="task-1", payload={"job_id": "job-1"}, cancel_requested=1)
    seen = []

    async def fake_cancel(session, record):
        seen.append(record)
        return TaskHookOutcome(status="cancelled", message="原文直连抽取已取消")

    monkeypatch.setattr(worker, "cancel_pdf_direct_extract", fake_cancel)
    out = await worker.fail_pdf_direct_extract(object(), task, "任务已取消")
    assert seen == [task]
    assert out.status == "cancelled"
