"""Canonical standard registry import tests against real PostgreSQL."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import text

from pisuan.services.standard_registry_service import (
    get_canonical_registry_summary,
    import_reference_registry,
)
from pisuan.storage.postgres.manager import pg_manager

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _write_registry(path: Path, *, version: str, title_suffix: str = "") -> None:
    document = {
        "version": version,
        "generated": "2026-11-21",
        "standards": [
            {
                "code": "GB 123-2025",
                "title": f"Registry Standard{title_suffix}",
                "role": "quality",
                "chapters": "all",
                "tier": "framework",
                "needs_verification": False,
                "verified": True,
                "origin": "unit_test",
            },
            {
                "code": "DB 9001-2025",
                "title": "General Registry Standard",
                "role": "general",
                "chapters": "all",
                "tier": "framework",
                "needs_verification": True,
                "verified": False,
                "origin": "unit_test",
            },
        ],
        "limit_tables": {
            "registry_limits": {
                "desc": "Registry limits",
                "code_ref": "GB 123-2025",
                "needs_verification": False,
                "verified": True,
                "rows": [{"pollutant": "COD", "limit_value": 100}],
            }
        },
    }
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


async def _cleanup_batches(batch_ids: list[str]) -> None:
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text("DELETE FROM standard_registry_items WHERE source_batch_id = ANY(:ids)"),
            {"ids": batch_ids},
        )
        await session.execute(
            text("DELETE FROM standard_registry_limit_tables WHERE source_batch_id = ANY(:ids)"),
            {"ids": batch_ids},
        )
        await session.execute(
            text("DELETE FROM standard_registry_batches WHERE batch_id = ANY(:ids)"),
            {"ids": batch_ids},
        )
        await session.commit()


async def test_reference_import_creates_canonical_rows_and_is_idempotent(tmp_path: Path):
    registry_path = tmp_path / "standards_index.json"
    _write_registry(registry_path, version="test-v1")

    first = await import_reference_registry(registry_path=registry_path, operator="registry-test")
    assert first["imported"] is True
    assert first["standard_count"] == 2
    assert first["limit_table_count"] == 1

    second = await import_reference_registry(registry_path=registry_path, operator="registry-test")
    assert second["imported"] is False
    assert second["batch_id"] == first["batch_id"]

    summary = await get_canonical_registry_summary()
    assert summary["active_standard_count"] >= 2
    assert summary["active_limit_table_count"] >= 1
    assert summary["latest_batch"]["batch_id"] == first["batch_id"]
    assert summary["latest_batch"]["source_checksum"]

    async with pg_manager.get_async_session_context() as session:
        item = (
            await session.execute(
                text("SELECT * FROM standard_registry_items WHERE doc_code = 'GB 123-2025'")
            )
        ).mappings().one()
        assert item["source_batch_id"] == first["batch_id"]
        assert item["domain"] == "eia"
        table = (
            await session.execute(
                text("SELECT * FROM standard_registry_limit_tables WHERE table_key = 'registry_limits'")
            )
        ).mappings().one()
        assert table["doc_code"] == "GB 123-2025"
        assert table["seed_rows"][0]["pollutant"] == "COD"

    await _cleanup_batches([first["batch_id"], second["batch_id"]])


async def test_changed_reference_import_creates_new_batch_and_updates_current_rows(tmp_path: Path):
    registry_path = tmp_path / "standards_index.json"
    _write_registry(registry_path, version="test-v1")
    first = await import_reference_registry(registry_path=registry_path, operator="registry-test")

    _write_registry(registry_path, version="test-v2", title_suffix=" v2")
    second = await import_reference_registry(registry_path=registry_path, operator="registry-test")
    assert second["imported"] is True
    assert second["batch_id"] != first["batch_id"]

    async with pg_manager.get_async_session_context() as session:
        item = (
            await session.execute(
                text("SELECT source_batch_id, title FROM standard_registry_items WHERE doc_code = 'GB 123-2025'")
            )
        ).mappings().one()
        assert item["source_batch_id"] == second["batch_id"]
        assert item["title"] == "Registry Standard v2"

    await _cleanup_batches([first["batch_id"], second["batch_id"]])


async def test_duplicate_normalized_doc_codes_fail_before_import(tmp_path: Path):
    registry_path = tmp_path / "standards_index.json"
    document = {
        "version": "duplicate",
        "standards": [
            {"code": "GB 123-2025", "title": "A"},
            {"code": "GB123-2025", "title": "B"},
        ],
        "limit_tables": {},
    }
    registry_path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate standard doc_code"):
        await import_reference_registry(registry_path=registry_path, operator="registry-test")
