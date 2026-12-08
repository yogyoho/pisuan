"""成稿链路金标准测试（bug-124）：save_chapter(done/review) → assemble_report → 成稿文件输出。

验证环评写作成稿链路的三处结构性修复：
  A) assemble_report 合并 done + review 章节（review = 完稿待审），排除 writing
  B) save_chapter(done/review) 返回 preview_path，writing 不返回
  C) 多章节合并写出真实成稿文件 + mark_assembled 推进报告状态

取证背景（tool_calls 表）：写手 60% 标错 status(writing/review)，编排者 75% 跳过 assemble_report。
本测试锁定结构层修复，使「即使编排者调了 assemble」也能把完稿章节装配出来。
"""

import asyncio
from unittest.mock import AsyncMock

import pytest

import pisuan.modules.extensions.tools.domain_factory_tools as tools_mod
from test.unit.support.domain_factory_tools import make_runtime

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


def _host_artifact(root, report_id: str):
    """report_{id}.md 在宿主侧的真实落盘路径。"""
    return root / WORKDIR / "outputs" / f"report_{report_id}.md"


async def test_assemble_includes_done_and_review_excludes_writing(monkeypatch, workspace_root):
    """A) assemble_report 合并 done + review，排除 writing。"""
    chapters = [
        {"chapter_order": 1, "canonical_chapter_key": "ch1", "title": "总则", "status": "done", "content_md": "# 总则\n内容1"},
        {"chapter_order": 2, "canonical_chapter_key": "ch2", "title": "现状", "status": "review", "content_md": "# 现状\n内容2"},
        {"chapter_order": 3, "canonical_chapter_key": "ch3", "title": "预测", "status": "writing", "content_md": "# 预测\n草稿"},
    ]

    async def _list(rid, status_only=None):
        # 模拟真实 list_chapters 的 status 过滤（list/tuple → in_，单值 → ==）
        if status_only is None:
            return chapters
        statuses = set(status_only) if isinstance(status_only, (list, tuple, set)) else {status_only}
        return [c for c in chapters if c["status"] in statuses]

    assembled = {"called": False}
    repo = AsyncMock(
        list_chapters=AsyncMock(side_effect=_list),
        mark_assembled=AsyncMock(side_effect=lambda *a, **k: assembled.__setitem__("called", True)),
    )
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)

    out = await tools_mod.assemble_report.ainvoke({"report_id": "rpt_golden", "runtime": make_runtime(with_workdir=True)})
    # assemble_report 向 list_chapters 传了 done+review 过滤
    repo.list_chapters.assert_awaited_with("rpt_golden", status_only=["done", "review"])

    # 成稿文件真实写出（宿主路径落盘，artifact_path 为 runtime 虚拟路径）
    assert out["artifact_path"].endswith(f"{WORKDIR}/outputs/report_rpt_golden.md")
    content = _host_artifact(workspace_root, "rpt_golden").read_text(encoding="utf-8")
    # done + review 章节进入成稿
    assert "内容1" in content
    assert "内容2" in content
    # writing 章节被排除
    assert "草稿" not in content
    # 报告状态推进到 assembled
    assert assembled["called"] is True


async def test_assemble_requires_workdir(monkeypatch):
    """没有 Project Workdir 就无处落成稿：如实报错，也不把报告标记为已装配。"""
    repo = AsyncMock(list_chapters=AsyncMock(return_value=[]), mark_assembled=AsyncMock())
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)
    with pytest.raises(ValueError, match="workdir_relative_path"):
        await tools_mod.assemble_report.ainvoke({"report_id": "rpt_1", "runtime": make_runtime(with_workdir=False)})
    repo.mark_assembled.assert_not_awaited()


async def test_save_chapter_done_returns_preview_writing_does_not(monkeypatch, workspace_root):
    """B) save_chapter(done/review) 返回 preview_path，writing/skipped 不返回。"""
    # 每次保存返回新记录：工具会在返回值上追加 preview_path，共用同一个字典会串到后面的调用
    _repo = AsyncMock(
        report_exists=AsyncMock(return_value=True),
        upsert_chapter=AsyncMock(
            side_effect=lambda **saved: {"canonical_chapter_key": saved["canonical_chapter_key"], "status": saved["status"]}
        ),
    )
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: _repo)

    base = {
        "report_id": "rpt_x",
        "canonical_chapter_key": "ch1",
        "title": "T",
        "content_md": "正文",
        "summary": "摘",
        "runtime": make_runtime(with_workdir=True),
    }
    out_done = await tools_mod.save_chapter.ainvoke({**base, "status": "done"})
    assert out_done["preview_path"].endswith(f"{WORKDIR}/outputs/chapter_preview_rpt_x_ch1.md")
    assert "提示" in out_done  # 给模型的反馈消息

    out_review = await tools_mod.save_chapter.ainvoke({**base, "status": "review"})
    assert out_review["preview_path"] == out_done["preview_path"]

    for status in ("writing", "skipped"):
        out = await tools_mod.save_chapter.ainvoke({**base, "status": status})
        assert "preview_path" not in out


async def test_save_then_assemble_full_chain(monkeypatch, workspace_root):
    """C) save_chapter × N → assemble_report → 成稿含全部 done 章节。"""

    # 用内存 dict 模拟 DB 章节表
    store: dict[str, dict] = {}

    async def _upsert(report_id, canonical_chapter_key, chapter_order, title, content_md, summary, status):
        store[canonical_chapter_key] = {
            "canonical_chapter_key": canonical_chapter_key,
            "chapter_order": chapter_order or len(store) + 1,
            "title": title,
            "content_md": content_md,
            "summary": summary,
            "status": status,
        }
        return store[canonical_chapter_key]

    repo = AsyncMock(
        report_exists=AsyncMock(return_value=True),
        lookup_chapter_order=AsyncMock(side_effect=lambda rid, key: int(key[-1])),
        upsert_chapter=AsyncMock(side_effect=_upsert),
        list_chapters=AsyncMock(side_effect=lambda rid, status_only=None: sorted(store.values(), key=lambda c: c["chapter_order"])),
        mark_assembled=AsyncMock(return_value=None),
    )
    monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: repo)

    runtime = make_runtime(with_workdir=True)
    for key, body in [("ch1", "总则正文"), ("ch2", "现状正文"), ("ch3", "预测正文")]:
        await tools_mod.save_chapter.ainvoke(
            {
                "report_id": "rpt_chain",
                "canonical_chapter_key": key,
                "title": key,
                "content_md": f"# {key}\n{body}",
                "summary": "摘",
                "status": "done",
                "runtime": runtime,
            }
        )

    out = await tools_mod.assemble_report.ainvoke({"report_id": "rpt_chain", "runtime": runtime})

    assert out["artifact_path"].endswith(f"{WORKDIR}/outputs/report_rpt_chain.md")
    content = _host_artifact(workspace_root, "rpt_chain").read_text(encoding="utf-8")
    for body in ["总则正文", "现状正文", "预测正文"]:
        assert body in content
    # 三章的预览文件也都在 outputs/ 下
    assert sorted(path.name for path in (workspace_root / WORKDIR / "outputs").glob("chapter_preview_*")) == [
        "chapter_preview_rpt_chain_ch1.md",
        "chapter_preview_rpt_chain_ch2.md",
        "chapter_preview_rpt_chain_ch3.md",
    ]
