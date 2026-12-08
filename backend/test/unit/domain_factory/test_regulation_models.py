"""法规库表结构契约：13 张表由 ORM 模型建表，与 0.7 线的手写 DDL 等价。

[pisuan-custom] 0.7 线用 extensions/regulation_library/models.py 里的 DDL 惰性建表，并有两条用例守着
「DDL 可重复执行、后加的列都在」。上游 0.8 的建表统一归 app-init 的 create_all，这里改为守：
- 全部表注册进 BusinessBase；
- 显式命名的索引与唯一约束和原 DDL 逐个一致（服务层用原生 SQL，靠名字之外更靠列与唯一性）；
- 原生 SQL 的 INSERT 省略带默认值的列时，数据库默认值生效（Python 端默认值对此不起作用）。

列级类型与默认值和原 DDL 的逐项对照另在真实 PostgreSQL 上做过（.wolf/migration-081/a3/verify_regulation_models.py）。
"""

import json

import pytest
from sqlalchemy import create_engine, text

from pisuan.infrastructure.postgres.models import BusinessBase, load_models

pytestmark = pytest.mark.unit

TABLES = (
    "standard_indicators",
    "regulation_enrich_runs",
    "regulation_extract_tables",
    "regulation_pdf_extract_jobs",
    "regulation_pdf_extract_pages",
    "regulation_pdf_extract_tables",
    "regulation_pdf_extract_clauses",
    "standard_indicator_reviews",
    "eia_taxonomy_rows",
    "regulation_pdf_extract_indicators",
    "standard_registry_batches",
    "standard_registry_items",
    "standard_registry_limit_tables",
)

# 原 DDL 里显式命名的索引与唯一约束：表名 → 名字 → (是否唯一, 列表达式)
NAMED_INDEXES = {
    "standard_indicators": {
        "idx_std_ind_doc_code": (False, "doc_code"),
        "idx_std_ind_pollutant": (False, "pollutant"),
        "ix_si_table_key": (False, "table_key"),
        "ix_si_review_state": (False, "review_state"),
        "ix_si_conflict_state": (False, "conflict_state"),
    },
    "regulation_enrich_runs": {
        "ix_rer_file_started": (False, "file_id, started_at DESC"),
        "ix_rer_kb_status": (False, "kb_id, status"),
        "ux_rer_task_id": (True, "task_id"),
    },
    "regulation_extract_tables": {
        "ux_ret_run_unit": (True, "run_id, unit_no"),
        "ix_ret_run_status": (False, "run_id, status"),
    },
    "regulation_pdf_extract_jobs": {
        "ix_rpex_job_kb_status": (False, "kb_id, status"),
        "ix_rpex_job_file": (False, "kb_id, file_id, started_at DESC"),
    },
    "regulation_pdf_extract_tables": {"ix_rpext_job_role": (False, "job_id, table_role")},
    "standard_indicator_reviews": {"ix_sir_indicator": (False, "indicator_id, created_at DESC")},
    "regulation_pdf_extract_indicators": {
        "ix_rpexi_job_status": (False, "job_id, status"),
        "ix_rpexi_published": (False, "published_indicator_id"),
    },
    "eia_taxonomy_rows": {
        "ix_tax_doc_code": (False, "doc_code"),
        "ix_tax_name": (False, "name"),
    },
    "standard_registry_items": {
        "ix_std_registry_items_batch": (False, "source_batch_id"),
        "ix_std_registry_items_tier": (False, "tier"),
    },
    "standard_registry_limit_tables": {
        "ix_std_registry_limit_tables_code": (False, "doc_code"),
        "ix_std_registry_limit_tables_batch": (False, "source_batch_id"),
    },
}

# 原 DDL 里的具名唯一约束（CONSTRAINT ... UNIQUE）：表名 → 名字 → 列组
NAMED_UNIQUE_CONSTRAINTS = {"eia_taxonomy_rows": {"ux_tax_doc_code": "doc_code, code"}}

# 原 DDL 里的列级 UNIQUE：表名 → 列
COLUMN_UNIQUE_FLAGS = {
    "regulation_enrich_runs": {"run_id"},
    "regulation_pdf_extract_jobs": {"task_id"},
    "standard_registry_batches": {"source_checksum"},
    "standard_registry_items": {"doc_code"},
}

# 原 DDL 里的匿名组合唯一约束（UNIQUE (…)）：表名 → 列组
UNIQUE_COLUMN_SETS = {
    "regulation_pdf_extract_clauses": {"job_id, page_number, clause_no"},
    "regulation_pdf_extract_indicators": {"job_id, table_id, row_number"},
}

# 原 DDL 用 ALTER 逐步补上的列（原测试专门守它们）
LATER_ADDED_INDICATOR_COLUMNS = {
    "category",
    "period",
    "verified_at",
    "verified_by",
    "source",
    "doc_name",
    "table_key",
    "page_row_id",
    "review_state",
    "review_note",
    "discarded_at",
    "discarded_by",
    "conflict_state",
    "conflict_values",
    "updated_at",
}


@pytest.fixture(scope="module")
def sqlite():
    engine = create_engine("sqlite://")
    BusinessBase.metadata.create_all(engine, tables=[BusinessBase.metadata.tables[name] for name in TABLES])
    return engine


def regulation_tables():
    load_models()
    return {name: BusinessBase.metadata.tables[name] for name in TABLES}


def expression_text(column):
    """列或列表达式（started_at DESC）的文本形式。"""
    return getattr(column, "text", None) or column.name


def test_all_regulation_tables_are_registered_models():
    tables = regulation_tables()
    assert set(tables) == set(TABLES)
    assert set(NAMED_INDEXES) | set(COLUMN_UNIQUE_FLAGS) | set(UNIQUE_COLUMN_SETS) <= set(TABLES)


def test_named_indexes_and_unique_constraints_match_the_original_ddl():
    for table_name, table in regulation_tables().items():
        expected_indexes = NAMED_INDEXES.get(table_name, {})
        actual = {
            index.name: (index.unique, ", ".join(expression_text(column) for column in index.expressions))
            for index in table.indexes
            if index.name in expected_indexes
        }
        assert actual == expected_indexes, table_name

        expected_named_unique = NAMED_UNIQUE_CONSTRAINTS.get(table_name, {})
        actual_named_unique = {
            constraint.name: ", ".join(column.name for column in constraint.columns)
            for constraint in table.constraints
            if constraint.__class__.__name__ == "UniqueConstraint" and constraint.name in expected_named_unique
        }
        assert actual_named_unique == expected_named_unique, table_name

        expected_flags = COLUMN_UNIQUE_FLAGS.get(table_name, set())
        actual_flags = {column.name for column in table.columns if column.unique}
        assert actual_flags == expected_flags, table_name

        # SQLAlchemy 把列级 unique 实现为匿名的表级 UniqueConstraint，与显式的匿名组合唯一混在同一处：
        # 期望的匿名约束 = 列级唯一的单列组 ∪ 原 DDL 的组合唯一列组
        expected_sets = set(expected_flags) | set(UNIQUE_COLUMN_SETS.get(table_name, set()))
        actual_sets = {
            ", ".join(column.name for column in constraint.columns)
            for constraint in table.constraints
            if constraint.__class__.__name__ == "UniqueConstraint" and not constraint.name
        }
        assert actual_sets == expected_sets, (table_name, actual_sets)


def test_later_added_indicator_columns_exist_with_server_defaults():
    table = regulation_tables()["standard_indicators"]
    assert LATER_ADDED_INDICATOR_COLUMNS <= set(table.columns.keys())
    defaults = {name: str(table.columns[name].server_default.arg) for name in ("source", "review_state", "conflict_state")}
    assert defaults == {"source": "enrich", "review_state": "active", "conflict_state": "none"}


def test_bigserial_keys_are_64_bit_autoincrement_on_postgres():
    """BIGSERIAL：PostgreSQL 上是 64 位自增主键；SQLite 上退回 INTEGER（SQLite 的自增由主键推导，无 SERIAL 字样）。"""
    from sqlalchemy.dialects import postgresql, sqlite
    from sqlalchemy.schema import CreateTable

    for table_name in (
        "regulation_enrich_runs",
        "regulation_extract_tables",
        "regulation_pdf_extract_tables",
        "regulation_pdf_extract_clauses",
        "standard_indicator_reviews",
        "regulation_pdf_extract_indicators",
        "standard_registry_items",
    ):
        table = regulation_tables()[table_name]
        id_column = table.columns["id"]
        assert id_column.primary_key and id_column.autoincrement is True, table_name
        ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
        assert "id BIGSERIAL NOT NULL" in ddl, ddl
        assert "id INTEGER NOT NULL" in str(CreateTable(table).compile(dialect=sqlite.dialect())), table_name


def insert_page(connection, page_number, markdown):
    connection.execute(
        text("INSERT INTO regulation_pdf_extract_pages (job_id, page_number, engine_id, markdown) VALUES ('j1', :page, 'rapid_ocr', :md)"),
        {"page": page_number, "md": markdown},
    )


def test_composite_primary_keys_and_unique_rows(sqlite):
    """页产物以 (job_id, page_number) 为主键；唯一约束真的拒绝重复行。"""
    with sqlite.begin() as connection:
        insert_page(connection, 1, "# 1")
        with pytest.raises(Exception, match="UNIQUE"):
            insert_page(connection, 1, "# again")
        insert_page(connection, 2, "# 2")
        connection.execute(text("INSERT INTO eia_taxonomy_rows (id, doc_code, code, name) VALUES ('t1', 'GB 1', '3.1', '术语')"))
        with pytest.raises(Exception, match="UNIQUE"):
            connection.execute(text("INSERT INTO eia_taxonomy_rows (id, doc_code, code, name) VALUES ('t2', 'GB 1', '3.1', '重复')"))


def as_json(value):
    return json.loads(value) if isinstance(value, str) else value


def test_raw_sql_inserts_get_database_defaults(sqlite):
    """服务层用原生 SQL 写表：省略的带默认值的列由数据库补齐，自增主键从 1 起。"""
    with sqlite.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO regulation_enrich_runs (run_id, kb_id, file_id, doc_code, status) VALUES ('r1', 'kb', 'f1', 'GB 1', 'queued')"
            )
        )
        run = dict(connection.execute(text("SELECT * FROM regulation_enrich_runs")).mappings().one())
        connection.execute(
            text(
                "INSERT INTO regulation_pdf_extract_jobs (job_id, kb_id, file_id, doc_code, engine_id, status)"
                " VALUES ('j1', 'kb', 'f1', 'GB 1', 'rapid_ocr', 'queued')"
            )
        )
        job = dict(connection.execute(text("SELECT * FROM regulation_pdf_extract_jobs")).mappings().one())
        connection.execute(
            text(
                "INSERT INTO regulation_pdf_extract_tables (job_id, page_numbers, unit_no, table_role, table_html)"
                " VALUES ('j1', '[1]', '5.1', 'limit', '<table></table>')"
            )
        )
        pdf_table = dict(connection.execute(text("SELECT * FROM regulation_pdf_extract_tables")).mappings().one())
        connection.execute(text("INSERT INTO standard_indicator_reviews (indicator_id, action, operator) VALUES ('i1', 'confirm', 'u')"))
        review = dict(connection.execute(text("SELECT * FROM standard_indicator_reviews")).mappings().one())
        connection.execute(text("INSERT INTO standard_indicators (id, doc_code, \"condition\") VALUES ('s1', 'GB 1', '二类区')"))
        indicator = dict(connection.execute(text("SELECT * FROM standard_indicators")).mappings().one())
        connection.execute(
            text(
                "INSERT INTO standard_registry_items (doc_code, title, source_batch_id, source_path, source_checksum)"
                " VALUES ('GB 1', 't', 'b', 'p', 'c')"
            )
        )
        item = dict(connection.execute(text("SELECT * FROM standard_registry_items")).mappings().one())
        connection.execute(
            text(
                "INSERT INTO standard_registry_limit_tables (table_key, doc_code, source_batch_id, source_path, source_checksum)"
                " VALUES ('k', 'GB 1', 'b', 'p', 'c')"
            )
        )
        limit_table = dict(connection.execute(text("SELECT * FROM standard_registry_limit_tables")).mappings().one())

    assert (run["id"], run["doc_type"], run["stage"], run["progress"], run["processed_tables"], run["total_tables"]) == (
        1,
        "technical_standard",
        "queued",
        0,
        0,
        0,
    )
    assert run["started_at"] and run["created_at"] and run["updated_at"]
    assert as_json(job["candidate_pages"]) == []
    assert (job["total_pages"], job["total_tables"], job["total_clauses"], job["progress"]) == (0, 0, 0, 0)
    assert job["started_at"] and job["updated_at"]
    assert (pdf_table["id"], pdf_table["title"], pdf_table["source_text"]) == (1, "", "")
    assert as_json(pdf_table["indicators"]) == [] and not pdf_table["continuation"] and pdf_table["row_count"] == 0
    assert review["id"] == 1 and as_json(review["before_values"]) == {} and as_json(review["after_values"]) == {} and review["created_at"]
    assert (indicator["condition"], indicator["source"], indicator["review_state"], indicator["conflict_state"]) == (
        "二类区",
        "enrich",
        "active",
        "none",
    )
    assert not item["needs_verification"] and not item["verified"]
    assert (item["domain"], item["status"]) == ("eia", "active") and item["imported_at"] and item["updated_at"]
    assert as_json(limit_table["seed_rows"]) == [] and not limit_table["verified"] and limit_table["imported_at"]
