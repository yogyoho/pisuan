"""领域无关标准注册表的 DB canonical 存储与 references 导入。

``references/standards_index.json`` 仍是 writer 投影源；本服务把它的注册事实
导入 PostgreSQL canonical 表，保留 source batch、checksum 和逐行 provenance。
导入是声明性 upsert：重复 checksum 幂等跳过，内容变化创建新批次并更新当前行。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text

from pisuan.storage.postgres.manager import pg_manager

REFERENCE_REGISTRY_PATH = (
    Path(__file__).resolve().parents[1]
    / "agents"
    / "skills"
    / "buildin"
    / "coal-eia-writer"
    / "references"
    / "standards_index.json"
)

_CODE_SPACES = re.compile(r"\s+")
_schema_ready = False

_REGISTRY_DDL = """
CREATE TABLE IF NOT EXISTS standard_registry_batches (
    batch_id             VARCHAR(32) PRIMARY KEY,
    source_owner         VARCHAR(32) NOT NULL DEFAULT 'reference_file',
    source_path          TEXT NOT NULL,
    source_version       TEXT,
    source_generated     TEXT,
    source_checksum      CHAR(64) NOT NULL UNIQUE,
    standard_count       INTEGER NOT NULL,
    limit_table_count    INTEGER NOT NULL,
    imported_by          TEXT NOT NULL,
    imported_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS standard_registry_items (
    id                BIGSERIAL PRIMARY KEY,
    doc_code          VARCHAR(128) NOT NULL UNIQUE,
    title             TEXT NOT NULL,
    role              TEXT,
    chapters          TEXT,
    tier              VARCHAR(32),
    needs_verification BOOLEAN NOT NULL DEFAULT false,
    verified          BOOLEAN NOT NULL DEFAULT false,
    origin            TEXT,
    domain            VARCHAR(32) NOT NULL DEFAULT 'eia',
    status            VARCHAR(32) NOT NULL DEFAULT 'active',
    source_batch_id   VARCHAR(32) NOT NULL,
    source_path       TEXT NOT NULL,
    source_checksum   CHAR(64) NOT NULL,
    imported_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_std_registry_items_batch
    ON standard_registry_items(source_batch_id);
CREATE INDEX IF NOT EXISTS ix_std_registry_items_tier
    ON standard_registry_items(tier);

CREATE TABLE IF NOT EXISTS standard_registry_limit_tables (
    table_key           VARCHAR(128) PRIMARY KEY,
    doc_code            VARCHAR(128) NOT NULL,
    description         TEXT,
    needs_verification  BOOLEAN NOT NULL DEFAULT false,
    verified            BOOLEAN NOT NULL DEFAULT false,
    seed_rows           JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_batch_id     VARCHAR(32) NOT NULL,
    source_path         TEXT NOT NULL,
    source_checksum     CHAR(64) NOT NULL,
    imported_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_std_registry_limit_tables_code
    ON standard_registry_limit_tables(doc_code);
CREATE INDEX IF NOT EXISTS ix_std_registry_limit_tables_batch
    ON standard_registry_limit_tables(source_batch_id);
"""


def _code_key(code: Any) -> str:
    return _CODE_SPACES.sub("", str(code or "")).upper()


async def ensure_registry_schema() -> None:
    """幂等创建 canonical registry 三张表。"""
    global _schema_ready
    if _schema_ready:
        return
    async with pg_manager.get_async_session_context() as session:
        for statement in _REGISTRY_DDL.strip().split(";"):
            if statement.strip():
                await session.execute(text(statement))
        await session.commit()
    _schema_ready = True


def _load_and_validate(path: Path) -> tuple[dict[str, Any], bytes, str, str]:
    content = path.read_bytes()
    checksum = hashlib.sha256(content).hexdigest()
    document = json.loads(content.decode("utf-8"))
    standards = document.get("standards")
    limit_tables = document.get("limit_tables")
    if not isinstance(standards, list) or not standards:
        raise ValueError("registry standards must be a non-empty array")
    if not isinstance(limit_tables, dict):
        raise ValueError("registry limit_tables must be an object")
    seen: dict[str, str] = {}
    for standard in standards:
        if not isinstance(standard, dict) or not str(standard.get("code") or "").strip():
            raise ValueError("every registry standard requires doc_code")
        key = _code_key(standard["code"])
        if key in seen:
            raise ValueError(f"duplicate standard doc_code after normalisation: {key}")
        seen[key] = str(standard["code"])
    for key, table in limit_tables.items():
        if not isinstance(table, dict):
            if key == "_comment":
                continue
            raise ValueError(f"registry limit table {key} must be an object")
        if not str(table.get("code_ref") or "").strip():
            raise ValueError(f"registry limit table {key} requires code_ref")
    return document, content, checksum, path.as_posix()


async def import_reference_registry(
    *,
    registry_path: Path = REFERENCE_REGISTRY_PATH,
    operator: str = "system",
) -> dict[str, Any]:
    """从 references projection 导入 canonical registry；相同 checksum 幂等跳过。"""
    await ensure_registry_schema()
    document, content, checksum, source_path = await asyncio.to_thread(
        _load_and_validate,
        registry_path,
    )
    batch_id = f"ref-{checksum[:20]}"

    async with pg_manager.get_async_session_context() as session:
        existing = (
            await session.execute(
                text("SELECT batch_id FROM standard_registry_batches WHERE source_checksum = :checksum"),
                {"checksum": checksum},
            )
        ).mappings().first()
        if existing:
            return {
                "imported": False,
                "status": "unchanged",
                "batch_id": existing["batch_id"],
                "source_checksum": checksum,
                "standard_count": len(document.get("standards", [])),
                "limit_table_count": len(document.get("limit_tables", {})),
            }

        standards = document.get("standards", [])
        limit_tables = document.get("limit_tables", {})
        limit_tables = {key: value for key, value in limit_tables.items() if key != "_comment"}
        await session.execute(
            text(
                """
                INSERT INTO standard_registry_batches
                    (batch_id, source_owner, source_path, source_version,
                     source_generated, source_checksum, standard_count,
                     limit_table_count, imported_by)
                VALUES
                    (:batch_id, 'reference_file', :source_path, :source_version,
                     :source_generated, :source_checksum, :standard_count,
                     :limit_table_count, :imported_by)
                """
            ),
            {
                "batch_id": batch_id,
                "source_path": source_path,
                "source_version": str(document.get("version") or ""),
                "source_generated": str(document.get("generated") or ""),
                "source_checksum": checksum,
                "standard_count": len(standards),
                "limit_table_count": len(limit_tables),
                "imported_by": operator,
            },
        )

        for standard in standards:
            await session.execute(
                text(
                    """
                    INSERT INTO standard_registry_items
                        (doc_code, title, role, chapters, tier, needs_verification,
                         verified, origin, domain, status, source_batch_id,
                         source_path, source_checksum)
                    VALUES
                        (:doc_code, :title, :role, :chapters, :tier,
                         :needs_verification, :verified, :origin, 'eia',
                         'active', :batch_id, :source_path, :source_checksum)
                    ON CONFLICT (doc_code) DO UPDATE SET
                        title = EXCLUDED.title,
                        role = EXCLUDED.role,
                        chapters = EXCLUDED.chapters,
                        tier = EXCLUDED.tier,
                        needs_verification = EXCLUDED.needs_verification,
                        verified = EXCLUDED.verified,
                        origin = EXCLUDED.origin,
                        status = 'active',
                        source_batch_id = EXCLUDED.source_batch_id,
                        source_path = EXCLUDED.source_path,
                        source_checksum = EXCLUDED.source_checksum,
                        updated_at = now()
                    """
                ),
                {
                    "doc_code": str(standard["code"]).strip(),
                    "title": str(standard.get("title") or standard["code"]),
                    "role": str(standard.get("role") or ""),
                    "chapters": str(standard.get("chapters") or ""),
                    "tier": standard.get("tier"),
                    "needs_verification": bool(standard.get("needs_verification")),
                    "verified": bool(standard.get("verified")),
                    "origin": standard.get("origin"),
                    "batch_id": batch_id,
                    "source_path": source_path,
                    "source_checksum": checksum,
                },
            )

        for table_key, table in limit_tables.items():
            await session.execute(
                text(
                    """
                    INSERT INTO standard_registry_limit_tables
                        (table_key, doc_code, description, needs_verification, verified,
                         seed_rows, source_batch_id, source_path, source_checksum)
                    VALUES
                        (:table_key, :doc_code, :description, :needs_verification,
                         :verified, CAST(:seed_rows AS JSONB), :batch_id,
                         :source_path, :source_checksum)
                    ON CONFLICT (table_key) DO UPDATE SET
                        doc_code = EXCLUDED.doc_code,
                        description = EXCLUDED.description,
                        needs_verification = EXCLUDED.needs_verification,
                        verified = EXCLUDED.verified,
                        seed_rows = EXCLUDED.seed_rows,
                        source_batch_id = EXCLUDED.source_batch_id,
                        source_path = EXCLUDED.source_path,
                        source_checksum = EXCLUDED.source_checksum,
                        updated_at = now()
                    """
                ),
                {
                    "table_key": str(table_key),
                    "doc_code": str(table.get("code_ref")).strip(),
                    "description": str(table.get("desc") or ""),
                    "needs_verification": bool(table.get("needs_verification")),
                    "verified": bool(table.get("verified")),
                    "seed_rows": json.dumps(table.get("rows") or [], ensure_ascii=False),
                    "batch_id": batch_id,
                    "source_path": source_path,
                    "source_checksum": checksum,
                },
            )
        await session.commit()

    return {
        "imported": True,
        "status": "imported",
        "batch_id": batch_id,
        "source_checksum": checksum,
        "standard_count": len(standards),
        "limit_table_count": len(limit_tables),
        "content_bytes": len(content),
        "imported_at": datetime.now(UTC).isoformat(),
    }


async def get_canonical_registry_summary() -> dict[str, Any]:
    """返回 canonical registry 当前活跃行的只读摘要。"""
    await ensure_registry_schema()
    async with pg_manager.get_async_session_context() as session:
        standard_count = (
            await session.execute(
                text("SELECT count(*) FROM standard_registry_items WHERE status = 'active'")
            )
        ).scalar_one()
        table_count = (
            await session.execute(
                text("SELECT count(*) FROM standard_registry_limit_tables")
            )
        ).scalar_one()
        batch = (
            await session.execute(
                text(
                    """
                    SELECT batch_id, source_path, source_version, source_generated,
                           source_checksum, standard_count, limit_table_count,
                           imported_by, imported_at
                      FROM standard_registry_batches
                  ORDER BY imported_at DESC, batch_id DESC
                     LIMIT 1
                    """
                )
            )
        ).mappings().first()

    latest_batch = dict(batch) if batch else None
    if latest_batch and latest_batch.get("imported_at") is not None:
        latest_batch["imported_at"] = latest_batch["imported_at"].isoformat()
    return {
        "active_standard_count": int(standard_count or 0),
        "active_limit_table_count": int(table_count or 0),
        "latest_batch": latest_batch,
    }


async def get_canonical_registry_state() -> dict[str, Any]:
    """返回 governance 快照需要的 canonical 当前映射与摘要。"""
    await ensure_registry_schema()
    async with pg_manager.get_async_session_context() as session:
        items = (
            await session.execute(
                text(
                    """
                    SELECT doc_code, title, tier, needs_verification, verified,
                           source_batch_id, source_path, source_checksum,
                           imported_at, updated_at
                      FROM standard_registry_items
                     WHERE status = 'active'
                    """
                )
            )
        ).mappings().all()
        table_count = (
            await session.execute(text("SELECT count(*) FROM standard_registry_limit_tables"))
        ).scalar_one()
        latest_batch = (
            await session.execute(
                text(
                    """
                    SELECT batch_id, source_checksum, imported_at
                      FROM standard_registry_batches
                  ORDER BY imported_at DESC, batch_id DESC
                     LIMIT 1
                    """
                )
            )
        ).mappings().first()

    items_by_code: dict[str, dict[str, Any]] = {}
    domains = Counter()
    for item in items:
        row = dict(item)
        row["imported_at"] = row["imported_at"].isoformat() if row.get("imported_at") else None
        row["updated_at"] = row["updated_at"].isoformat() if row.get("updated_at") else None
        items_by_code[_code_key(row["doc_code"])] = row
        domains[row.get("domain", "general")] += 1

    latest = dict(latest_batch) if latest_batch else None
    if latest and latest.get("imported_at") is not None:
        latest["imported_at"] = latest["imported_at"].isoformat()
    return {
        "status": "imported" if latest else "not_imported",
        "active_standard_count": len(items_by_code),
        "active_limit_table_count": int(table_count or 0),
        "latest_batch": latest,
        "domain_counts": dict(domains),
        "items_by_code": items_by_code,
    }
