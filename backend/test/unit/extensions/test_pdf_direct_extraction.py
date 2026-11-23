"""原文 PDF 直连抽取原型的纯函数测试。"""

from __future__ import annotations

from pisuan.extensions.regulation_library.pdf_direct_extraction import (
    DirectTableCandidate,
    extract_clause_candidates,
    extract_table_candidates,
    merge_direct_table_candidates,
    score_pdf_page,
    select_candidate_pages,
)
from pisuan.services.task_registry import get_task_definition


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
    definition = get_task_definition("regulation_pdf_direct_extract")
    assert definition.module == "pisuan.extensions.regulation_library.pdf_direct_worker"
    assert definition.function == "run_pdf_direct_extract"
    assert definition.failure_function == "fail_pdf_direct_extract"
    assert definition.cancel_function == "cancel_pdf_direct_extract"
