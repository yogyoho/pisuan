"""Standard governance transitional bridge contract tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pisuan.modules.domain_factory.regulation_library import standard_governance_service as service

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


@pytest.fixture(autouse=True)
def _empty_database(monkeypatch):
    """快照里两处读库的调用（canonical registry、直连候选计数）返回空库结果。

    0.7 线这些单测跑在一个空的测试库上；上游 0.8 的单测不假设有数据库。
    """

    async def no_candidates():
        return {}

    async def registry_not_imported():
        return {
            "status": "not_imported",
            "active_standard_count": 0,
            "active_limit_table_count": 0,
            "latest_batch": None,
            "domain_counts": {},
            "items_by_code": {},
        }

    monkeypatch.setattr(service, "_fetch_direct_candidate_counts", no_candidates)
    monkeypatch.setattr(service, "get_canonical_registry_state", registry_not_imported)


def _write_registry(path: Path) -> None:
    document = {
        "version": "test",
        "generated": "2026-11-20",
        "standards": [
            {
                "code": "GB 123-2025",
                "title": "Registry Standard",
                "role": "quality",
                "tier": "framework",
                "needs_verification": False,
                "verified": True,
                "origin": "unit_test",
            }
        ],
        "limit_tables": {
            "registry_limits": {
                "desc": "Registry limits",
                "code_ref": "GB 123-2025",
                "needs_verification": False,
                "verified": True,
                "rows": [{"pollutant": "seed"}],
            }
        },
    }
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


def _indicator(
    row_id: str,
    doc_code: str,
    source: str,
    verified_at: datetime | None = None,
    pollutant: str = "COD",
    review_state: str = "active",
    conflict_state: str = "none",
    discarded_at: datetime | None = None,
) -> dict:
    return {
        "id": row_id,
        "doc_code": doc_code,
        "doc_name": f"DB standard {doc_code}",
        "unit_no": "表1",
        "chunk_id": f"chunk-{row_id}",
        "pollutant": pollutant,
        "metric": "最高允许浓度",
        "limit_value": 100,
        "unit": "mg/L",
        "condition": "现有企业",
        "category": "一级",
        "period": "全时段",
        "verified_at": verified_at,
        "verified_by": "tester" if verified_at else None,
        "source": source,
        "table_key": None,
        "review_state": review_state,
        "conflict_state": conflict_state,
        "discarded_at": discarded_at,
        "discarded_by": "tester" if discarded_at else None,
    }


async def test_snapshot_joins_registry_and_db_rows_with_domain_and_layer(tmp_path: Path):
    registry_path = tmp_path / "standards_index.json"
    _write_registry(registry_path)
    verified_time = datetime(2026, 11, 20, tzinfo=UTC)
    rows = [
        _indicator("enrich-1", "GB 123-2025", "enrich"),
        _indicator("expert-1", "GB123-2025", "expert", verified_time),
        _indicator("general-1", "DB 9001-2025", "enrich", pollutant="SS"),
    ]

    snapshot = await service.get_standard_governance_snapshot(
        registry_path=registry_path,
        indicator_rows=rows,
    )

    assert snapshot["summary"]["standards"] == 2
    assert snapshot["summary"]["indicators"] == 3
    assert snapshot["summary"]["registered"] == 1
    assert snapshot["summary"]["unregistered"] == 1
    assert snapshot["summary"]["layer_counts"] == {
        "authority": 1,
        "reviewed": 0,
        "candidate": 2,
        "conflict": 0,
        "discarded": 0,
    }

    linked = snapshot["standards"][0]
    assert linked["doc_code"] == "GB 123-2025"
    assert linked["registry_status"] == "registered"
    assert linked["domain"] == "eia"
    assert linked["registry"]["tier"] == "framework"
    assert linked["limit_tables"][0]["key"] == "registry_limits"
    assert linked["indicator_summary"] == {
        "total": 2,
        "authority": 1,
        "reviewed": 0,
        "candidate": 1,
        "conflict": 0,
        "discarded": 0,
    }
    assert [row["layer"] for row in linked["indicators"]] == ["authority", "candidate"]
    assert linked["indicators"][0]["limit_value"] == 100.0
    assert linked["indicators"][0]["provenance"]["chunk_id"] == "chunk-expert-1"

    general = snapshot["standards"][1]
    assert general["doc_code"] == "DB 9001-2025"
    assert general["registry_status"] == "unregistered"
    assert general["domain"] == "general"
    assert general["indicators"][0]["layer"] == "candidate"


async def test_snapshot_projects_row_governance_layers(tmp_path: Path):
    registry_path = tmp_path / "standards_index.json"
    _write_registry(registry_path)
    rows = [
        _indicator("candidate-1", "GB 123-2025", "enrich"),
        _indicator("reviewed-1", "GB 123-2025", "enrich", datetime(2026, 11, 20, tzinfo=UTC)),
        _indicator(
            "conflict-1",
            "GB 123-2025",
            "enrich",
            conflict_state="unresolved",
        ),
        _indicator(
            "discarded-1",
            "GB 123-2025",
            "enrich",
            review_state="discarded",
            discarded_at=datetime(2026, 11, 20, tzinfo=UTC),
        ),
    ]

    snapshot = await service.get_standard_governance_snapshot(
        registry_path=registry_path,
        indicator_rows=rows,
    )

    rows_by_id = {row["id"]: row for row in snapshot["standards"][0]["indicators"]}
    assert rows_by_id["candidate-1"]["layer"] == "candidate"
    assert rows_by_id["conflict-1"]["layer"] == "conflict"
    assert rows_by_id["conflict-1"]["conflict_state"] == "unresolved"
    assert rows_by_id["reviewed-1"]["layer"] == "reviewed"
    assert rows_by_id["discarded-1"]["layer"] == "discarded"
    assert rows_by_id["discarded-1"]["review_state"] == "discarded"
    assert rows_by_id["discarded-1"]["discarded_by"] == "tester"


@pytest.mark.parametrize(
    ("kwargs", "expected_codes", "expected_indicators"),
    [
        ({"domain": "eia"}, ["GB 123-2025"], 2),
        ({"domain": "general"}, ["DB 9001-2025"], 1),
        ({"layer": "authority"}, ["GB 123-2025"], 1),
        ({"source": "expert"}, ["GB 123-2025"], 1),
        ({"source": "registry"}, ["GB 123-2025"], 2),
        ({"keyword": "9001"}, ["DB 9001-2025"], 1),
    ],
)
async def test_snapshot_filters_apply_to_unified_contract(
    tmp_path: Path,
    kwargs: dict,
    expected_codes: list[str],
    expected_indicators: int,
):
    registry_path = tmp_path / "standards_index.json"
    _write_registry(registry_path)
    rows = [
        _indicator("enrich-1", "GB 123-2025", "enrich"),
        _indicator("expert-1", "GB123-2025", "expert", datetime(2026, 11, 20, tzinfo=UTC)),
        _indicator("general-1", "DB 9001-2025", "enrich", pollutant="SS"),
    ]

    snapshot = await service.get_standard_governance_snapshot(
        registry_path=registry_path,
        indicator_rows=rows,
        **kwargs,
    )

    assert [item["doc_code"] for item in snapshot["standards"]] == expected_codes
    assert snapshot["summary"]["indicators"] == expected_indicators


async def test_snapshot_includes_canonical_registry_contract(tmp_path: Path):
    registry_path = tmp_path / "standards_index.json"
    _write_registry(registry_path)
    rows = [
        _indicator("enrich-1", "GB 123-2025", "enrich"),
        _indicator("general-1", "DB 9001-2025", "enrich", pollutant="SS"),
    ]
    canonical_state = {
        "status": "imported",
        "active_standard_count": 1,
        "active_limit_table_count": 1,
        "latest_batch": {
            "batch_id": "canonical-batch-1",
            "source_checksum": "a" * 64,
            "imported_at": "2026-11-21T00:00:00+00:00",
        },
        "items_by_code": {
            service._code_key("GB 123-2025"): {
                "doc_code": "GB 123-2025",
                "source_batch_id": "canonical-batch-1",
                "source_checksum": "a" * 64,
            }
        },
    }

    snapshot = await service.get_standard_governance_snapshot(
        registry_path=registry_path,
        indicator_rows=rows,
        canonical_state=canonical_state,
    )

    assert snapshot["contracts"]["canonical_registry"]["status"] == "imported"
    assert snapshot["contracts"]["canonical_registry"]["active_standard_count"] == 1
    linked = snapshot["standards"][0]
    assert linked["canonical_status"] == "registered"
    assert linked["canonical"]["source_batch_id"] == "canonical-batch-1"
    general = snapshot["standards"][1]
    assert general["canonical_status"] == "missing"
