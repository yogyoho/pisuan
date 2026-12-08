"""领域工厂的知识查询工具：注册方式、图谱优先与数据库回退、知识库范围校验。

[pisuan-custom] 来自 localized 的 test_domain_factory_tools.py、test_graph_fallback_visibility.py
与 test_tools.py 里的 D5 用例。上游 0.8 起会话的知识库范围可以是 "all"，范围判定改为
「当前用户权限 ∩ 会话选择」，这里补了对应的用例。
"""

import asyncio
import importlib
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError

import pisuan.modules.domain_factory.services.graph_query_service as gqs_mod
import pisuan.modules.extensions.tools.domain_factory_tools as tools_mod
from test.unit.support.domain_factory_tools import DEFAULT_WORLD, make_runtime, patch_visible_knowledge_bases
from pisuan.modules.domain_factory.repositories.domain_factory_repository import GENERAL_DOMAIN_CODE
from pisuan.modules.extensions.tools.catalog import (
    get_tool_instances_by_category,
    get_tool_metadata,
)
from pisuan.modules.extensions.tools.registry import get_all_tool_instances, get_extra_metadata

pytestmark = pytest.mark.unit

DOMAIN_TOOL_NAMES = (
    "get_chapter_outline",
    "list_report_types",
    "list_chapter_keys",
    "list_leaf_sections",
    "get_templates",
    "create_report",
    "get_report",
    "set_pps_param",
    "save_chapter",
    "assemble_report",
    "calculate_a_value",
    "calculate_water_capacity",
    "lookup_subsidence_params",
    "lookup_regional_fact",
)


@pytest.fixture(autouse=True)
async def _drain_usage_tracking():
    """取用埋点是 fire-and-forget，用例结束前收尾，避免任务越过 monkeypatch 的还原。"""
    yield
    await asyncio.gather(*list(tools_mod._tracking_tasks), return_exceptions=True)


def _scoped_repo(**methods):
    defaults = {"get_kb_attribution": AsyncMock(return_value={"bound": True, "mixed": False, "attribution": "attr"})}
    return AsyncMock(**{**defaults, **methods})


def _graph_service(monkeypatch, **methods):
    """替身 GraphQueryService；返回值给的是异常实例时，表示一调用就抛出。"""
    svc = MagicMock()
    for name, result in methods.items():
        failing = isinstance(result, BaseException)
        setattr(svc.return_value, name, AsyncMock(side_effect=result) if failing else AsyncMock(return_value=result))
    svc.return_value.close = MagicMock()
    monkeypatch.setattr(gqs_mod, "GraphQueryService", svc)
    return svc.return_value


# ========== 注册方式 ==========


def test_registered_as_generic_builtin_tools():
    """领域工具是通用工具：注册在内置工具之列。category 必须是 builtin，运行时才解析得到配置的工具名。"""
    importlib.import_module("pisuan.modules.extensions.tools.builtin")
    registered = {tool.name for tool in get_tool_instances_by_category("builtin")}
    assert set(DOMAIN_TOOL_NAMES) <= registered
    for name in DOMAIN_TOOL_NAMES:
        metadata = get_extra_metadata(name)
        assert metadata.display_name, name
        assert metadata.tags, name


def test_domain_tools_are_opt_in():
    """领域工具不进所有智能体共有的基础工具集合，由各智能体的配置按需选用。"""
    from pisuan.modules.extensions.tools.builtin import BASE_TOOL_NAMES

    assert not set(DOMAIN_TOOL_NAMES) & set(BASE_TOOL_NAMES)
    assert tools_mod.lookup_regional_fact in get_all_tool_instances()


def test_importing_builtin_tools_package_registers_domain_tools():
    """只导入上游的内置工具包，领域工具就已注册。

    构建运行图的每个进程（API、worker）都经由这一步完成注册；本文件自己 import 了工具模块，
    所以要在全新的解释器里验证。
    """
    import ast
    import os
    import subprocess
    import sys
    from pathlib import Path

    import pisuan

    backend_root = Path(pisuan.__file__).resolve().parents[1]
    code = (
        "import pisuan.modules.extensions.tools.builtin;"
        "from pisuan.modules.extensions.tools.registry import get_all_tool_instances;"
        "print(sorted(t.name for t in get_all_tool_instances()))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(backend_root)},
        check=True,
    )
    assert set(DOMAIN_TOOL_NAMES) <= set(ast.literal_eval(result.stdout))


def test_catalog_exposes_display_name_and_tags():
    """智能体配置界面看到的名称与领域标签。"""
    catalog = {item["slug"]: item for item in get_tool_metadata("builtin")}
    assert catalog["get_templates"]["name"] == "取段落模板"
    assert catalog["get_templates"]["tags"] == ["知识工厂", "模板"]
    assert catalog["assemble_report"]["tags"] == ["报告", "装配"]
    assert catalog["calculate_a_value"]["tags"] == ["计算工具", "大气"]


def test_every_registered_tool_has_a_serializable_schema_without_runtime():
    """工具目录接口对每个已注册工具的入参模型调用 model_json_schema()。

    这个版本的 LangChain 推断入参模型时会把 runtime 留成一个字段，调用即抛错，
    `/system/tools` 与智能体的工具选项加载都会跟着失败。所以带 runtime 的工具必须显式声明入参模型。
    """
    importlib.import_module("pisuan.modules.extensions.tools.builtin")
    for tool in get_all_tool_instances():
        properties = tool.args_schema.model_json_schema()["properties"]
        assert "runtime" not in properties, tool.name


async def test_runtime_resolves_domain_tools_selected_in_agent_config():
    """智能体配置里选了领域工具，构图前就能解析成可执行工具——category 必须是 builtin 的原因。"""
    from types import SimpleNamespace

    from pisuan.modules.extensions.tools.builtin import BASE_TOOL_NAMES
    from pisuan.modules.extensions.tools.runtime import resolve_configured_runtime_tools

    context = SimpleNamespace(tools=["get_templates", "calculate_a_value", "lookup_regional_fact"], mcps=[], uid="user-1")
    resolved = await resolve_configured_runtime_tools(context)

    assert [tool.name for tool in resolved] == [
        *BASE_TOOL_NAMES,
        "get_templates",
        "calculate_a_value",
        "lookup_regional_fact",
    ]
    assert context.registered_builtin_tool_names == {*BASE_TOOL_NAMES, "get_templates", "calculate_a_value", "lookup_regional_fact"}


def test_runtime_is_injected_and_not_a_model_argument():
    """runtime 由框架按类型注入，不出现在模型看到的参数里。"""
    by_name = {tool.name: tool for tool in get_all_tool_instances()}
    for name in DOMAIN_TOOL_NAMES:
        assert "runtime" not in by_name[name].args, name
    assert set(by_name["get_templates"].args) == {
        "domain",
        "report_type",
        "canonical_chapter_key",
        "section_key",
        "chapter_no",
        "include_descendants",
        "kb_id",
    }


# ========== 知识库范围 ==========


@pytest.mark.asyncio
async def test_scope_passes_identity_and_selection_to_visibility_check(monkeypatch):
    """权限判定必须拿到执行者身份与会话选择，可见的库才能解析出归属。"""
    calls = patch_visible_knowledge_bases(monkeypatch)
    repo = _scoped_repo()
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)
    runtime = make_runtime(knowledges=["kb_hengcheng"], uid="user-9")

    assert await tools_mod._resolve_graph_scope("kb_hengcheng", runtime) == ("kb_hengcheng", "attr")
    assert calls == [("user-9", ["kb_hengcheng"])]
    repo.get_kb_attribution.assert_awaited_once_with("kb_hengcheng")


@pytest.mark.asyncio
async def test_scope_all_selection_requires_explicit_kb_when_several_visible(monkeypatch):
    """范围是 all 且可见多个库时推断不出唯一库，必须显式指定，不去猜。"""
    patch_visible_knowledge_bases(monkeypatch)
    repo = _scoped_repo()
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)

    with pytest.raises(ValueError, match="必须显式指定"):
        await tools_mod._resolve_graph_scope(None, make_runtime())
    repo.get_kb_attribution.assert_not_awaited()


@pytest.mark.asyncio
async def test_scope_all_selection_with_single_visible_kb_picks_it(monkeypatch):
    patch_visible_knowledge_bases(monkeypatch, world=DEFAULT_WORLD[:1])
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: _scoped_repo())

    assert await tools_mod._resolve_graph_scope(None, make_runtime()) == ("kb", "attr")


@pytest.mark.asyncio
async def test_scope_without_any_visible_kb_is_rejected(monkeypatch):
    patch_visible_knowledge_bases(monkeypatch)
    repo = _scoped_repo()
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)

    with pytest.raises(ValueError, match="没有启用知识库"):
        await tools_mod._resolve_graph_scope(None, make_runtime(knowledges=[]))
    with pytest.raises(ValueError, match="无法确认知识库会话可见性"):
        await tools_mod._resolve_graph_scope("kb", make_runtime(knowledges=[]))
    repo.get_kb_attribution.assert_not_awaited()


@pytest.mark.asyncio
async def test_scope_rejects_kb_outside_selection(monkeypatch):
    patch_visible_knowledge_bases(monkeypatch)
    repo = _scoped_repo()
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)

    with pytest.raises(ValueError, match="可见范围"):
        await tools_mod._resolve_graph_scope("kb_hengcheng", make_runtime(knowledges=["kb"]))
    repo.get_kb_attribution.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("attribution", "message"),
    [
        ({"bound": True, "mixed": True, "attribution": ""}, "混合归属"),
        ({"bound": False, "mixed": False, "attribution": ""}, "尚未绑定"),
    ],
)
async def test_scope_rejects_unusable_attribution(monkeypatch, attribution, message):
    patch_visible_knowledge_bases(monkeypatch)
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: _scoped_repo(get_kb_attribution=AsyncMock(return_value=attribution)))

    with pytest.raises(ValueError, match=message):
        await tools_mod._resolve_graph_scope("kb", make_runtime(knowledges=["kb"]))


# ========== get_chapter_outline：图谱优先，回退 DB ==========


@pytest.mark.asyncio
async def test_get_chapter_outline_tool_returns_dict(monkeypatch):
    patch_visible_knowledge_bases(monkeypatch)
    fake = {"canonical_chapter_key": "地下水环境影响预测", "chapter_title": "地下水", "regulations": []}
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: _scoped_repo(get_outline=AsyncMock(return_value=fake)))

    out = await tools_mod.get_chapter_outline.ainvoke(
        {
            "domain": "coal",
            "report_type": "eia_report",
            "canonical_chapter_key": "地下水环境影响预测",
            "runtime": make_runtime(knowledges=["kb"]),
        }
    )
    assert out["canonical_chapter_key"] == "地下水环境影响预测"


@pytest.mark.asyncio
async def test_graph_success_tags_source_graph(monkeypatch):
    """图谱命中 → _source=graph，无 degraded_note。"""
    patch_visible_knowledge_bases(monkeypatch)
    graph = _graph_service(monkeypatch, get_chapter_outline={"canonical_chapter_key": "总则", "purpose": "..."})
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: _scoped_repo())

    out = await tools_mod.get_chapter_outline.ainvoke(
        {"domain": "coal", "report_type": "eia_report", "canonical_chapter_key": "总则", "runtime": make_runtime(knowledges=["kb"])}
    )

    assert out["_source"] == "graph"
    assert "_degraded_note" not in out
    graph.get_chapter_outline.assert_awaited_once_with(GENERAL_DOMAIN_CODE, "eia_report", "总则", attribution="attr", kb_id="kb")


@pytest.mark.asyncio
async def test_graph_error_fallback_tags_degraded(monkeypatch):
    """图谱抛异常 → 回退 DB，标注 _source=db_fallback + _degraded_note。"""
    patch_visible_knowledge_bases(monkeypatch)
    _graph_service(monkeypatch, get_chapter_outline=RuntimeError("neo4j down"))
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: _scoped_repo(get_outline=AsyncMock(return_value={"canonical_chapter_key": "总则", "purpose": "db内容"})),
    )

    out = await tools_mod.get_chapter_outline.ainvoke(
        {"domain": "coal", "report_type": "eia_report", "canonical_chapter_key": "总则", "runtime": make_runtime(knowledges=["kb"])}
    )

    assert out["_source"] == "db_fallback"
    assert "_degraded_note" in out
    assert "图谱" in out["_degraded_note"]


@pytest.mark.asyncio
async def test_graph_empty_fallback_not_degraded(monkeypatch):
    """图谱返回空（无数据，非错误）→ 回退 DB，_source=db 但无 degraded_note。"""
    patch_visible_knowledge_bases(monkeypatch)
    _graph_service(monkeypatch, get_chapter_outline=None)
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: _scoped_repo(get_outline=AsyncMock(return_value={"canonical_chapter_key": "总则"})),
    )

    out = await tools_mod.get_chapter_outline.ainvoke(
        {"domain": "coal", "report_type": "eia_report", "canonical_chapter_key": "总则", "runtime": make_runtime(knowledges=["kb"])}
    )

    assert out["_source"] == "db"
    assert "_degraded_note" not in out


@pytest.mark.asyncio
async def test_get_chapter_outline_miss_returns_hint_with_valid_report_types(monkeypatch):
    """两处都查不到时返回结构化提示，带上合法的 report_type，不抛裸异常。"""
    patch_visible_knowledge_bases(monkeypatch)
    _graph_service(monkeypatch, get_chapter_outline=None)
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: _scoped_repo(
            get_outline=AsyncMock(return_value=None),
            list_report_types=AsyncMock(return_value=[{"code": "eia_report"}]),
        ),
    )

    out = await tools_mod.get_chapter_outline.ainvoke(
        {"domain": "coal", "report_type": "eia_report", "canonical_chapter_key": "不存在的章", "runtime": make_runtime(knowledges=["kb"])}
    )
    assert "未找到章节大纲" in out["error"]
    assert "eia_report" in out["hint"]


# ========== get_templates ==========


@pytest.mark.asyncio
async def test_get_templates_tool_returns_list(monkeypatch):
    patch_visible_knowledge_bases(monkeypatch)
    fake = [{"generalized": "水位{{水位值}}", "slots": [{"name": "水位值"}], "chapter": "5.2"}]
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: _scoped_repo(list_learned_templates_by_key=AsyncMock(return_value=fake)),
    )

    out = await tools_mod.get_templates.ainvoke(
        {
            "domain": "coal",
            "report_type": "eia_report",
            "canonical_chapter_key": "地下水环境影响预测",
            "runtime": make_runtime(knowledges=["kb"]),
        }
    )
    assert isinstance(out, list) and out[0]["generalized"].startswith("水位")


@pytest.mark.asyncio
async def test_get_templates_marks_db_fallback_on_graph_error(monkeypatch):
    """图谱查询异常 → DB 兜底条目带 _source=db_fallback + _degraded_note。"""
    patch_visible_knowledge_bases(monkeypatch)
    _graph_service(monkeypatch, get_templates=RuntimeError("neo4j down"))
    rows = [{"generalized": "模板文本", "slots": []}]
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: _scoped_repo(list_learned_templates_by_key=AsyncMock(return_value=rows)),
    )

    result = await tools_mod.get_templates.ainvoke(
        {"domain": "coal", "report_type": "eia_report", "canonical_chapter_key": "章1", "runtime": make_runtime(knowledges=["kb"])}
    )
    assert result[0]["_source"] == "db_fallback"
    assert "_degraded_note" in result[0]
    assert result[0]["generalized"] == "模板文本"


@pytest.mark.asyncio
async def test_get_templates_marks_graph_source(monkeypatch):
    """图谱命中 → 条目 _source=graph，不查 DB。"""
    patch_visible_knowledge_bases(monkeypatch)
    _graph_service(monkeypatch, get_templates=[{"generalized": "图谱模板", "slots": []}])
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: _scoped_repo(list_learned_templates_by_key=AsyncMock(side_effect=AssertionError("图谱命中时不应回退 DB"))),
    )

    result = await tools_mod.get_templates.ainvoke(
        {"domain": "coal", "report_type": "eia_report", "canonical_chapter_key": "章1", "runtime": make_runtime(knowledges=["kb"])}
    )
    assert result[0]["_source"] == "graph"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ({"section_key": "  "}, "不能为空字符串"),
        ({"section_key": "3.1.1", "chapter_no": "3.1"}, "只能传一个"),
        ({"canonical_chapter_key": "总则", "include_descendants": True}, "只能与 chapter_no"),
        ({"canonical_chapter_key": "总则", "section_key": "3.1.1"}, "不能与 section_key/chapter_no"),
    ],
)
async def test_get_templates_rejects_invalid_scope_without_querying(monkeypatch, extra, message):
    """范围参数互斥、空白无效：返回 _source=invalid_args，不触达图谱与 DB。"""
    patch_visible_knowledge_bases(monkeypatch)
    repo = _scoped_repo()
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)
    graph = _graph_service(monkeypatch, get_templates=None)

    result = await tools_mod.get_templates.ainvoke(
        {"domain": "coal", "report_type": "eia_report", "runtime": make_runtime(knowledges=["kb"]), **extra}
    )

    assert result[0]["_source"] == "invalid_args"
    assert message in result[0]["error"]
    graph.get_templates.assert_not_awaited()
    repo.get_kb_attribution.assert_not_awaited()
    repo.list_learned_templates_by_key.assert_not_awaited()


def test_templates_input_coerces_integer_chapter_numbers():
    """整数章号转字符串；非整数的小数拒绝，避免 3.10 被解析成 3.1 后静默查错节。"""
    assert tools_mod.TemplatesInput(domain="coal", report_type="r", chapter_no=3).chapter_no == "3"
    assert tools_mod.TemplatesInput(domain="coal", report_type="r", chapter_no=3.0).chapter_no == "3"
    with pytest.raises(ValidationError, match="字符串传入"):
        tools_mod.TemplatesInput(domain="coal", report_type="r", chapter_no=3.1)


# ========== list_report_types / list_chapter_keys / list_leaf_sections ==========


@pytest.mark.asyncio
async def test_list_report_types_reads_data_dictionary_and_tracks_usage(monkeypatch):
    repo = AsyncMock(list_report_types=AsyncMock(return_value=[{"code": "eia_report", "name": "环评报告"}]))
    monkeypatch.setattr(tools_mod, "DomainEntityRepository", lambda: repo)
    seen = {}
    monkeypatch.setattr(tools_mod, "_track_usage", lambda name, **kwargs: seen.update(name=name, **kwargs))

    out = await tools_mod.list_report_types.ainvoke({"domain": "coal"})

    assert out == [{"code": "eia_report", "name": "环评报告"}]
    # 形参保留以兼容写手提示词，语义恒为通用域
    repo.list_report_types.assert_awaited_once_with(GENERAL_DOMAIN_CODE)
    assert seen == {"name": "list_report_types", "domain": GENERAL_DOMAIN_CODE, "result_count": 1}


@pytest.mark.asyncio
async def test_list_chapter_keys_prefers_graph(monkeypatch):
    patch_visible_knowledge_bases(monkeypatch)
    graph = _graph_service(monkeypatch, list_chapter_keys=["总则", "预测"])
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: _scoped_repo(list_chapter_keys=AsyncMock(side_effect=AssertionError("图谱命中时不应回退 DB"))),
    )

    out = await tools_mod.list_chapter_keys.ainvoke(
        {"domain": "coal", "report_type": "eia_report", "runtime": make_runtime(knowledges=["kb"])}
    )
    assert out == ["总则", "预测"]
    graph.list_chapter_keys.assert_awaited_once_with(GENERAL_DOMAIN_CODE, "eia_report", attribution="attr", kb_id="kb")


@pytest.mark.asyncio
async def test_list_chapter_keys_falls_back_to_db_when_graph_fails(monkeypatch):
    patch_visible_knowledge_bases(monkeypatch)
    _graph_service(monkeypatch, list_chapter_keys=RuntimeError("neo4j down"))
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: _scoped_repo(list_chapter_keys=AsyncMock(return_value=["总则"])),
    )

    out = await tools_mod.list_chapter_keys.ainvoke(
        {"domain": "coal", "report_type": "eia_report", "runtime": make_runtime(knowledges=["kb"])}
    )
    assert out == ["总则"]


@pytest.mark.asyncio
async def test_list_leaf_sections_requires_graph(monkeypatch):
    """叶子节没有数据库回退：图谱不可用时如实抛错，不返回可能过期的数据。"""
    patch_visible_knowledge_bases(monkeypatch)
    _graph_service(monkeypatch, list_leaf_sections=RuntimeError("neo4j down"))
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: _scoped_repo())

    with pytest.raises(RuntimeError, match="neo4j down"):
        await tools_mod.list_leaf_sections.ainvoke(
            {"domain": "coal", "report_type": "eia_report", "runtime": make_runtime(knowledges=["kb"])}
        )
