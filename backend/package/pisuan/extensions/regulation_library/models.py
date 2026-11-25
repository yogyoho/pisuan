"""标准规范库数据模型 - standard_indicators 表（唯一新表）"""

from __future__ import annotations

from sqlalchemy import text

from pisuan.storage.postgres.manager import pg_manager

_DDL = """
CREATE TABLE IF NOT EXISTS standard_indicators (
    id          VARCHAR(64) PRIMARY KEY,
    doc_code    VARCHAR(128) NOT NULL,
    unit_no     VARCHAR(64),
    chunk_id    VARCHAR(128),
    pollutant   VARCHAR(128),
    metric      VARCHAR(128),
    limit_value NUMERIC,
    unit        VARCHAR(32),
    condition   VARCHAR(255)
);
CREATE INDEX IF NOT EXISTS idx_std_ind_doc_code ON standard_indicators(doc_code);
CREATE INDEX IF NOT EXISTS idx_std_ind_pollutant ON standard_indicators(pollutant);
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS category VARCHAR(64);
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS period VARCHAR(64);
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ;
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS verified_by TEXT;
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'enrich';
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS doc_name TEXT;
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS table_key VARCHAR(64);
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS page_row_id VARCHAR(32);
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS review_state VARCHAR(32) NOT NULL DEFAULT 'active';
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS review_note TEXT;
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS discarded_at TIMESTAMPTZ;
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS discarded_by TEXT;
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS conflict_state VARCHAR(32) NOT NULL DEFAULT 'none';
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS conflict_values JSONB;
ALTER TABLE standard_indicators ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS ix_si_table_key ON standard_indicators (table_key);
CREATE INDEX IF NOT EXISTS ix_si_review_state ON standard_indicators (review_state);
CREATE INDEX IF NOT EXISTS ix_si_conflict_state ON standard_indicators (conflict_state);
CREATE TABLE IF NOT EXISTS regulation_enrich_runs (
    id            BIGSERIAL PRIMARY KEY,
    run_id        VARCHAR(32) NOT NULL UNIQUE,
    kb_id         VARCHAR(80) NOT NULL,
    file_id       VARCHAR(64) NOT NULL,
    doc_code      VARCHAR(128) NOT NULL,
    doc_name      TEXT,
    doc_type      VARCHAR(64) NOT NULL DEFAULT 'technical_standard',
    status        VARCHAR(32) NOT NULL,
    started_by    TEXT,
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at   TIMESTAMPTZ,
    error_message TEXT,
    result        JSONB,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_rer_file_started ON regulation_enrich_runs(file_id, started_at DESC);
CREATE INDEX IF NOT EXISTS ix_rer_kb_status ON regulation_enrich_runs(kb_id, status);
ALTER TABLE regulation_enrich_runs ADD COLUMN IF NOT EXISTS task_id VARCHAR(64);
ALTER TABLE regulation_enrich_runs ADD COLUMN IF NOT EXISTS stage VARCHAR(32) NOT NULL DEFAULT 'queued';
ALTER TABLE regulation_enrich_runs ADD COLUMN IF NOT EXISTS progress INTEGER NOT NULL DEFAULT 0;
ALTER TABLE regulation_enrich_runs ADD COLUMN IF NOT EXISTS processed_tables INTEGER NOT NULL DEFAULT 0;
ALTER TABLE regulation_enrich_runs ADD COLUMN IF NOT EXISTS total_tables INTEGER NOT NULL DEFAULT 0;
ALTER TABLE regulation_enrich_runs ADD COLUMN IF NOT EXISTS input_hash VARCHAR(128);
ALTER TABLE regulation_enrich_runs ADD COLUMN IF NOT EXISTS canceled_at TIMESTAMPTZ;
ALTER TABLE regulation_enrich_runs ADD COLUMN IF NOT EXISTS cancel_reason TEXT;
ALTER TABLE regulation_enrich_runs ADD COLUMN IF NOT EXISTS partial_summary JSONB;
UPDATE regulation_enrich_runs SET status = 'queued' WHERE status = 'pending';
DROP INDEX IF EXISTS ix_rer_task_id;
CREATE UNIQUE INDEX IF NOT EXISTS ux_rer_task_id ON regulation_enrich_runs(task_id);
CREATE TABLE IF NOT EXISTS regulation_extract_tables (
    id              BIGSERIAL PRIMARY KEY,
    run_id          VARCHAR(32) NOT NULL,
    kb_id           VARCHAR(80) NOT NULL,
    file_id         VARCHAR(64) NOT NULL,
    chunk_id        VARCHAR(128),
    unit_no         VARCHAR(64) NOT NULL,
    title           TEXT,
    table_role      VARCHAR(32) NOT NULL,
    row_count       INTEGER NOT NULL DEFAULT 0,
    indicator_count INTEGER NOT NULL DEFAULT 0,
    confidence      NUMERIC(5, 4),
    status          VARCHAR(32) NOT NULL,
    error_message   TEXT,
    raw_table       JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_ret_run_unit
    ON regulation_extract_tables(run_id, unit_no);
CREATE INDEX IF NOT EXISTS ix_ret_run_status
    ON regulation_extract_tables(run_id, status);
CREATE TABLE IF NOT EXISTS regulation_pdf_extract_jobs (
    job_id         VARCHAR(32) PRIMARY KEY,
    task_id        VARCHAR(64) UNIQUE,
    kb_id          VARCHAR(80) NOT NULL,
    file_id        VARCHAR(64) NOT NULL,
    doc_code       VARCHAR(128) NOT NULL,
    doc_name       TEXT,
    engine_id      VARCHAR(64) NOT NULL,
    status         VARCHAR(32) NOT NULL,
    candidate_pages JSONB NOT NULL DEFAULT '[]'::jsonb,
    total_pages    INTEGER NOT NULL DEFAULT 0,
    total_tables   INTEGER NOT NULL DEFAULT 0,
    total_clauses  INTEGER NOT NULL DEFAULT 0,
    progress       INTEGER NOT NULL DEFAULT 0,
    error_message  TEXT,
    result         JSONB,
    started_by     TEXT,
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_rpex_job_kb_status
    ON regulation_pdf_extract_jobs(kb_id, status);
CREATE INDEX IF NOT EXISTS ix_rpex_job_file
    ON regulation_pdf_extract_jobs(kb_id, file_id, started_at DESC);
CREATE TABLE IF NOT EXISTS regulation_pdf_extract_pages (
    job_id      VARCHAR(32) NOT NULL,
    page_number INTEGER NOT NULL,
    engine_id   VARCHAR(64) NOT NULL,
    score       INTEGER NOT NULL DEFAULT 0,
    markdown    TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (job_id, page_number)
);
CREATE TABLE IF NOT EXISTS regulation_pdf_extract_tables (
    id            BIGSERIAL PRIMARY KEY,
    job_id        VARCHAR(32) NOT NULL,
    page_numbers  JSONB NOT NULL,
    unit_no       VARCHAR(128) NOT NULL,
    title         TEXT NOT NULL DEFAULT '',
    table_role    VARCHAR(32) NOT NULL,
    table_html    TEXT NOT NULL,
    row_count     INTEGER NOT NULL DEFAULT 0,
    confidence    NUMERIC(5, 4),
    source_text   TEXT NOT NULL DEFAULT '',
    indicators    JSONB NOT NULL DEFAULT '[]'::jsonb,
    continuation  BOOLEAN NOT NULL DEFAULT false,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_rpext_job_role
    ON regulation_pdf_extract_tables(job_id, table_role);
ALTER TABLE regulation_pdf_extract_tables ADD COLUMN IF NOT EXISTS corrected_html TEXT;
ALTER TABLE regulation_pdf_extract_tables ADD COLUMN IF NOT EXISTS edited_by TEXT;
ALTER TABLE regulation_pdf_extract_tables ADD COLUMN IF NOT EXISTS edited_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS regulation_pdf_extract_clauses (
    id               BIGSERIAL PRIMARY KEY,
    job_id           VARCHAR(32) NOT NULL,
    page_number      INTEGER NOT NULL,
    clause_no        VARCHAR(64) NOT NULL,
    title            TEXT NOT NULL DEFAULT '',
    content          TEXT NOT NULL,
    requirement_hits INTEGER NOT NULL DEFAULT 0,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (job_id, page_number, clause_no)
);
CREATE TABLE IF NOT EXISTS standard_indicator_reviews (
    id              BIGSERIAL PRIMARY KEY,
    indicator_id    VARCHAR(64) NOT NULL,
    action          VARCHAR(32) NOT NULL,
    before_values   JSONB NOT NULL DEFAULT '{}'::jsonb,
    after_values    JSONB NOT NULL DEFAULT '{}'::jsonb,
    note            TEXT,
    operator        TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_sir_indicator
    ON standard_indicator_reviews(indicator_id, created_at DESC);
CREATE TABLE IF NOT EXISTS eia_taxonomy_rows (
    id          VARCHAR(64) PRIMARY KEY,
    doc_code    VARCHAR(128) NOT NULL,
    unit_no     VARCHAR(64),
    chunk_id    VARCHAR(128),
    code        VARCHAR(64) NOT NULL,
    name        VARCHAR(128),
    meaning     TEXT,
    parent_code VARCHAR(64),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ux_tax_doc_code UNIQUE (doc_code, code)
);
CREATE TABLE IF NOT EXISTS regulation_pdf_extract_indicators (
    id            BIGSERIAL PRIMARY KEY,
    job_id        VARCHAR(32) NOT NULL,
    table_id      BIGINT NOT NULL,
    row_number    INTEGER NOT NULL,
    unit_no       VARCHAR(64) NOT NULL DEFAULT '',
    pollutant     VARCHAR(128) NOT NULL,
    metric        VARCHAR(128) NOT NULL,
    limit_value   NUMERIC NOT NULL,
    unit          VARCHAR(32) NOT NULL DEFAULT '',
    condition     VARCHAR(255) NOT NULL DEFAULT '',
    category      VARCHAR(64) NOT NULL DEFAULT '',
    period        VARCHAR(64) NOT NULL DEFAULT '',
    page_numbers  JSONB NOT NULL DEFAULT '[]'::jsonb,
    status        VARCHAR(32) NOT NULL DEFAULT 'candidate',
    review_note   TEXT,
    reviewed_by   TEXT,
    reviewed_at   TIMESTAMPTZ,
    published_indicator_id VARCHAR(64),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (job_id, table_id, row_number)
);
CREATE INDEX IF NOT EXISTS ix_rpexi_job_status
    ON regulation_pdf_extract_indicators(job_id, status);
CREATE INDEX IF NOT EXISTS ix_rpexi_published
    ON regulation_pdf_extract_indicators(published_indicator_id);
CREATE INDEX IF NOT EXISTS ix_tax_doc_code ON eia_taxonomy_rows(doc_code);
CREATE INDEX IF NOT EXISTS ix_tax_name ON eia_taxonomy_rows(name);
"""

_schema_ready = False


async def ensure_schema() -> None:
    """惰性建表：首次使用时执行 DDL（幂等）"""
    global _schema_ready
    if _schema_ready:
        return
    async with pg_manager.get_async_session_context() as session:
        for stmt in _DDL.strip().split(";"):
            if stmt.strip():
                await session.execute(text(stmt))
    _schema_ready = True
