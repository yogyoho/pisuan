from pisuan.modules.domain_factory.regulation_library.quality_report_service import _summarize_quality


def test_summarize_quality_kpis_and_issues():
    """KPI 取值、未抽取/失败清单与 doc_code 冲突的聚合口径。"""
    files = [
        {"file_id": "f-ok", "filename": "地表水.pdf"},
        {"file_id": "f-failed", "filename": "土壤.pdf"},
        {"file_id": "f-never", "filename": "大气.pdf"},
        {"file_id": "f-dup", "filename": "地表水-副本.pdf"},
    ]
    latest_direct = {
        "f-ok": {"file_id": "f-ok", "job_id": "j1", "doc_code": "GB 3838-2002", "status": "success"},
        "f-failed": {
            "file_id": "f-failed",
            "job_id": "j2",
            "doc_code": "GB 36600-2018",
            "status": "failed",
        },
        # f-dup 与 f-ok 的 doc_code 相同 → 冲突
        "f-dup": {"file_id": "f-dup", "job_id": "j3", "doc_code": "GB 3838-2002", "status": "success"},
    }
    latest_success = {
        "f-ok": {"file_id": "f-ok", "job_id": "j1", "doc_code": "GB 3838-2002"},
        "f-dup": {"file_id": "f-dup", "job_id": "j3", "doc_code": "GB 3838-2002"},
    }
    table_stats = {
        "j1": {"total": 5, "limit": 2},
        "j3": {"total": 3, "limit": 0},
    }
    review_by_job = {
        "j1": {"candidate": 4, "published": 2, "discarded": 1, "stale": 2},
    }
    unclassified = [{"file_id": "f-ok", "doc_code": "GB 3838-2002", "table_role": "other"}]
    stale = [{"file_id": "f-ok", "candidate_id": 7}]

    report = _summarize_quality(
        "kb1",
        files,
        latest_direct,
        latest_success,
        table_stats,
        review_by_job,
        unclassified,
        stale,
    )

    s = report["summary"]
    assert s["documents"] == 4
    assert s["extracted_documents"] == 2  # f-ok + f-dup success；f-failed 不计
    assert s["document_coverage"] == 0.5
    assert s["table_candidates"] == 8 and s["limit_tables"] == 2
    assert s["limit_table_coverage"] == 0.25
    assert s["indicator_candidates"] == 7 and s["published"] == 2
    assert s["verified_ratio"] == round(2 / 7, 4)
    assert s["stale_candidates"] == 2
    assert s["doc_code_conflicts"] == 1

    issues = report["issues"]
    assert [i["file_id"] for i in issues["not_extracted_docs"]] == ["f-never"]
    assert issues["failed_docs"][0]["file_id"] == "f-failed"
    assert issues["doc_code_conflicts"] == [{"doc_code": "GB 3838-2002", "files": ["地表水-副本.pdf", "地表水.pdf"]}]
    assert issues["stale_candidates"][0]["candidate_id"] == 7
    assert issues["unclassified_tables"][0]["table_role"] == "other"


def test_summarize_quality_empty_kb_reports_zero():
    """空库与无任务时各比率为 0 而非异常。"""
    report = _summarize_quality("kb1", [], {}, {}, {}, [], [], [])
    s = report["summary"]
    assert s["documents"] == 0
    assert s["document_coverage"] == 0.0
    assert s["limit_table_coverage"] == 0.0
    assert s["indicator_candidates"] == 0
    assert s["verified_ratio"] == 0.0
    assert report["issues"]["not_extracted_docs"] == []
