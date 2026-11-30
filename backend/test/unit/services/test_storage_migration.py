from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from pisuan import storage_migration
from pisuan.storage_migrations.v071_workdirs import (
    V071ConversationBinding,
    V071WorkdirBinding,
    V071WorkdirMigrationPlan,
)


class _Session:
    def __init__(self, calls: list[object] | None = None):
        self.calls = calls

    async def execute(self, statement):
        if self.calls is not None:
            self.calls.append(("execute", str(statement)))

    async def commit(self):
        return None


@pytest.mark.asyncio
async def test_storage_migration_reads_legacy_schema_before_cutover(monkeypatch):
    calls: list[object] = []
    sessions = [_Session(), _Session(), _Session(calls), _Session()]

    @asynccontextmanager
    async def session_context():
        yield sessions.pop(0)

    manager = SimpleNamespace(
        initialize=lambda: calls.append("initialize"),
        schema_migration_lock=lambda: _async_context(calls, "schema_lock"),
        create_schema_version_table=lambda: _record(calls, "create_schema_version_table"),
        get_schema_versions=lambda: _async_value({}),
        upgrade_agent_resource_selection=lambda: _record(
            calls, f"version:business:{storage_migration.BUSINESS_SCHEMA_VERSION}"
        ),
        record_schema_version=lambda domain, version: _record(calls, f"version:{domain}:{version}"),
        create_business_tables=lambda: _record(calls, "create_business_tables"),
        upgrade_business_v9_to_v10=lambda: _async_value(None),  # [pisuan-custom] v10/v11 增量迁移在单测 fake 中空操作
        upgrade_business_v10_to_v11=lambda: _async_value(None),
        upgrade_business_v11_to_v12=lambda: _record(calls, "upgrade_v12"),  # [pisuan-custom] v12 判别力：删调用点必红
        upgrade_business_v12_to_v13=lambda: _record(calls, "upgrade_v13"),  # [pisuan-custom] v13 判别力：删调用点必红
        upgrade_business_v13_to_v14=lambda: _record(calls, "upgrade_v14"),  # [pisuan-custom] v14 判别力：删调用点必红
        upgrade_business_v14_to_v15=lambda: _record(calls, "upgrade_v15"),  # [pisuan-custom] v15 判别力：删调用点必红
        upgrade_business_v15_to_v16=lambda: _record(calls, "upgrade_v16"),  # [pisuan-custom] v16 判别力：删调用点必红
        upgrade_business_v16_to_v17=lambda: _record(calls, "upgrade_v17"),  # [pisuan-custom] v17 判别力：删调用点必红
        upgrade_business_v17_to_v18=lambda: _record(calls, "upgrade_v18"),  # [pisuan-custom] v18 判别力：删调用点必红
        upgrade_business_v18_to_v19=lambda: _record(calls, "upgrade_v19"),  # [pisuan-custom] v19 判别力：删调用点必红
        upgrade_business_v19_to_v20=lambda: _record(calls, "upgrade_v20"),  # [pisuan-custom] v20 判别力：删调用点必红
        upgrade_business_v20_to_v21=lambda: _record(calls, "upgrade_v21"),
        upgrade_business_v21_to_v22=lambda: _record(calls, "upgrade_v22"),
        upgrade_business_v22_to_v23=lambda: _record(calls, "upgrade_v23"),
        upgrade_business_v23_to_v24=lambda: _record(calls, "upgrade_v24"),
        upgrade_business_v24_to_v25=lambda: _record(calls, "upgrade_v25"),
        create_knowledge_tables=lambda: _record(calls, "create_knowledge_tables"),
        ensure_business_schema=lambda: _record(calls, "ensure_business_schema"),
        ensure_knowledge_schema=lambda: _record(calls, "ensure_knowledge_schema"),
        setup_langgraph_checkpointer=lambda: _record(calls, "setup_langgraph_checkpointer"),
        get_async_session_context=session_context,
        close=lambda: _record(calls, "close"),
    )
    workdirs = (V071WorkdirBinding("workdir-1", "user-1"),)
    conversations = (V071ConversationBinding("thread-1", "user-1", "workdir-1"),)

    async def read_bindings(_db):
        calls.append("read_v071_workdir_plan")
        return V071WorkdirMigrationPlan(True, workdirs, conversations)

    monkeypatch.setattr(storage_migration, "pg_manager", manager)
    monkeypatch.setattr(storage_migration, "read_v071_workdir_plan", read_bindings)
    monkeypatch.setattr(storage_migration, "_require_quiescence_proof", lambda: calls.append("proof"))
    monkeypatch.setattr(
        storage_migration,
        "_converge_database_state",
        lambda *, fail_nonterminal_runs: _record(calls, f"converge:{fail_nonterminal_runs}"),
    )
    monkeypatch.setattr(
        storage_migration,
        "import_v071_workdirs",
        lambda actual_workdirs, actual_conversations: calls.append(("import", actual_workdirs, actual_conversations)),
    )
    monkeypatch.setattr(storage_migration, "rewrite_v071_workdir_paths", lambda _db: _record(calls, "rewrite"))
    monkeypatch.setattr(storage_migration, "verify_workdir_bindings", lambda _db: _record(calls, "verify"))
    monkeypatch.setattr(
        storage_migration,
        "cleanup_v071_thread_sources",
        lambda actual_conversations: calls.append(("cleanup", actual_conversations)),
    )
    monkeypatch.setattr(storage_migration, "migrate_shared_skills", lambda _db: _record(calls, "skills"))
    monkeypatch.setattr(storage_migration, "mark_v071_skills_migrated", lambda: calls.append("mark_skills"))
    monkeypatch.setattr(
        storage_migration,
        "migrate_runtime_storage_identity",
        lambda: calls.append("runtime_identity"),
    )
    monkeypatch.setattr(storage_migration, "_legacy_skill_roots_exist", lambda: False)
    monkeypatch.setattr(storage_migration, "_legacy_system_config_exists", lambda: False)
    monkeypatch.setattr(storage_migration, "runtime_storage_requires_quiescence", lambda: True)

    await storage_migration.main()

    assert calls.index("read_v071_workdir_plan") < calls.index("ensure_business_schema")
    assert calls.index("proof") < calls.index(("import", workdirs, conversations))
    assert calls.index(("import", workdirs, conversations)) < calls.index("ensure_business_schema")
    assert calls.index("verify") < calls.index(("cleanup", conversations))
    assert calls.index("mark_skills") < calls.index("runtime_identity")
    assert calls[-1] == "close"


@pytest.mark.asyncio
async def test_storage_migration_rejects_v071_schema_without_quiescence_proof(monkeypatch, tmp_path):
    calls: list[str] = []

    @asynccontextmanager
    async def session_context():
        yield _Session()

    manager = SimpleNamespace(
        initialize=lambda: None,
        schema_migration_lock=lambda: _async_context(calls, "schema_lock"),
        create_schema_version_table=lambda: _record(calls, "create_schema_version_table"),
        get_schema_versions=lambda: _async_value({}),
        upgrade_agent_resource_selection=lambda: _record(
            calls, f"version:business:{storage_migration.BUSINESS_SCHEMA_VERSION}"
        ),
        record_schema_version=lambda domain, version: _record(calls, f"version:{domain}:{version}"),
        create_business_tables=lambda: _record(calls, "create"),
        upgrade_business_v9_to_v10=lambda: _async_value(None),  # [pisuan-custom] v10/v11 增量迁移在单测 fake 中空操作
        upgrade_business_v10_to_v11=lambda: _async_value(None),
        upgrade_business_v11_to_v12=lambda: _record(calls, "upgrade_v12"),  # [pisuan-custom] v12 判别力：删调用点必红
        upgrade_business_v12_to_v13=lambda: _record(calls, "upgrade_v13"),  # [pisuan-custom] v13 判别力：删调用点必红
        upgrade_business_v13_to_v14=lambda: _record(calls, "upgrade_v14"),  # [pisuan-custom] v14 判别力：删调用点必红
        upgrade_business_v14_to_v15=lambda: _record(calls, "upgrade_v15"),  # [pisuan-custom] v15 判别力：删调用点必红
        upgrade_business_v15_to_v16=lambda: _record(calls, "upgrade_v16"),  # [pisuan-custom] v16 判别力：删调用点必红
        upgrade_business_v16_to_v17=lambda: _record(calls, "upgrade_v17"),  # [pisuan-custom] v17 判别力：删调用点必红
        upgrade_business_v17_to_v18=lambda: _record(calls, "upgrade_v18"),  # [pisuan-custom] v18 判别力：删调用点必红
        upgrade_business_v18_to_v19=lambda: _record(calls, "upgrade_v19"),  # [pisuan-custom] v19 判别力：删调用点必红
        upgrade_business_v19_to_v20=lambda: _record(calls, "upgrade_v20"),  # [pisuan-custom] v20 判别力：删调用点必红
        upgrade_business_v20_to_v21=lambda: _record(calls, "upgrade_v21"),
        upgrade_business_v21_to_v22=lambda: _record(calls, "upgrade_v22"),
        upgrade_business_v22_to_v23=lambda: _record(calls, "upgrade_v23"),
        upgrade_business_v23_to_v24=lambda: _record(calls, "upgrade_v24"),
        upgrade_business_v24_to_v25=lambda: _record(calls, "upgrade_v25"),
        create_knowledge_tables=lambda: _record(calls, "create_knowledge"),
        ensure_business_schema=lambda: _record(calls, "schema"),
        ensure_knowledge_schema=lambda: _record(calls, "knowledge_schema"),
        setup_langgraph_checkpointer=lambda: _record(calls, "checkpoint"),
        get_async_session_context=session_context,
        close=lambda: _record(calls, "close"),
    )
    monkeypatch.setattr(storage_migration, "pg_manager", manager)
    monkeypatch.setattr(
        storage_migration,
        "read_v071_workdir_plan",
        lambda _db: _async_value(V071WorkdirMigrationPlan(True, (), ())),
    )
    monkeypatch.setattr(storage_migration, "_legacy_skill_roots_exist", lambda: False)
    monkeypatch.setattr(storage_migration, "_legacy_system_config_exists", lambda: False)
    monkeypatch.setattr(storage_migration, "runtime_storage_requires_quiescence", lambda: False)
    monkeypatch.setenv("PISUAN_STORAGE_MIGRATION_QUIESCENCE_FILE", str(tmp_path / "missing"))
    monkeypatch.delenv("PISUAN_STORAGE_MIGRATION_QUIESCENCE_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="migrate-storage.sh"):
        await storage_migration.main()

    assert calls == ["schema_lock", "close"]


@pytest.mark.asyncio
async def test_current_schema_skips_schema_ddl(monkeypatch):
    calls: list[str] = []
    sessions = [_Session(), _Session(), _Session()]

    @asynccontextmanager
    async def session_context():
        yield sessions.pop(0)

    manager = SimpleNamespace(
        initialize=lambda: calls.append("initialize"),
        schema_migration_lock=lambda: _async_context(calls, "schema_lock"),
        create_schema_version_table=lambda: _record(calls, "create_schema_version_table"),
        get_schema_versions=lambda: _async_value(
            {
                "business": storage_migration.BUSINESS_SCHEMA_VERSION,
                "knowledge": storage_migration.KNOWLEDGE_SCHEMA_VERSION,
            }
        ),
        upgrade_agent_resource_selection=lambda: _record(
            calls, f"version:business:{storage_migration.BUSINESS_SCHEMA_VERSION}"
        ),
        record_schema_version=lambda domain, version: _record(calls, f"version:{domain}:{version}"),
        create_business_tables=lambda: _record(calls, "create_business"),
        upgrade_business_v9_to_v10=lambda: _async_value(None),  # [pisuan-custom] v10/v11 增量迁移在单测 fake 中空操作
        upgrade_business_v10_to_v11=lambda: _async_value(None),
        upgrade_business_v11_to_v12=lambda: _record(calls, "upgrade_v12"),  # [pisuan-custom] v12 判别力：删调用点必红
        upgrade_business_v12_to_v13=lambda: _record(calls, "upgrade_v13"),  # [pisuan-custom] v13 判别力：删调用点必红
        upgrade_business_v13_to_v14=lambda: _record(calls, "upgrade_v14"),  # [pisuan-custom] v14 判别力：删调用点必红
        upgrade_business_v14_to_v15=lambda: _record(calls, "upgrade_v15"),  # [pisuan-custom] v15 判别力：删调用点必红
        upgrade_business_v15_to_v16=lambda: _record(calls, "upgrade_v16"),  # [pisuan-custom] v16 判别力：删调用点必红
        upgrade_business_v16_to_v17=lambda: _record(calls, "upgrade_v17"),  # [pisuan-custom] v17 判别力：删调用点必红
        upgrade_business_v17_to_v18=lambda: _record(calls, "upgrade_v18"),  # [pisuan-custom] v18 判别力：删调用点必红
        upgrade_business_v18_to_v19=lambda: _record(calls, "upgrade_v19"),  # [pisuan-custom] v19 判别力：删调用点必红
        upgrade_business_v19_to_v20=lambda: _record(calls, "upgrade_v20"),  # [pisuan-custom] v20 判别力：删调用点必红
        upgrade_business_v20_to_v21=lambda: _record(calls, "upgrade_v21"),
        upgrade_business_v21_to_v22=lambda: _record(calls, "upgrade_v22"),
        upgrade_business_v22_to_v23=lambda: _record(calls, "upgrade_v23"),
        upgrade_business_v23_to_v24=lambda: _record(calls, "upgrade_v24"),
        upgrade_business_v24_to_v25=lambda: _record(calls, "upgrade_v25"),
        create_knowledge_tables=lambda: _record(calls, "create_knowledge"),
        ensure_business_schema=lambda: _record(calls, "business_schema"),
        ensure_knowledge_schema=lambda: _record(calls, "knowledge_schema"),
        setup_langgraph_checkpointer=lambda: _record(calls, "checkpoint"),
        get_async_session_context=session_context,
        close=lambda: _record(calls, "close"),
    )
    monkeypatch.setattr(storage_migration, "pg_manager", manager)
    monkeypatch.setattr(
        storage_migration,
        "read_v071_workdir_plan",
        lambda _db: _async_value(V071WorkdirMigrationPlan(False, (), ())),
    )
    monkeypatch.setattr(storage_migration, "_legacy_skill_roots_exist", lambda: False)
    monkeypatch.setattr(storage_migration, "_legacy_system_config_exists", lambda: False)
    monkeypatch.setattr(storage_migration, "runtime_storage_requires_quiescence", lambda: False)
    monkeypatch.setattr(
        storage_migration,
        "_converge_database_state",
        lambda *, fail_nonterminal_runs: _record(calls, f"converge:{fail_nonterminal_runs}"),
    )
    monkeypatch.setattr(storage_migration, "migrate_shared_skills", lambda _db: _record(calls, "skills"))
    monkeypatch.setattr(storage_migration, "mark_v071_skills_migrated", lambda: calls.append("mark_skills"))
    monkeypatch.setattr(storage_migration, "migrate_runtime_storage_identity", lambda: calls.append("runtime_identity"))

    await storage_migration.main()

    assert {
        "create_business",
        "create_knowledge",
        "business_schema",
        "knowledge_schema",
        "checkpoint",
        f"version:business:{storage_migration.BUSINESS_SCHEMA_VERSION}",
        f"version:knowledge:{storage_migration.KNOWLEDGE_SCHEMA_VERSION}",
    }.isdisjoint(calls)
    assert "converge:False" in calls


@pytest.mark.asyncio
@pytest.mark.parametrize("unsupported_version", [1, 3, 4, 5, 6, storage_migration.BUSINESS_SCHEMA_VERSION + 1])
async def test_main_rejects_unsupported_business_schema_before_ddl(monkeypatch, unsupported_version: int):
    calls: list[str] = []

    @asynccontextmanager
    async def session_context():
        yield _Session()

    manager = SimpleNamespace(
        initialize=lambda: calls.append("initialize"),
        schema_migration_lock=lambda: _async_context(calls, "schema_lock"),
        create_schema_version_table=lambda: _record(calls, "create_schema_version_table"),
        get_schema_versions=lambda: _async_value(
            {"business": unsupported_version, "knowledge": storage_migration.KNOWLEDGE_SCHEMA_VERSION}
        ),
        get_async_session_context=session_context,
        close=lambda: _record(calls, "close"),
    )
    monkeypatch.setattr(storage_migration, "pg_manager", manager)
    monkeypatch.setattr(
        storage_migration,
        "read_v071_workdir_plan",
        lambda _db: _async_value(V071WorkdirMigrationPlan(False, (), ())),
    )
    monkeypatch.setattr(storage_migration, "_legacy_skill_roots_exist", lambda: False)
    monkeypatch.setattr(storage_migration, "_legacy_system_config_exists", lambda: False)
    monkeypatch.setattr(storage_migration, "runtime_storage_requires_quiescence", lambda: False)

    with pytest.raises(RuntimeError, match=f"Unsupported business schema version: {unsupported_version}"):
        await storage_migration.main()

    assert calls == ["initialize", "schema_lock", "create_schema_version_table", "close"]


@pytest.mark.asyncio
@pytest.mark.parametrize("business_version", [2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23])
async def test_supported_legacy_business_schema_is_converged_and_versioned_as_current(monkeypatch, business_version):
    calls: list[str] = []
    sessions = [_Session(), _Session(), _Session()]

    @asynccontextmanager
    async def session_context():
        yield sessions.pop(0)

    manager = SimpleNamespace(
        initialize=lambda: calls.append("initialize"),
        schema_migration_lock=lambda: _async_context(calls, "schema_lock"),
        create_schema_version_table=lambda: _record(calls, "create_schema_version_table"),
        get_schema_versions=lambda: _async_value(
            {"business": business_version, "knowledge": storage_migration.KNOWLEDGE_SCHEMA_VERSION}
        ),
        upgrade_agent_resource_selection=lambda: _record(
            calls, f"version:business:{storage_migration.BUSINESS_SCHEMA_VERSION}"
        ),
        record_schema_version=lambda domain, version: _record(calls, f"version:{domain}:{version}"),
        create_business_tables=lambda: _record(calls, "create_business"),
        upgrade_business_v9_to_v10=lambda: _async_value(None),  # [pisuan-custom] v10/v11 增量迁移在单测 fake 中空操作
        upgrade_business_v10_to_v11=lambda: _async_value(None),
        upgrade_business_v11_to_v12=lambda: _record(calls, "upgrade_v12"),  # [pisuan-custom] v12 判别力：删调用点必红
        upgrade_business_v12_to_v13=lambda: _record(calls, "upgrade_v13"),  # [pisuan-custom] v13 判别力：删调用点必红
        upgrade_business_v13_to_v14=lambda: _record(calls, "upgrade_v14"),  # [pisuan-custom] v14 判别力：删调用点必红
        upgrade_business_v14_to_v15=lambda: _record(calls, "upgrade_v15"),  # [pisuan-custom] v15 判别力：删调用点必红
        upgrade_business_v15_to_v16=lambda: _record(calls, "upgrade_v16"),  # [pisuan-custom] v16 判别力：删调用点必红
        upgrade_business_v16_to_v17=lambda: _record(calls, "upgrade_v17"),  # [pisuan-custom] v17 判别力：删调用点必红
        upgrade_business_v17_to_v18=lambda: _record(calls, "upgrade_v18"),  # [pisuan-custom] v18 判别力：删调用点必红
        upgrade_business_v18_to_v19=lambda: _record(calls, "upgrade_v19"),  # [pisuan-custom] v19 判别力：删调用点必红
        upgrade_business_v19_to_v20=lambda: _record(calls, "upgrade_v20"),  # [pisuan-custom] v20 判别力：删调用点必红
        upgrade_business_v20_to_v21=lambda: _record(calls, "upgrade_v21"),
        upgrade_business_v21_to_v22=lambda: _record(calls, "upgrade_v22"),
        upgrade_business_v22_to_v23=lambda: _record(calls, "upgrade_v23"),
        upgrade_business_v23_to_v24=lambda: _record(calls, "upgrade_v24"),
        upgrade_business_v24_to_v25=lambda: _record(calls, "upgrade_v25"),
        create_knowledge_tables=lambda: _record(calls, "create_knowledge"),
        ensure_business_schema=lambda: _record(calls, "business_schema"),
        ensure_knowledge_schema=lambda: _record(calls, "knowledge_schema"),
        setup_langgraph_checkpointer=lambda: _record(calls, "checkpoint"),
        get_async_session_context=session_context,
        close=lambda: _record(calls, "close"),
    )
    monkeypatch.setattr(storage_migration, "pg_manager", manager)
    monkeypatch.setattr(
        storage_migration,
        "read_v071_workdir_plan",
        lambda _db: _async_value(V071WorkdirMigrationPlan(False, (), ())),
    )
    monkeypatch.setattr(storage_migration, "_legacy_skill_roots_exist", lambda: False)
    monkeypatch.setattr(storage_migration, "_legacy_system_config_exists", lambda: False)
    monkeypatch.setattr(storage_migration, "runtime_storage_requires_quiescence", lambda: False)
    monkeypatch.setattr(
        storage_migration,
        "_converge_database_state",
        lambda *, fail_nonterminal_runs: _record(calls, f"converge:{fail_nonterminal_runs}"),
    )
    monkeypatch.setattr(storage_migration, "migrate_shared_skills", lambda _db: _record(calls, "skills"))
    monkeypatch.setattr(storage_migration, "mark_v071_skills_migrated", lambda: calls.append("mark_skills"))
    monkeypatch.setattr(storage_migration, "migrate_runtime_storage_identity", lambda: calls.append("runtime_identity"))

    await storage_migration.main()

    assert ("business_schema" in calls) is (business_version in {2, 7})
    # [pisuan-custom] v12~v20：任一存量档位都必须穿过对应增量迁移（删 main 调用点即红；
    # 增量仅在 ≤ 前一档触发：v12 在 ≤11、v13 在 ≤12、…、v18 在 ≤17、v19 在 ≤18、v20 在 ≤19）
    assert ("upgrade_v12" in calls) is (business_version in {2, 7, 8, 9, 10, 11})
    assert ("upgrade_v13" in calls) is (business_version in {2, 7, 8, 9, 10, 11, 12})
    assert ("upgrade_v14" in calls) is (business_version in {2, 7, 8, 9, 10, 11, 12, 13})
    assert ("upgrade_v15" in calls) is (business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14})
    assert ("upgrade_v16" in calls) is (business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15})
    assert ("upgrade_v17" in calls) is (business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16})
    assert ("upgrade_v18" in calls) is (business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17})
    assert ("upgrade_v19" in calls) is (business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18})
    assert ("upgrade_v20" in calls) is (business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19})
    assert ("upgrade_v21" in calls) is (business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20})
    assert ("upgrade_v22" in calls) is (
        business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21}
    )
    assert ("upgrade_v23" in calls) is (
        business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22}
    )
    assert ("upgrade_v24" in calls) is (
        business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23}
    )
    assert ("upgrade_v25" in calls) is (
        business_version in {2, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24}
    )
    # v9/v10/v11 来源库已在各自增量迁移中写过版本，只有 ≤8 档经 resource_selection 重写为当前版本
    assert (f"version:business:{storage_migration.BUSINESS_SCHEMA_VERSION}" in calls) is (business_version in {2, 7, 8})
    assert {"create_business", "checkpoint", "knowledge_schema"}.isdisjoint(calls)


@pytest.mark.asyncio
async def test_failed_business_migration_does_not_record_version(monkeypatch):
    calls: list[str] = []

    @asynccontextmanager
    async def session_context():
        yield _Session()

    async def fail_checkpoint_setup():
        calls.append("checkpoint")
        raise RuntimeError("broken checkpoint migration")

    manager = SimpleNamespace(
        initialize=lambda: calls.append("initialize"),
        schema_migration_lock=lambda: _async_context(calls, "schema_lock"),
        create_schema_version_table=lambda: _record(calls, "create_schema_version_table"),
        get_schema_versions=lambda: _async_value({}),
        upgrade_agent_resource_selection=lambda: _record(
            calls, f"version:business:{storage_migration.BUSINESS_SCHEMA_VERSION}"
        ),
        record_schema_version=lambda domain, version: _record(calls, f"version:{domain}:{version}"),
        create_business_tables=lambda: _record(calls, "create_business"),
        upgrade_business_v9_to_v10=lambda: _async_value(None),  # [pisuan-custom] v10/v11 增量迁移在单测 fake 中空操作
        upgrade_business_v10_to_v11=lambda: _async_value(None),
        upgrade_business_v11_to_v12=lambda: _record(calls, "upgrade_v12"),  # [pisuan-custom] v12 判别力：删调用点必红
        upgrade_business_v12_to_v13=lambda: _record(calls, "upgrade_v13"),  # [pisuan-custom] v13 判别力：删调用点必红
        upgrade_business_v13_to_v14=lambda: _record(calls, "upgrade_v14"),  # [pisuan-custom] v14 判别力：删调用点必红
        upgrade_business_v14_to_v15=lambda: _record(calls, "upgrade_v15"),  # [pisuan-custom] v15 判别力：删调用点必红
        upgrade_business_v15_to_v16=lambda: _record(calls, "upgrade_v16"),  # [pisuan-custom] v16 判别力：删调用点必红
        upgrade_business_v16_to_v17=lambda: _record(calls, "upgrade_v17"),  # [pisuan-custom] v17 判别力：删调用点必红
        upgrade_business_v17_to_v18=lambda: _record(calls, "upgrade_v18"),  # [pisuan-custom] v18 判别力：删调用点必红
        upgrade_business_v18_to_v19=lambda: _record(calls, "upgrade_v19"),  # [pisuan-custom] v19 判别力：删调用点必红
        upgrade_business_v19_to_v20=lambda: _record(calls, "upgrade_v20"),  # [pisuan-custom] v20 判别力：删调用点必红
        upgrade_business_v20_to_v21=lambda: _record(calls, "upgrade_v21"),
        upgrade_business_v21_to_v22=lambda: _record(calls, "upgrade_v22"),
        upgrade_business_v22_to_v23=lambda: _record(calls, "upgrade_v23"),
        upgrade_business_v23_to_v24=lambda: _record(calls, "upgrade_v24"),
        upgrade_business_v24_to_v25=lambda: _record(calls, "upgrade_v25"),
        create_knowledge_tables=lambda: _record(calls, "create_knowledge"),
        ensure_business_schema=lambda: _record(calls, "business_schema"),
        ensure_knowledge_schema=lambda: _record(calls, "knowledge_schema"),
        setup_langgraph_checkpointer=fail_checkpoint_setup,
        get_async_session_context=session_context,
        close=lambda: _record(calls, "close"),
    )
    monkeypatch.setattr(storage_migration, "pg_manager", manager)
    monkeypatch.setattr(
        storage_migration,
        "read_v071_workdir_plan",
        lambda _db: _async_value(V071WorkdirMigrationPlan(False, (), ())),
    )
    monkeypatch.setattr(storage_migration, "_legacy_skill_roots_exist", lambda: False)
    monkeypatch.setattr(storage_migration, "_legacy_system_config_exists", lambda: False)
    monkeypatch.setattr(storage_migration, "runtime_storage_requires_quiescence", lambda: False)

    with pytest.raises(RuntimeError, match="broken checkpoint migration"):
        await storage_migration.main()

    assert "business_schema" in calls
    assert f"version:business:{storage_migration.BUSINESS_SCHEMA_VERSION}" not in calls
    assert "create_knowledge" not in calls
    assert calls[-1] == "close"


@pytest.mark.asyncio
async def test_current_schema_does_not_rewrite_workdir_data(monkeypatch):
    calls: list[str] = []
    sessions = [_Session(), _Session(), _Session()]

    @asynccontextmanager
    async def session_context():
        yield sessions.pop(0)

    manager = SimpleNamespace(
        initialize=lambda: calls.append("initialize"),
        schema_migration_lock=lambda: _async_context(calls, "schema_lock"),
        create_schema_version_table=lambda: _record(calls, "create_schema_version_table"),
        get_schema_versions=lambda: _async_value({}),
        upgrade_agent_resource_selection=lambda: _record(
            calls, f"version:business:{storage_migration.BUSINESS_SCHEMA_VERSION}"
        ),
        record_schema_version=lambda domain, version: _record(calls, f"version:{domain}:{version}"),
        create_business_tables=lambda: _record(calls, "create"),
        upgrade_business_v9_to_v10=lambda: _async_value(None),  # [pisuan-custom] v10/v11 增量迁移在单测 fake 中空操作
        upgrade_business_v10_to_v11=lambda: _async_value(None),
        upgrade_business_v11_to_v12=lambda: _record(calls, "upgrade_v12"),  # [pisuan-custom] v12 判别力：删调用点必红
        upgrade_business_v12_to_v13=lambda: _record(calls, "upgrade_v13"),  # [pisuan-custom] v13 判别力：删调用点必红
        upgrade_business_v13_to_v14=lambda: _record(calls, "upgrade_v14"),  # [pisuan-custom] v14 判别力：删调用点必红
        upgrade_business_v14_to_v15=lambda: _record(calls, "upgrade_v15"),  # [pisuan-custom] v15 判别力：删调用点必红
        upgrade_business_v15_to_v16=lambda: _record(calls, "upgrade_v16"),  # [pisuan-custom] v16 判别力：删调用点必红
        upgrade_business_v16_to_v17=lambda: _record(calls, "upgrade_v17"),  # [pisuan-custom] v17 判别力：删调用点必红
        upgrade_business_v17_to_v18=lambda: _record(calls, "upgrade_v18"),  # [pisuan-custom] v18 判别力：删调用点必红
        upgrade_business_v18_to_v19=lambda: _record(calls, "upgrade_v19"),  # [pisuan-custom] v19 判别力：删调用点必红
        upgrade_business_v19_to_v20=lambda: _record(calls, "upgrade_v20"),  # [pisuan-custom] v20 判别力：删调用点必红
        upgrade_business_v20_to_v21=lambda: _record(calls, "upgrade_v21"),
        upgrade_business_v21_to_v22=lambda: _record(calls, "upgrade_v22"),
        upgrade_business_v22_to_v23=lambda: _record(calls, "upgrade_v23"),
        upgrade_business_v23_to_v24=lambda: _record(calls, "upgrade_v24"),
        upgrade_business_v24_to_v25=lambda: _record(calls, "upgrade_v25"),
        create_knowledge_tables=lambda: _record(calls, "create_knowledge"),
        ensure_business_schema=lambda: _record(calls, "schema"),
        ensure_knowledge_schema=lambda: _record(calls, "knowledge_schema"),
        setup_langgraph_checkpointer=lambda: _record(calls, "checkpoint"),
        get_async_session_context=session_context,
        close=lambda: _record(calls, "close"),
    )
    monkeypatch.setattr(storage_migration, "pg_manager", manager)
    monkeypatch.setattr(
        storage_migration,
        "read_v071_workdir_plan",
        lambda _db: _async_value(V071WorkdirMigrationPlan(False, (), ())),
    )
    monkeypatch.setattr(storage_migration, "_legacy_skill_roots_exist", lambda: False)
    monkeypatch.setattr(storage_migration, "_legacy_system_config_exists", lambda: False)
    monkeypatch.setattr(storage_migration, "runtime_storage_requires_quiescence", lambda: False)
    monkeypatch.setattr(
        storage_migration,
        "_converge_database_state",
        lambda *, fail_nonterminal_runs: _record(calls, f"converge:{fail_nonterminal_runs}"),
    )
    monkeypatch.setattr(storage_migration, "import_v071_workdirs", lambda *_args: calls.append("import"))
    monkeypatch.setattr(storage_migration, "rewrite_v071_workdir_paths", lambda _db: _record(calls, "rewrite"))
    monkeypatch.setattr(storage_migration, "verify_workdir_bindings", lambda _db: _record(calls, "verify"))
    monkeypatch.setattr(storage_migration, "cleanup_v071_thread_sources", lambda *_args: calls.append("cleanup"))
    monkeypatch.setattr(storage_migration, "migrate_shared_skills", lambda _db: _record(calls, "skills"))
    monkeypatch.setattr(storage_migration, "mark_v071_skills_migrated", lambda: calls.append("mark_skills"))
    monkeypatch.setattr(
        storage_migration,
        "migrate_runtime_storage_identity",
        lambda: calls.append("runtime_identity"),
    )

    await storage_migration.main()

    assert "converge:False" in calls
    assert "schema" in calls
    assert "skills" in calls
    assert "runtime_identity" in calls
    assert {"import", "rewrite", "verify", "cleanup"}.isdisjoint(calls)


def test_personal_workspace_skills_never_trigger_shared_skill_migration(monkeypatch, tmp_path):
    personal_skill = tmp_path / "user-data/shared/user-1/workspace/agents/skills/notes"
    personal_skill.mkdir(parents=True)
    monkeypatch.setattr(storage_migration, "get_legacy_storage_dir", lambda: tmp_path / "legacy")
    monkeypatch.setattr(storage_migration, "v071_skill_migration_completed", lambda: False)

    assert storage_migration._legacy_skill_roots_exist() is False


def test_v22_business_schema_version_and_attribution_isolation_registered():
    """v22：版本升至 22，模板/大纲/事实归属隔离契约就位。"""
    from pisuan.storage.postgres.models_domain_factory import Base as DomainFactoryBase
    from pisuan.storage.postgres.models_domain_factory import EiaLimitExtractRow, EiaLimitTableRegistry

    from pisuan.storage.postgres.models_domain_factory import (
        DomainFactoryLearnedTemplate,
        DomainFactoryOutline,
        DomainFactoryRegionalFact,
    )

    assert storage_migration.BUSINESS_SCHEMA_VERSION == 25
    assert hasattr(storage_migration.pg_manager, "upgrade_business_v20_to_v21")
    assert hasattr(storage_migration.pg_manager, "upgrade_business_v21_to_v22")
    assert hasattr(storage_migration.pg_manager, "upgrade_business_v24_to_v25")
    assert "domain_factory_kb_attributions" in DomainFactoryBase.metadata.tables
    assert "attribution" in DomainFactoryLearnedTemplate.__table__.c
    assert "attribution" in DomainFactoryOutline.__table__.c
    assert "kb_id" in DomainFactoryRegionalFact.__table__.c
    assert "attribution" in DomainFactoryRegionalFact.__table__.c
    assert "uq_dflt_domain_rt_chapter_sig_attr" in {
        constraint.name for constraint in DomainFactoryLearnedTemplate.__table__.constraints
    }
    assert "uq_dfo_domain_rt_key_attr" in {constraint.name for constraint in DomainFactoryOutline.__table__.constraints}
    assert {EiaLimitExtractRow.__tablename__, EiaLimitTableRegistry.__tablename__} <= set(
        DomainFactoryBase.metadata.tables
    )


@asynccontextmanager
async def _async_context(calls: list[object], value: str):
    calls.append(value)
    yield


async def _record(calls: list[object], value: str) -> None:
    calls.append(value)


async def _async_value(value):
    return value
