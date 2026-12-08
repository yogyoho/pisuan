"""A2 单表失败继续：终态收敛与页级隔离测试。"""

from __future__ import annotations

import pytest

import pisuan.modules.domain_factory.regulation_library.pdf_direct_worker as worker
from pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction import (
    DirectClauseCandidate,
    DirectExtractReport,
    DirectTableCandidate,
)


def _report(errors: list[str], tables: int = 0, clauses: int = 0) -> DirectExtractReport:
    return DirectExtractReport(
        file_id="file-1",
        engine_id="deepseek_ocr",
        kb_id="kb-1",
        doc_code="GB X-2026",
        filename="test.pdf",
        pdf_pages=3,
        text_layer=True,
        candidate_pages=[1, 2, 3],
        page_scores=[],
        tables=[
            DirectTableCandidate(
                page_number=1,
                page_numbers=[1],
                unit_no=f"表{i}",
                title="",
                table_role="limit",
                table_html="<table></table>",
                markdown_chars=10,
                table_rows=1,
                source_text="",
                indicators=[],
                continuation=False,
            )
            for i in range(1, tables + 1)
        ],
        clauses=[
            DirectClauseCandidate(
                clause_no=f"1.0.{i}",
                title="",
                content="c",
                page_number=1,
                requirement_hits=0,
            )
            for i in range(1, clauses + 1)
        ],
        started_at=0.0,
        finished_at=1.0,
        errors=errors,
        failed_pages=[],
    )


def test_terminal_status_success_when_no_errors():
    assert worker._terminal_status_for(_report([])) == ("success", None)


def test_terminal_status_partial_when_errors_with_products():
    status, message = worker._terminal_status_for(_report(["第 2 页候选抽取失败: boom"], tables=1, clauses=2))
    assert status == "partial"
    assert "第 2 页" in message and "boom" in message


def test_terminal_status_failed_when_errors_without_products():
    status, message = worker._terminal_status_for(_report(["第 1 页候选抽取失败: a", "第 2 页候选抽取失败: b"]))
    assert status == "failed"
    assert "a" in message and "b" in message


def test_terminal_status_partial_with_only_clauses():
    """仅有条款产物也算 partial(零表格但非零产物)。"""
    status, _ = worker._terminal_status_for(_report(["第 3 页候选抽取失败: x"], clauses=3))
    assert status == "partial"


@pytest.mark.asyncio
async def test_extract_pdf_file_isolates_per_page_failure(monkeypatch, tmp_path):
    """单页抽取失败只跳过该页并记录 failed_pages/errors,其余页照常产出。"""
    import pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction as ext

    async def fake_download(file_id, *, target_dir, doc_code=None):
        target_dir.mkdir(parents=True, exist_ok=True)
        path = target_dir / "src.pdf"
        path.write_bytes(b"%PDF-1.4 fake")
        return path, "kb-1", "test.pdf", "GB X-2026"

    def fake_inspect(path):
        return 3, True, ["表1 水质指标 COD 20 mg/L", "表2 报废页 COD 20 mg/L", "表3 水质指标 COD 15 mg/L"]

    async def fake_ocr(path, pages, engine_id=None):
        return {p: f"OCR {p}" for p in pages}

    async def fake_resolve_engine(engine_id):
        # 本用例只验证页级失败隔离，不依赖系统设置里的默认引擎
        return engine_id or "rapid_ocr"

    call_log: list[int] = []

    async def fake_table_candidates(page_number, markdown, **kwargs):
        call_log.append(page_number)
        if page_number == 2:
            raise RuntimeError("boom")
        return [
            DirectTableCandidate(
                page_number=page_number,
                page_numbers=[page_number],
                unit_no=f"表{page_number}",
                title="",
                table_role="limit",
                table_html="<table><tr><td>x</td></tr></table>",
                markdown_chars=10,
                table_rows=1,
                source_text="",
                indicators=[],
                continuation=False,
            )
        ]

    async def fake_clause_candidates(page_number, source_text):
        return [
            DirectClauseCandidate(
                clause_no=f"1.0.{page_number}",
                title="",
                content="c",
                page_number=page_number,
                requirement_hits=0,
            )
        ]

    monkeypatch.setattr(ext, "_download_pdf", fake_download)
    monkeypatch.setattr(ext, "_inspect_pdf", fake_inspect)
    monkeypatch.setattr(ext, "_resolve_engine_id", fake_resolve_engine)
    monkeypatch.setattr(ext, "_ocr_pages_with_engine", fake_ocr)
    monkeypatch.setattr(ext, "extract_table_candidates", fake_table_candidates)
    monkeypatch.setattr(ext, "extract_clause_candidates", fake_clause_candidates)

    report = await ext.extract_pdf_file(
        "file-1",
        output_dir=tmp_path,
        max_pages=3,
        doc_code="GB X-2026",
    )

    assert sorted(call_log) == [1, 2, 3]  # 失败页不阻塞其余页
    assert report.failed_pages == [2]
    assert len(report.errors) == 1 and "第 2 页" in report.errors[0]
    assert {t.page_number for t in report.tables} == {1, 3}
    assert {c.page_number for c in report.clauses} == {1, 3}
