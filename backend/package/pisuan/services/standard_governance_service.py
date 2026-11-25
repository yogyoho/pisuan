"""领域无关标准限值治理桥。

当前仍保持两个主要数据 Owner：
- ``references/standards_index.json``：标准注册、tier 和写作锚点。
- PostgreSQL ``standard_indicators``：加工/专家维护的运营限值行。
本服务只派生统一领域契约，不迁移或写入任何源存储。
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text

from pisuan.services.eia_limit_extract_core import norm_code
from pisuan.services.standard_registry_service import get_canonical_registry_state
from pisuan.storage.postgres.manager import pg_manager

STANDARDS_INDEX_PATH = (
    Path(__file__).resolve().parents[1]
    / "agents"
    / "skills"
    / "buildin"
    / "coal-eia-writer"
    / "references"
    / "standards_index.json"
)

_CODE_SPACES = re.compile(r"\s+")


def _code_key(code: Any) -> str:
    """标准化 doc_code 匹配键；显示值仍保留原始大小写和空格。"""
    return _CODE_SPACES.sub("", str(code or "")).upper()


def _iso(value: Any) -> str | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    return str(value)


def _layer_of(row: dict[str, Any]) -> str:
    source = str(row.get("source") or "enrich")
    if source == "expert":
        return "authority"
    if source == "pdf_direct":
        return "reviewed" if row.get("verified_at") else "candidate"
    review_state = str(row.get("review_state") or "active")
    conflict_state = str(row.get("conflict_state") or "none")
    if review_state == "discarded":
        return "discarded"
    if conflict_state == "unresolved":
        return "conflict"
    if source == "enrich":
        return "reviewed" if row.get("verified_at") else "candidate"
    return "candidate"


def _layer_rank(layer: str) -> int:
    return {"authority": 0, "reviewed": 1, "candidate": 2, "conflict": 3, "discarded": 4}.get(layer, 99)


def _load_registry() -> dict[str, Any]:
    return json.loads(STANDARDS_INDEX_PATH.read_text(encoding="utf-8"))


async def _fetch_indicator_rows() -> list[dict[str, Any]]:
    query = """
        SELECT id, doc_code, doc_name, unit_no, chunk_id, pollutant, metric,
               limit_value, unit, condition, category, period, verified_at,
               verified_by, source, table_key, conflict_state,
               review_state, discarded_at, discarded_by
          FROM standard_indicators
    """
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(text(query))
        return [dict(row) for row in result.mappings()]


async def _fetch_direct_candidate_counts() -> dict[str, int]:
    """直连抽取候选层的待核验计数(按 doc_code 归一化键聚合)。

    Owner 是 regulation_pdf_extract_indicators(原文直连候选层),与本文件的
    standard_indicators(运营限值行)分层不同,快照仅聚合计数供展示。
    """
    query = """
        SELECT j.doc_code AS doc_code, count(*) AS n
          FROM regulation_pdf_extract_indicators i
          JOIN regulation_pdf_extract_jobs j ON j.job_id = i.job_id
         WHERE i.status = 'candidate'
         GROUP BY j.doc_code
    """
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(text(query))
        counts: dict[str, int] = {}
        for row in result.mappings():
            counts[_code_key(row["doc_code"])] = int(row["n"] or 0)
        return counts


def _normalise_indicator(row: dict[str, Any], linked: bool) -> dict[str, Any]:
    limit_value = row.get("limit_value")
    return {
        "id": str(row.get("id") or ""),
        "doc_code": str(row.get("doc_code") or ""),
        "doc_name": str(row.get("doc_name") or ""),
        "unit_no": str(row.get("unit_no") or ""),
        "pollutant": str(row.get("pollutant") or ""),
        "metric": str(row.get("metric") or ""),
        "limit_value": float(limit_value) if limit_value is not None else None,
        "unit": str(row.get("unit") or ""),
        "condition": str(row.get("condition") or ""),
        "category": str(row.get("category") or ""),
        "period": str(row.get("period") or ""),
        "source": str(row.get("source") or "enrich"),
        "conflict_state": str(row.get("conflict_state") or "none"),
        "review_state": str(row.get("review_state") or "active"),
        "discarded_at": _iso(row.get("discarded_at")),
        "discarded_by": row.get("discarded_by"),
        "layer": _layer_of(row),
        "verified_at": _iso(row.get("verified_at")),
        "verified_by": row.get("verified_by"),
        "registry_linked": linked,
        "provenance": {
            "chunk_id": row.get("chunk_id"),
            "table_key": row.get("table_key"),
            "storage": "postgres",
            "table": "standard_indicators",
        },
    }


def _indicator_summary(indicators: list[dict[str, Any]]) -> dict[str, int]:
    layers = Counter(row["layer"] for row in indicators)
    return {
        "total": len(indicators),
        "authority": layers["authority"],
        "reviewed": layers["reviewed"],
        "candidate": layers["candidate"],
        "conflict": layers["conflict"],
        "discarded": layers["discarded"],
    }


def _build_registry_standards(
    registry: dict[str, Any],
    indicators_by_code: dict[str, list[dict[str, Any]]],
    canonical_items_by_code: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    standards: list[dict[str, Any]] = []
    by_code: dict[str, dict[str, Any]] = {}
    for raw in registry.get("standards", []):
        code = str(raw.get("code") or "").strip()
        if not code:
            continue
        code_key = _code_key(code)
        canonical_item = canonical_items_by_code.get(code_key)
        limit_tables = []
        for key, table in registry.get("limit_tables", {}).items():
            if not isinstance(table, dict) or _code_key(table.get("code_ref")) != code_key:
                continue
            limit_tables.append(
                {
                    "key": key,
                    "desc": str(table.get("desc") or ""),
                    "needs_verification": bool(table.get("needs_verification")),
                    "verified": bool(table.get("verified")),
                    "seed_row_count": len(table.get("rows") or []),
                }
            )
        standard = {
            "doc_code": code,
            "title": str(raw.get("title") or code),
            "domain": "eia",
            "registry_status": "registered",
            "canonical_status": "registered" if canonical_item else "missing",
            "canonical": canonical_item
            or {
                "status": "missing",
                "doc_code": code,
                "source_owner": "none",
            },
            "registry": {
                "owner": "reference_file",
                "path": "references/standards_index.json",
                "role": str(raw.get("role") or ""),
                "chapters": str(raw.get("chapters") or ""),
                "tier": raw.get("tier"),
                "needs_verification": bool(raw.get("needs_verification")),
                "verified": bool(raw.get("verified")),
                "origin": raw.get("origin"),
            },
            "limit_tables": limit_tables,
            "indicators": [],
            "indicator_summary": _indicator_summary([]),
        }
        standards.append(standard)
        by_code[code_key] = standard
    return standards, by_code


def _match_keyword(standard: dict[str, Any], keyword: str) -> bool:
    if not keyword:
        return True
    haystack = " ".join(
        (
            standard.get("doc_code", ""),
            standard.get("title", ""),
            str(standard.get("registry", {}).get("role", "")),
            *[row.get("pollutant", "") for row in standard.get("indicators", [])],
            *[row.get("unit_no", "") for row in standard.get("indicators", [])],
        )
    ).lower()
    if keyword.lower() in haystack:
        return True
    # doc_code 宽松匹配：直连任务写入归一格式（GB3838-2002），注册表为标准书写
    # （GB 3838-2002），忽略空格后按 doc_code 前缀比对
    return bool(norm_code(keyword)) and norm_code(keyword) in norm_code(standard.get("doc_code", ""))


def _match_source(standard: dict[str, Any], source: str) -> bool:
    if source == "all":
        return True
    if source == "registry":
        return standard["registry_status"] == "registered"
    if source == "postgres":
        return bool(standard.get("indicators"))
    return any(row["source"] == source for row in standard.get("indicators", []))


async def get_standard_governance_snapshot(
    domain: str = "all",
    source: str = "all",
    layer: str = "all",
    keyword: str = "",
    *,
    registry_path: Path = STANDARDS_INDEX_PATH,
    indicator_rows: list[dict[str, Any]] | None = None,
    canonical_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """返回 references 注册表、canonical registry 与 PostgreSQL 限值行的统一治理快照。"""
    registry = await asyncio.to_thread(lambda: json.loads(registry_path.read_text(encoding="utf-8")))
    raw_rows = indicator_rows if indicator_rows is not None else await _fetch_indicator_rows()
    canonical = canonical_state if canonical_state is not None else await get_canonical_registry_state()
    canonical_items = canonical.get("items_by_code", {})

    normalised: dict[str, list[dict[str, Any]]] = {}
    for row in raw_rows:
        normalised.setdefault(_code_key(row.get("doc_code")), []).append(row)

    standards, registry_by_code = _build_registry_standards(registry, normalised, canonical_items)
    for code_key, raw_rows_for_code in normalised.items():
        linked = code_key in registry_by_code
        if linked:
            standard = registry_by_code[code_key]
            standard["indicators"] = [
                _normalise_indicator(row, linked=True) for row in raw_rows_for_code
            ]
            standard["indicators"].sort(key=lambda row: _layer_rank(row["layer"]))
            standard["indicator_summary"] = _indicator_summary(standard["indicators"])
            continue
        rows = [_normalise_indicator(row, linked=False) for row in raw_rows_for_code]
        rows.sort(key=lambda row: _layer_rank(row["layer"]))
        first = rows[0]
        standards.append(
            {
                "doc_code": first["doc_code"],
                "title": first["doc_name"] or first["doc_code"],
                "domain": "general",
                "registry_status": "unregistered",
                "canonical_status": "registered"
                if _code_key(first["doc_code"]) in canonical_items
                else "missing",
                "canonical": canonical_items.get(_code_key(first["doc_code"]))
                or {
                    "status": "missing",
                    "doc_code": first["doc_code"],
                    "source_owner": "none",
                },
                "registry": {
                    "owner": "postgres",
                    "path": "standard_indicators",
                    "role": "",
                    "chapters": "",
                    "tier": None,
                    "needs_verification": False,
                    "verified": False,
                    "origin": "general_db_only",
                },
                "limit_tables": [],
                "indicators": rows,
                "indicator_summary": _indicator_summary(rows),
            }
        )

    normalised_keyword = keyword.strip()
    filtered: list[dict[str, Any]] = []
    direct_candidate_counts = await _fetch_direct_candidate_counts()
    for standard in standards:
        standard["direct_candidates"] = direct_candidate_counts.get(
            _code_key(standard.get("doc_code") or ""), 0
        )
    for standard in standards:
        if domain != "all" and standard["domain"] != domain:
            continue
        if not _match_keyword(standard, normalised_keyword):
            continue
        indicators = standard.get("indicators", [])
        if source not in {"all", "registry", "postgres"}:
            indicators = [row for row in indicators if row["source"] == source]
        if layer != "all":
            indicators = [row for row in indicators if row["layer"] == layer]
        if source in {"postgres", "enrich", "expert"} or layer != "all":
            if not indicators:
                continue
        elif not _match_source(standard, source):
            continue
        filtered_standard = {**standard, "indicators": indicators}
        filtered_standard["indicator_summary"] = _indicator_summary(indicators)
        filtered.append(filtered_standard)

    filtered_rows = [row for standard in filtered for row in standard.get("indicators", [])]
    layer_counts = Counter(row["layer"] for row in filtered_rows)
    source_counts = Counter(row["source"] for row in filtered_rows)
    domain_counts = Counter(standard["domain"] for standard in filtered)
    seed_rows = sum(
        table.get("seed_row_count", 0)
        for standard in filtered
        for table in standard.get("limit_tables", [])
    )

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "contracts": {
            "registry": {
                "owner": "reference_file",
                "path": "references/standards_index.json",
                "standard_count": len(registry.get("standards", [])),
                "limit_table_count": len(registry.get("limit_tables", {})),
            },
            "indicators": {
                "owner": "postgres",
                "table": "standard_indicators",
                "input_row_count": len(raw_rows),
            },
            "canonical_registry": {
                "owner": "postgres",
                "status": canonical.get("status", "not_imported"),
                "table": "standard_registry_items",
                "active_standard_count": canonical.get("active_standard_count", 0),
                "active_limit_table_count": canonical.get("active_limit_table_count", 0),
                "latest_batch": canonical.get("latest_batch"),
            },
        },
        "summary": {
            "standards": len(filtered),
            "registered": sum(item["registry_status"] == "registered" for item in filtered),
            "canonical_registered": sum(item["canonical_status"] == "registered" for item in filtered),
            "canonical_missing": sum(item["canonical_status"] != "registered" for item in filtered),
            "unregistered": sum(item["registry_status"] == "unregistered" for item in filtered),
            "indicators": len(filtered_rows),
            "layer_counts": {
                "authority": layer_counts["authority"],
                "reviewed": layer_counts["reviewed"],
                "candidate": layer_counts["candidate"],
                "conflict": layer_counts["conflict"],
                "discarded": layer_counts["discarded"],
            },
            "source_counts": dict(source_counts),
            "domain_counts": dict(domain_counts),
            "reference_seed_rows": seed_rows,
        },
        "standards": filtered,
    }
