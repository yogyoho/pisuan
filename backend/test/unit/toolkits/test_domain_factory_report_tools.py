"""领域工厂的报告工具：创建、快照、项目参数、章节保存与预览文件。

[pisuan-custom] 来自 localized 的 test_report_tools.py、test_assemble_report_e2e.py 里的预览用例
与 test_tools.py 里的 save_chapter 状态校验用例。上游 0.8 起文件一律经 Workdir 写入，
预览文件改用真实且隔离的 UserWorkspace 边界验证（与上游 ocr_parse_file 测试同法）。
"""

import asyncio
from unittest.mock import AsyncMock

import pytest

import pisuan.modules.extensions.tools.domain_factory_tools as tools_mod
from test.unit.support.domain_factory_tools import make_runtime
from pisuan.modules.domain_factory.repositories.domain_factory_repository import GENERAL_DOMAIN_CODE

pytestmark = pytest.mark.unit

WORKDIR = "projects/w1"


@pytest.fixture(autouse=True)
def workspace_root(tmp_path, monkeypatch):
    """工具输出使用真实且隔离的 UserWorkspace 文件边界。"""
    root = tmp_path / "workspace"
    (root / WORKDIR).mkdir(parents=True)
    monkeypatch.setattr("pisuan.modules.workspace.filesystem.user_workspace_dir", lambda _uid: root)
    return root


@pytest.fixture(autouse=True)
async def _drain_usage_tracking():
    yield
    await asyncio.gather(*list(tools_mod._tracking_tasks), return_exceptions=True)


def output_files(root):
    """当前 Workdir 的 outputs/ 下已有的文件名。"""
    outputs = root / WORKDIR / "outputs"
    return sorted(path.name for path in outputs.iterdir()) if outputs.is_dir() else []


def _chapter_repo(monkeypatch, **methods):
    """替身仓库。每次保存章节返回一条新记录（与真实仓库一致，不共用同一个字典）。"""
    defaults = {
        "report_exists": AsyncMock(return_value=True),
        "lookup_chapter_order": AsyncMock(return_value=1),
        "upsert_chapter": AsyncMock(
            side_effect=lambda **saved: {"canonical_chapter_key": saved["canonical_chapter_key"], "status": saved["status"]}
        ),
    }
    repo = AsyncMock(**{**defaults, **methods})
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)
    return repo


# ========== create_report / get_report / set_pps_param ==========


async def test_create_report_tool(monkeypatch):
    repo = AsyncMock(create_report=AsyncMock(return_value={"id": "rpt_1", "title": "T", "status": "draft"}))
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)

    out = await tools_mod.create_report.ainvoke(
        {
            "thread_id": "t1",
            "title": "T",
            "domain": "coal",
            "report_type": "eia_report",
            "kb_id": "kb_x",
            "runtime": make_runtime(uid="user-1"),
        }
    )
    assert out == {"id": "rpt_1", "title": "T", "status": "draft"}
    # 形参保留以兼容写手提示词，落库的领域恒为通用域，所有权取运行时身份
    repo.create_report.assert_awaited_once_with(
        thread_id="t1",
        title="T",
        domain_code=GENERAL_DOMAIN_CODE,
        report_type_code="eia_report",
        kb_id="kb_x",
        created_by="user-1",
    )


async def test_get_report_and_set_pps_tools(monkeypatch):
    snap = {"id": "rpt_1", "status": "writing", "pps": [], "chapters": [], "registry": []}
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: AsyncMock(
            get_report_snapshot=AsyncMock(return_value=snap),
            upsert_pps_param=AsyncMock(return_value={"entity_key": "k", "value": "v"}),
        ),
    )
    rep = await tools_mod.get_report.ainvoke({"report_id": "rpt_1"})
    assert rep["status"] == "writing"
    p = await tools_mod.set_pps_param.ainvoke(
        {
            "report_id": "rpt_1",
            "entity_key": "k",
            "name": "n",
            "value": "v",
            "value_type": "number",
            "unit": "m",
            "source": "s",
        }
    )
    assert p["value"] == "v"


async def test_get_report_of_unknown_report_returns_error(monkeypatch):
    monkeypatch.setattr(
        tools_mod,
        "DomainFactoryRepository",
        lambda: AsyncMock(get_report_snapshot=AsyncMock(return_value=None)),
    )
    out = await tools_mod.get_report.ainvoke({"report_id": "rpt_missing"})
    assert "报告不存在" in out["error"]


# ========== save_chapter：状态校验 ==========


async def test_save_chapter_rejects_invalid_status():
    """非法 status 返回 error；拒绝路径不触达仓库与文件。"""
    out = await tools_mod.save_chapter.ainvoke(
        {
            "report_id": "nonexistent",
            "canonical_chapter_key": "测试章",
            "title": "测试",
            "content_md": "正文",
            "summary": "摘要",
            "status": "invalid_status",
            "runtime": None,
        }
    )
    assert "无效 status" in out["error"]


async def test_save_chapter_rejects_empty_content_on_done_and_review(monkeypatch):
    """status=done/review 且 content_md 为空 → error，且不触达仓库。"""
    repo = _chapter_repo(monkeypatch)
    for status in ("done", "review"):
        out = await tools_mod.save_chapter.ainvoke(
            {
                "report_id": "rpt_1",
                "canonical_chapter_key": f"test_{status}",
                "title": "测试",
                "content_md": "",
                "summary": "",
                "status": status,
                "runtime": make_runtime(with_workdir=True),
            }
        )
        assert "error" in out, f"status={status} 应拒绝空正文"
        assert status in out["error"]
    repo.upsert_chapter.assert_not_awaited()


async def test_save_chapter_accepts_in_progress_statuses(monkeypatch, workspace_root):
    """进行中的几个合法 status 不会因为 status 字段本身被拒，也不写预览。"""
    _chapter_repo(monkeypatch)
    for status in ("writing", "skipped", "pending_data"):
        out = await tools_mod.save_chapter.ainvoke(
            {
                "report_id": "rpt_1",
                "canonical_chapter_key": f"test_{status}",
                "title": "Test",
                "content_md": "正文内容",
                "summary": "摘要",
                "status": status,
                "runtime": make_runtime(with_workdir=True),
            }
        )
        assert "error" not in out, out
        assert "preview_path" not in out
    assert output_files(workspace_root) == []


async def test_save_chapter_rejects_unknown_report_without_writing(monkeypatch, workspace_root):
    """report_id 不存在 → error，不触达 upsert_chapter，也不写文件。"""
    repo = _chapter_repo(monkeypatch, report_exists=AsyncMock(return_value=False))
    out = await tools_mod.save_chapter.ainvoke(
        {
            "report_id": "rpt_nonexistent",
            "canonical_chapter_key": "k",
            "title": "T",
            "content_md": "正文",
            "summary": "摘",
            "status": "writing",
            "runtime": make_runtime(with_workdir=True),
        }
    )
    assert "rpt_nonexistent" in out["error"]
    repo.upsert_chapter.assert_not_awaited()
    assert not (workspace_root / WORKDIR / "outputs").exists()


# ========== save_chapter：落库与预览文件 ==========


async def test_save_chapter_writes_preview_into_workdir_outputs(monkeypatch, workspace_root):
    """done 章节：按大纲推导章序后落库，并在当前 Project Workdir 的 outputs/ 下写出预览文件。"""
    repo = _chapter_repo(monkeypatch)
    out = await tools_mod.save_chapter.ainvoke(
        {
            "report_id": "rpt_1",
            "canonical_chapter_key": "地下水环境影响预测",
            "title": "T",
            "content_md": "# 地下水\n正文",
            "summary": "摘",
            "status": "done",
            "runtime": make_runtime(with_workdir=True),
        }
    )
    assert out["status"] == "done"
    repo.report_exists.assert_awaited_once_with("rpt_1")
    repo.lookup_chapter_order.assert_awaited_once_with("rpt_1", "地下水环境影响预测")
    repo.upsert_chapter.assert_awaited_once_with(
        report_id="rpt_1",
        canonical_chapter_key="地下水环境影响预测",
        chapter_order=1,
        title="T",
        content_md="# 地下水\n正文",
        summary="摘",
        status="done",
    )
    # 预览路径是运行时可见路径，文件落在 Workdir 的 outputs/ 下；
    # 章节名原样交给仓库，文件名里的非 ASCII 字符被替换成下划线
    file_name = f"chapter_preview_rpt_1_{tools_mod._safe_file_part('地下水环境影响预测')}.md"
    assert file_name.isascii()
    assert out["preview_path"].endswith(f"{WORKDIR}/outputs/{file_name}")
    preview = workspace_root / WORKDIR / "outputs" / file_name
    assert preview.read_text(encoding="utf-8") == "# 地下水\n正文"
    assert "assemble_report" in out["提示"]


@pytest.mark.parametrize("status", ["done", "review"])
async def test_save_chapter_returns_preview_for_finished_statuses(monkeypatch, workspace_root, status):
    """完稿（done）与完稿待审（review）都写预览并返回 preview_path。"""
    _chapter_repo(monkeypatch)
    out = await tools_mod.save_chapter.ainvoke(
        {
            "report_id": "rpt_x",
            "canonical_chapter_key": "ch1",
            "title": "T",
            "content_md": "正文",
            "summary": "摘",
            "status": status,
            "runtime": make_runtime(with_workdir=True),
        }
    )
    assert out["preview_path"].endswith(f"{WORKDIR}/outputs/chapter_preview_rpt_x_ch1.md")
    assert "提示" in out


async def test_save_chapter_without_workdir_still_saves_chapter(monkeypatch):
    """没有 Project Workdir 时写不了预览：章节照常落库，只是不返回 preview_path。"""
    repo = _chapter_repo(monkeypatch)
    out = await tools_mod.save_chapter.ainvoke(
        {
            "report_id": "rpt_x",
            "canonical_chapter_key": "ch1",
            "title": "T",
            "content_md": "正文",
            "summary": "摘",
            "status": "done",
            "runtime": make_runtime(with_workdir=False),
        }
    )
    assert out["status"] == "done"
    assert "preview_path" not in out
    repo.upsert_chapter.assert_awaited_once()


async def test_chapter_preview_failure_does_not_block_saving(monkeypatch):
    """预览只是给模型的反馈：写失败不阻断章节落库，只是不返回 preview_path。"""
    repo = _chapter_repo(monkeypatch)

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(tools_mod, "_write_workdir_output", fail)
    out = await tools_mod.save_chapter.ainvoke(
        {
            "report_id": "rpt_x",
            "canonical_chapter_key": "ch1",
            "title": "T",
            "content_md": "正文",
            "summary": "摘",
            "status": "done",
            "runtime": make_runtime(with_workdir=True),
        }
    )
    assert out["status"] == "done"
    assert "preview_path" not in out
    repo.upsert_chapter.assert_awaited_once()


@pytest.mark.parametrize("hostile", ["../../escape", "a/b/c", "章\\节"])
async def test_chapter_key_cannot_escape_outputs(monkeypatch, workspace_root, hostile):
    """章节名里的路径分隔符被替换成下划线：预览文件只落在 outputs/ 内。"""
    _chapter_repo(monkeypatch)
    out = await tools_mod.save_chapter.ainvoke(
        {
            "report_id": "rpt_x",
            "canonical_chapter_key": hostile,
            "title": "T",
            "content_md": "正文",
            "summary": "摘",
            "status": "done",
            "runtime": make_runtime(with_workdir=True),
        }
    )
    written = list((workspace_root / WORKDIR / "outputs").iterdir())
    assert [path.name for path in written] == [out["preview_path"].rsplit("/", 1)[-1]]
    assert written[0].parent == workspace_root / WORKDIR / "outputs"
    # outputs 之外没有多出任何目录
    assert sorted(path.name for path in (workspace_root / WORKDIR).iterdir()) == ["outputs"]


@pytest.mark.parametrize("file_name", ["../escape.md", "a/b.md", "a\\b.md", "", ".md/.."])
def test_workdir_output_rejects_file_names_that_could_escape(workspace_root, file_name):
    """写文件的入口只接受单个文件名：带路径分隔符或跳转的一律拒绝，写之前就报错。"""
    runtime = make_runtime(with_workdir=True)
    with pytest.raises(ValueError, match="非法的输出文件名"):
        tools_mod._write_workdir_output(runtime, file_name, "正文")
    assert not (workspace_root / WORKDIR / "outputs").exists()


def test_workdir_output_writes_through_workdir_and_returns_runtime_path(workspace_root):
    """正常文件名：经 Project Workdir 写入 outputs/（父目录自动补建），返回运行时可见路径。"""
    runtime = make_runtime(with_workdir=True)

    path = tools_mod._write_workdir_output(runtime, "report_rpt_1.md", "# 成稿")

    assert path == "/home/user/workspace/projects/w1/outputs/report_rpt_1.md"
    assert (workspace_root / WORKDIR / "outputs" / "report_rpt_1.md").read_text(encoding="utf-8") == "# 成稿"
