from types import SimpleNamespace

from pisuan.extensions.regulation_library.enrichment_service import (
    _build_regulation_document_items,
    _suggest_doc_code,
)


def test_suggest_doc_code_prefers_tag_then_filename():
    assert _suggest_doc_code("GB 3838-2002.pdf", []) == "GB3838-2002"
    assert _suggest_doc_code("标准.pdf", ["GB/T 14848-2017"]) == "GB/T 14848-2017"
    assert _suggest_doc_code("没有编号.pdf", []) == ""


def _file(file_id: str, filename: str, status: str = "indexed", chunk_count: int = 2):
    return SimpleNamespace(
        file_id=file_id,
        kb_id="kb_reg",
        filename=filename,
        status=status,
        chunk_count=chunk_count,
        file_size=100,
        updated_at=None,
        is_folder=False,
    )


def _chunk(file_id: str, tags: dict):
    return SimpleNamespace(file_id=file_id, tags=tags)


def test_document_items_align_direct_pipeline_metrics():
    """列表行产物计数只来自最新成功直连任务；旧 enrich chunk 标签不再提供计数。"""
    files = [
        _file("file-extracted", "地表水环境质量标准 GB 3838-2002.pdf"),
        _file("file-partial", "地下水质量标准 GBT 14848-2017.pdf"),
        _file("file-never", "没有抽取过的文档.pdf"),
    ]
    chunks = [
        # 旧 enrich 管线的 chunk 标签：仍提示标准号，但不得泄漏进产物计数
        _chunk("file-extracted", {"doc_code": "GB 3838-2002", "unit_no": "1", "unit_type": "clause"}),
        _chunk(
            "file-extracted",
            {"doc_code": "GB 3838-2002", "unit_no": "表1", "unit_type": "table", "table_role": "limit"},
        ),
        _chunk("file-never", {"content_only": True}),
    ]
    direct_metrics = {
        "file-extracted": {
            "file_id": "file-extracted",
            "job_id": "job-success",
            "total_pages": 4,
            "total_tables": 1,
            "total_clauses": 49,
        },
        "file-partial": {
            "file_id": "file-partial",
            "job_id": "job-partial",
            "total_pages": 2,
            "total_tables": 0,
            "total_clauses": 3,
        },
    }
    review_by_job = {
        "job-success": {"candidate": 3, "published": 1, "discarded": 1},
    }

    items = _build_regulation_document_items(files, chunks, direct_metrics, review_by_job)
    by_id = {item["file_id"]: item for item in items}

    extracted = by_id["file-extracted"]
    assert extracted["doc_codes"] == ["GB 3838-2002"]
    assert extracted["metrics"] == {"pages": 4, "tables": 1, "indicators": 5, "clauses": 49}
    assert extracted["indicator_review"] == {"candidate": 3, "published": 1, "discarded": 1}

    partial = by_id["file-partial"]
    assert partial["metrics"] == {"pages": 2, "tables": 0, "indicators": 0, "clauses": 3}
    assert partial["indicator_review"] == {"candidate": 0, "published": 0, "discarded": 0}

    never = by_id["file-never"]
    assert never["doc_codes"] == []
    assert never["metrics"] == {"pages": 0, "tables": 0, "indicators": 0, "clauses": 0}
    assert never["indicator_review"] == {"candidate": 0, "published": 0, "discarded": 0}

    # 旧 enrich 口径字段必须从列表载荷移除，防止两套数据源混读
    for legacy_key in ("unit_count", "table_count", "table_roles", "indicators", "process_status"):
        assert legacy_key not in extracted
