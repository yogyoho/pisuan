"""法规库（标准规范库加工）的数据模型。

[pisuan-custom] 0.7 线用 extensions/regulation_library/models.py 与 standard_registry_service 里的手写 DDL
惰性建表（ensure_schema）。上游 0.8 的建表统一归 app-init 的 create_all，所以这里把那两段 DDL 等价
改写为 ORM 模型，并注册进 MODEL_MODULES。

服务层仍然用原生 SQL 访问这些表，因此列名、类型、可空性、默认值、索引与唯一约束都与原 DDL 逐项一致。
默认值一律写成服务端默认值：原生 SQL 的 INSERT 省略某列时靠的是数据库默认值，Python 端默认值不会生效。
"""

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)

from pisuan.infrastructure.postgres.base import JSON_VALUE
from pisuan.infrastructure.postgres.base import BusinessBase as Base

# 原 DDL 的 BIGSERIAL：PostgreSQL 上是 64 位自增，SQLite 上退回 INTEGER 才能自增（与上游 cooperation 模型同法）
_BIGSERIAL = BigInteger().with_variant(Integer, "sqlite")


class StandardIndicator(Base):
    """标准限值指标行（富化 / 手录 / PDF 原文直连发布三路来源的权威层）"""

    __tablename__ = "standard_indicators"
    __table_args__ = (
        Index("idx_std_ind_doc_code", "doc_code"),
        Index("idx_std_ind_pollutant", "pollutant"),
        Index("ix_si_table_key", "table_key"),
        Index("ix_si_review_state", "review_state"),
        Index("ix_si_conflict_state", "conflict_state"),
    )

    id = Column(String(64), primary_key=True)
    doc_code = Column(String(128), nullable=False)
    unit_no = Column(String(64))
    chunk_id = Column(String(128))
    pollutant = Column(String(128))
    metric = Column(String(128))
    limit_value = Column(Numeric)
    unit = Column(String(32))
    condition = Column("condition", String(255))
    category = Column(String(64))
    period = Column(String(64))
    verified_at = Column(DateTime(timezone=True))
    verified_by = Column(Text)
    source = Column(Text, nullable=False, server_default="enrich")
    doc_name = Column(Text)
    table_key = Column(String(64))
    page_row_id = Column(String(32))
    review_state = Column(String(32), nullable=False, server_default="active")
    review_note = Column(Text)
    discarded_at = Column(DateTime(timezone=True))
    discarded_by = Column(Text)
    conflict_state = Column(String(32), nullable=False, server_default="none")
    conflict_values = Column(JSON_VALUE)
    updated_at = Column(DateTime(timezone=True))


class RegulationEnrichRun(Base):
    """一次规范富化运行，与后台作业一一绑定"""

    __tablename__ = "regulation_enrich_runs"
    __table_args__ = (
        Index("ix_rer_file_started", "file_id", text("started_at DESC")),
        Index("ix_rer_kb_status", "kb_id", "status"),
        Index("ux_rer_task_id", "task_id", unique=True),
    )

    id = Column(_BIGSERIAL, primary_key=True, autoincrement=True)
    run_id = Column(String(32), nullable=False, unique=True)
    kb_id = Column(String(80), nullable=False)
    file_id = Column(String(64), nullable=False)
    doc_code = Column(String(128), nullable=False)
    doc_name = Column(Text)
    doc_type = Column(String(64), nullable=False, server_default="technical_standard")
    status = Column(String(32), nullable=False)
    started_by = Column(Text)
    started_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at = Column(DateTime(timezone=True))
    error_message = Column(Text)
    result = Column(JSON_VALUE)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    task_id = Column(String(64))
    stage = Column(String(32), nullable=False, server_default="queued")
    progress = Column(Integer, nullable=False, server_default=text("0"))
    processed_tables = Column(Integer, nullable=False, server_default=text("0"))
    total_tables = Column(Integer, nullable=False, server_default=text("0"))
    input_hash = Column(String(128))
    canceled_at = Column(DateTime(timezone=True))
    cancel_reason = Column(Text)
    partial_summary = Column(JSON_VALUE)


class RegulationExtractTable(Base):
    """富化运行抽出的表格单元"""

    __tablename__ = "regulation_extract_tables"
    __table_args__ = (
        Index("ux_ret_run_unit", "run_id", "unit_no", unique=True),
        Index("ix_ret_run_status", "run_id", "status"),
    )

    id = Column(_BIGSERIAL, primary_key=True, autoincrement=True)
    run_id = Column(String(32), nullable=False)
    kb_id = Column(String(80), nullable=False)
    file_id = Column(String(64), nullable=False)
    chunk_id = Column(String(128))
    unit_no = Column(String(64), nullable=False)
    title = Column(Text)
    table_role = Column(String(32), nullable=False)
    row_count = Column(Integer, nullable=False, server_default=text("0"))
    indicator_count = Column(Integer, nullable=False, server_default=text("0"))
    confidence = Column(Numeric(5, 4))
    status = Column(String(32), nullable=False)
    error_message = Column(Text)
    raw_table = Column(JSON_VALUE)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class RegulationPdfExtractJob(Base):
    """PDF 原文直连抽取作业，与后台作业一一绑定"""

    __tablename__ = "regulation_pdf_extract_jobs"
    __table_args__ = (
        Index("ix_rpex_job_kb_status", "kb_id", "status"),
        Index("ix_rpex_job_file", "kb_id", "file_id", text("started_at DESC")),
    )

    job_id = Column(String(32), primary_key=True)
    task_id = Column(String(64), unique=True)
    kb_id = Column(String(80), nullable=False)
    file_id = Column(String(64), nullable=False)
    doc_code = Column(String(128), nullable=False)
    doc_name = Column(Text)
    engine_id = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)
    candidate_pages = Column(JSON_VALUE, nullable=False, server_default=text("'[]'"))
    total_pages = Column(Integer, nullable=False, server_default=text("0"))
    total_tables = Column(Integer, nullable=False, server_default=text("0"))
    total_clauses = Column(Integer, nullable=False, server_default=text("0"))
    progress = Column(Integer, nullable=False, server_default=text("0"))
    error_message = Column(Text)
    result = Column(JSON_VALUE)
    started_by = Column(Text)
    started_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class RegulationPdfExtractPage(Base):
    """直连抽取时每个候选页的 OCR 产物"""

    __tablename__ = "regulation_pdf_extract_pages"
    __table_args__ = (PrimaryKeyConstraint("job_id", "page_number"),)

    job_id = Column(String(32), nullable=False)
    page_number = Column(Integer, nullable=False)
    engine_id = Column(String(64), nullable=False)
    score = Column(Integer, nullable=False, server_default=text("0"))
    markdown = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class RegulationPdfExtractTable(Base):
    """直连抽取的表格候选（可人工改表后重抽指标）"""

    __tablename__ = "regulation_pdf_extract_tables"
    __table_args__ = (Index("ix_rpext_job_role", "job_id", "table_role"),)

    id = Column(_BIGSERIAL, primary_key=True, autoincrement=True)
    job_id = Column(String(32), nullable=False)
    page_numbers = Column(JSON_VALUE, nullable=False)
    unit_no = Column(String(128), nullable=False)
    title = Column(Text, nullable=False, server_default="")
    table_role = Column(String(32), nullable=False)
    table_html = Column(Text, nullable=False)
    row_count = Column(Integer, nullable=False, server_default=text("0"))
    confidence = Column(Numeric(5, 4))
    source_text = Column(Text, nullable=False, server_default="")
    indicators = Column(JSON_VALUE, nullable=False, server_default=text("'[]'"))
    continuation = Column(Boolean, nullable=False, server_default=false())
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    corrected_html = Column(Text)
    edited_by = Column(Text)
    edited_at = Column(DateTime(timezone=True))


class RegulationPdfExtractClause(Base):
    """直连抽取的条文候选"""

    __tablename__ = "regulation_pdf_extract_clauses"
    __table_args__ = (UniqueConstraint("job_id", "page_number", "clause_no"),)

    id = Column(_BIGSERIAL, primary_key=True, autoincrement=True)
    job_id = Column(String(32), nullable=False)
    page_number = Column(Integer, nullable=False)
    clause_no = Column(String(64), nullable=False)
    title = Column(Text, nullable=False, server_default="")
    content = Column(Text, nullable=False)
    requirement_hits = Column(Integer, nullable=False, server_default=text("0"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class StandardIndicatorReview(Base):
    """限值行的审核 / 冲突处置留痕"""

    __tablename__ = "standard_indicator_reviews"
    __table_args__ = (Index("ix_sir_indicator", "indicator_id", text("created_at DESC")),)

    id = Column(_BIGSERIAL, primary_key=True, autoincrement=True)
    indicator_id = Column(String(64), nullable=False)
    action = Column(String(32), nullable=False)
    before_values = Column(JSON_VALUE, nullable=False, server_default=text("'{}'"))
    after_values = Column(JSON_VALUE, nullable=False, server_default=text("'{}'"))
    note = Column(Text)
    operator = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class EiaTaxonomyRow(Base):
    """标准文本里抽出的术语 / 分类行"""

    __tablename__ = "eia_taxonomy_rows"
    __table_args__ = (
        UniqueConstraint("doc_code", "code", name="ux_tax_doc_code"),
        Index("ix_tax_doc_code", "doc_code"),
        Index("ix_tax_name", "name"),
    )

    id = Column(String(64), primary_key=True)
    doc_code = Column(String(128), nullable=False)
    unit_no = Column(String(64))
    chunk_id = Column(String(128))
    code = Column(String(64), nullable=False)
    name = Column(String(128))
    meaning = Column(Text)
    parent_code = Column(String(64))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class RegulationPdfExtractIndicator(Base):
    """直连抽取的限值候选行，核验通过后发布到 standard_indicators"""

    __tablename__ = "regulation_pdf_extract_indicators"
    __table_args__ = (
        UniqueConstraint("job_id", "table_id", "row_number"),
        Index("ix_rpexi_job_status", "job_id", "status"),
        Index("ix_rpexi_published", "published_indicator_id"),
    )

    id = Column(_BIGSERIAL, primary_key=True, autoincrement=True)
    job_id = Column(String(32), nullable=False)
    table_id = Column(BigInteger, nullable=False)
    row_number = Column(Integer, nullable=False)
    unit_no = Column(String(64), nullable=False, server_default="")
    pollutant = Column(String(128), nullable=False)
    metric = Column(String(128), nullable=False)
    limit_value = Column(Numeric, nullable=False)
    unit = Column(String(32), nullable=False, server_default="")
    condition = Column("condition", String(255), nullable=False, server_default="")
    category = Column(String(64), nullable=False, server_default="")
    period = Column(String(64), nullable=False, server_default="")
    page_numbers = Column(JSON_VALUE, nullable=False, server_default=text("'[]'"))
    status = Column(String(32), nullable=False, server_default="candidate")
    review_note = Column(Text)
    reviewed_by = Column(Text)
    reviewed_at = Column(DateTime(timezone=True))
    published_indicator_id = Column(String(64))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class StandardRegistryBatch(Base):
    """标准注册表（references/standards_index.json）的一次导入批次"""

    __tablename__ = "standard_registry_batches"

    batch_id = Column(String(32), primary_key=True)
    source_owner = Column(String(32), nullable=False, server_default="reference_file")
    source_path = Column(Text, nullable=False)
    source_version = Column(Text)
    source_generated = Column(Text)
    source_checksum = Column(CHAR(64), nullable=False, unique=True)
    standard_count = Column(Integer, nullable=False)
    limit_table_count = Column(Integer, nullable=False)
    imported_by = Column(Text, nullable=False)
    imported_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class StandardRegistryItem(Base):
    """标准注册表里的一个标准（canonical 行）"""

    __tablename__ = "standard_registry_items"
    __table_args__ = (
        Index("ix_std_registry_items_batch", "source_batch_id"),
        Index("ix_std_registry_items_tier", "tier"),
    )

    id = Column(_BIGSERIAL, primary_key=True, autoincrement=True)
    doc_code = Column(String(128), nullable=False, unique=True)
    title = Column(Text, nullable=False)
    role = Column(Text)
    chapters = Column(Text)
    tier = Column(String(32))
    needs_verification = Column(Boolean, nullable=False, server_default=false())
    verified = Column(Boolean, nullable=False, server_default=false())
    origin = Column(Text)
    domain = Column(String(32), nullable=False, server_default="eia")
    status = Column(String(32), nullable=False, server_default="active")
    source_batch_id = Column(String(32), nullable=False)
    source_path = Column(Text, nullable=False)
    source_checksum = Column(CHAR(64), nullable=False)
    imported_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class StandardRegistryLimitTable(Base):
    """标准注册表里的限值表定义（种子行）"""

    __tablename__ = "standard_registry_limit_tables"
    __table_args__ = (
        Index("ix_std_registry_limit_tables_code", "doc_code"),
        Index("ix_std_registry_limit_tables_batch", "source_batch_id"),
    )

    table_key = Column(String(128), primary_key=True)
    doc_code = Column(String(128), nullable=False)
    description = Column(Text)
    needs_verification = Column(Boolean, nullable=False, server_default=false())
    verified = Column(Boolean, nullable=False, server_default=false())
    seed_rows = Column(JSON_VALUE, nullable=False, server_default=text("'[]'"))
    source_batch_id = Column(String(32), nullable=False)
    source_path = Column(Text, nullable=False)
    source_checksum = Column(CHAR(64), nullable=False)
    imported_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
