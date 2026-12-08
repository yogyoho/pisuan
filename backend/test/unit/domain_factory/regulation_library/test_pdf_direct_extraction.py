"""原文 PDF 直连抽取原型的纯函数测试。"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pypdf
from PIL import Image

from pisuan.modules.background_jobs.registry import get_job_definition
from pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction import (
    DirectTableCandidate,
    extract_clause_candidates,
    extract_table_candidates,
    merge_direct_table_candidates,
    score_pdf_page,
    select_candidate_pages,
)


def test_score_pdf_page_prioritizes_limit_tables():
    page = """
    表1 水质指标及限值
    序号 项目 III类 mg/L
    1 COD 20 mg/L
    2 氨氮 1.0 mg/L
    最高允许排放浓度
    """
    score = score_pdf_page(page)
    assert score["table_titles"] == ["表1"]
    assert score["unit_hits"] >= 2
    assert score["score"] > 0


def test_select_candidate_pages_keeps_only_positive_scores():
    pages = ["普通文字页", "表1 COD 20 mg/L 氨氮 1.0 mg/L", "目录", "表2 项目 限值 mg/L"]
    selected, evidence = select_candidate_pages(pages, max_pages=1)
    assert selected == [2]
    assert evidence[0]["page_number"] == 2
    assert evidence[0]["table_titles"] == ["表1"]


async def test_extract_table_candidates_reads_markdown_table_and_defaults_to_review():
    markdown = """表1 水质指标及限值

| 项目 | III类 | 单位 |
| --- | --- | --- |
| COD | 20 | mg/L |
| 氨氮 | 1.0 | mg/L |
"""
    candidates = await extract_table_candidates(5, markdown)
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.page_number == 5
    assert candidate.table_role == "limit"
    assert candidate.table_rows == 2
    assert "<table" in candidate.table_html.lower()


async def test_extract_table_candidates_fuses_titles_and_continuation_flags():
    markdown = """续表

<table><tr><td>项目</td><td>限值</td></tr><tr><td>COD</td><td>20</td></tr></table>

#### 表4 分析方法

<table><tr><td>项目</td><td>方法</td></tr><tr><td>COD</td><td>重铬酸盐法</td></tr></table>
"""
    candidates = await extract_table_candidates(7, markdown)
    assert [item.continuation for item in candidates] == [True, False]
    assert candidates[0].unit_no == "表?（续）"
    assert candidates[1].unit_no == "表4"
    assert candidates[1].title == "分析方法"


async def test_merge_direct_table_candidates_appends_continuation_rows():
    base = DirectTableCandidate(
        page_number=7,
        page_numbers=[7],
        unit_no="表4",
        title="分析方法",
        table_role="method",
        table_html="<table><tr><td>项目</td><td>方法</td></tr><tr><td>COD</td><td>重铬酸盐法</td></tr></table>",
        markdown_chars=100,
        table_rows=1,
        source_text="",
        indicators=[],
        continuation=False,
    )
    continuation = DirectTableCandidate(
        page_number=8,
        page_numbers=[8],
        unit_no="表4（续）",
        title="",
        table_role="review_pending",
        table_html="<table><tr><td>项目</td><td>方法</td></tr><tr><td>氨氮</td><td>纳氏试剂法</td></tr></table>",
        markdown_chars=100,
        table_rows=1,
        source_text="续表",
        indicators=[],
        continuation=True,
    )
    merged = merge_direct_table_candidates([base, continuation])
    assert len(merged) == 1
    assert merged[0].page_numbers == [7, 8]
    assert merged[0].table_rows == 2
    assert "氨氮" in merged[0].table_html


async def test_extract_clause_candidates_keeps_numbered_requirements():
    markdown = """## 5 贮存场技术要求

5.2 I类场技术要求

5.2.1当天然基础层不能满足防渗要求时，应采用改性压实粘土类衬层。

a）人工合成材料厚度应不小于1.5mm。

5.2.2基础层表面与地下水距离应保持1.5m以上。
"""
    clauses = await extract_clause_candidates(8, markdown)
    assert [item.clause_no for item in clauses] == ["5.2", "5.2.1", "5.2.2"]
    assert "应采用改性压实粘土类衬层" in clauses[1].content
    assert "人工合成材料厚度" in clauses[1].content
    assert clauses[1].requirement_hits >= 1


def test_pdf_direct_extract_task_is_registered():
    definition = get_job_definition("regulation_pdf_direct_extract")
    assert definition.module == "pisuan.modules.domain_factory.regulation_library.pdf_direct_worker"
    assert definition.function == "run_pdf_direct_extract"
    # 上游 0.8 没有独立的取消钩子：取消路径复用失败钩子（见 test_pdf_direct_worker_candidates.py）
    assert definition.failure_function == "fail_pdf_direct_extract"


async def test_resolve_engine_id_uses_system_default_ocr_engine(monkeypatch):
    """直连抽取不得硬编码引擎：未指定时须读「系统设置 - OCR 配置」的默认值。"""
    import pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction as ext

    class _FakeOptions:
        async def get(self, db=None):
            return {"default_ocr_engine": "rapid_ocr"}

    # _resolve_engine_id 在函数内 from ... import，故替换模块属性即可生效
    monkeypatch.setattr("pisuan.modules.system.options.system_options", _FakeOptions())
    assert await ext._resolve_engine_id(None) == "rapid_ocr"
    # 显式指定时以调用方为准，便于排障与重跑指定引擎
    assert await ext._resolve_engine_id("paddleocr_pp_structure_v3") == "paddleocr_pp_structure_v3"


async def test_resolve_engine_id_rejects_unknown_engine(monkeypatch):
    import pytest

    import pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction as ext

    class _FakeOptions:
        async def get(self, db=None):
            return {"default_ocr_engine": "rapid_ocr"}

    monkeypatch.setattr("pisuan.modules.system.options.system_options", _FakeOptions())
    with pytest.raises(ValueError, match="不支持的 OCR 引擎"):
        await ext._resolve_engine_id("no_such_engine")


def _write_blank_pdf(path, pages):
    writer = pypdf.PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=72, height=72)
    with path.open("wb") as handle:
        writer.write(handle)


def _fake_document_parse(calls):
    """替换上游解析层的 parse：记录输入并产出 document.md。"""

    async def parse(source, output_dir, options):  # 上游解析层的 parse 是 async
        Path(output_dir).mkdir()
        image = Image.open(source)
        calls.append({"suffix": Path(source).suffix, "size": image.size, "engine": options.ocr_engine, "name": Path(output_dir).name})
        markdown_path = Path(output_dir) / "document.md"
        markdown_path.write_text(f"markdown {Path(output_dir).name}", encoding="utf-8")
        return SimpleNamespace(markdown_path=markdown_path)

    return parse


async def test_page_image_goes_through_document_parse_layer(monkeypatch, tmp_path):
    """单张页图经上游解析层入口取 Markdown：页图存成 PNG，返回 document.md 的内容。

    0.7 线直接调用解析器的单图方法；上游 0.8 的引擎契约只有文件级的 process_file。
    """
    import pisuan.infrastructure.document_parsing.parser as parser_mod
    import pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction as ext

    calls = []
    monkeypatch.setattr(parser_mod, "parse", _fake_document_parse(calls))
    bitmap = Image.new("RGB", (8, 8), "white")
    output_dir = tmp_path / "page-1"

    markdown = await ext._ocr_page_image(bitmap, options=SimpleNamespace(ocr_engine="rapid_ocr"), output_dir=output_dir)

    assert markdown == "markdown page-1"
    assert calls == [{"suffix": ".png", "size": (8, 8), "engine": "rapid_ocr", "name": "page-1"}]
    assert (tmp_path / "page-1.png").is_file()
    assert (output_dir / "document.md").is_file()


async def test_page_ocr_only_renders_requested_pages_and_resolves_options_once(monkeypatch, tmp_path):
    """只对候选页做 OCR：每页一张 2 倍缩放的页图交给解析层，引擎配置只解析一次。"""
    import pisuan.infrastructure.document_parsing.parser as parser_mod
    import pisuan.modules.documents.service as documents_service
    import pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction as ext

    pdf_path = tmp_path / "source.pdf"
    _write_blank_pdf(pdf_path, 3)
    resolved = []

    async def fake_resolve_options(params=None, db=None):
        resolved.append(params)
        return SimpleNamespace(ocr_engine="deepseek_ocr")

    monkeypatch.setattr(documents_service, "resolve_parse_options", fake_resolve_options)
    monkeypatch.setattr(ext, "_resolve_engine_id", AsyncMock(return_value="deepseek_ocr"))
    calls = []
    monkeypatch.setattr(parser_mod, "parse", _fake_document_parse(calls))

    result = await ext._ocr_pages_with_engine(pdf_path, [3, 1], engine_id="deepseek_ocr")

    assert result == {3: "markdown page-3", 1: "markdown page-1"}
    # 72pt 的页按 2 倍缩放渲染 → 144px
    assert [call["size"] for call in calls] == [(144, 144), (144, 144)]
    assert [call["engine"] for call in calls] == ["deepseek_ocr", "deepseek_ocr"]
    assert resolved == [{"ocr_engine": "deepseek_ocr"}]


async def test_prescan_runs_rapid_ocr_on_every_page(monkeypatch, tmp_path):
    """没有文本层的扫描件：RapidOCR 逐页预筛，页数与 PDF 一致。"""
    import pisuan.infrastructure.document_parsing.parser as parser_mod
    import pisuan.modules.documents.service as documents_service
    import pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction as ext

    pdf_path = tmp_path / "scanned.pdf"
    _write_blank_pdf(pdf_path, 4)
    monkeypatch.setattr(documents_service, "resolve_parse_options", AsyncMock(return_value=SimpleNamespace(ocr_engine="rapid_ocr")))
    calls = []
    monkeypatch.setattr(parser_mod, "parse", _fake_document_parse(calls))

    pages = await ext._scan_pages_with_rapid_ocr(pdf_path)

    assert pages == [f"markdown page-{index}" for index in range(1, 5)]
    assert {call["engine"] for call in calls} == {"rapid_ocr"}
