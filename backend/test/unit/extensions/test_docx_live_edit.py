"""docx_live 用户直接编辑（阶段 2）单测：全内存/临时目录 fixture，不依赖外部服务。

宿主: docker exec pisuan-localized-api-1 python -m pytest
      test/unit/extensions/test_docx_live_edit.py -q
（容器内跑；Windows venv 有 os.O_DIRECTORY 收集问题）

覆盖：
- edit_paragraphs 正常写回：文本替换、版本推进、事件带 by=user
- base_rev 过期 → DocxLiveConflictError，conflicts 带最新文本与版本
- agent apply 后再提交旧版本 → 冲突
- 结构性操作（insert/delete/write_section）后全量重置段落版本
- 越界索引 / 非法参数 → DocxLiveError
"""

import sys
from pathlib import Path

import pytest
from docx import Document as make_docx

BACKEND = Path(__file__).resolve().parents[3]
for p in (BACKEND / "package", BACKEND):
    sys.path.insert(0, str(p))

from pisuan.extensions.docx_live.service import (  # noqa: E402
    DocxLiveConflictError,
    DocxLiveError,
    SessionService,
)
from pisuan.extensions.docx_live.store import SessionStore  # noqa: E402


@pytest.fixture()
def service(tmp_path, monkeypatch):
    """在临时用户数据目录里建一个 3 段文档的会话。"""
    from pisuan.config import get_user_data_dir

    monkeypatch.setattr("pisuan.config.get_user_data_dir", lambda: tmp_path)
    # store.service 模块里是 `from pisuan.config import get_user_data_dir` 引用
    import pisuan.extensions.docx_live.store as store_mod

    monkeypatch.setattr(store_mod, "get_user_data_dir", lambda: tmp_path)

    doc = make_docx()
    doc.add_paragraph("总则标题", style="Heading 1")
    doc.add_paragraph("第一段正文内容。")
    doc.add_paragraph("第二段正文内容。")
    buffer = __import__("io").BytesIO()
    doc.save(buffer)

    source = tmp_path / "report.docx"
    source.write_bytes(buffer.getvalue())
    svc = SessionService.open_document(source_path=source, title="测试文档")
    yield svc
    # SessionStore 无需显式清理：tmp_path 由 pytest 回收


def _rev(service: SessionService, index: int) -> int:
    return service.store.read_revs()["para"].get(str(index), 0)


def test_open_initializes_revs(service):
    revs = service.store.read_revs()
    assert revs["doc_rev"] == 1
    assert revs["para"] == {"0": 1, "1": 1, "2": 1}


def test_edit_paragraph_success(service):
    result = service.edit_paragraphs(
        [{"p": 1, "text": "改后的第一段。", "base_rev": 1}], by="user"
    )
    assert result["touched"] == [1]
    assert result["contents"] == {1: "改后的第一段。"}
    assert result["by"] == "user"
    assert result["revs"]["1"] == result["doc_rev"] == 2
    assert service.paragraph_text(1) == "改后的第一段。"

    events = service.store.read_events(0)
    last = events[-1]
    assert last["type"] == "apply"
    assert last["payload"]["op"] == "user_edit"
    assert last["payload"]["by"] == "user"


def test_edit_stale_rev_conflicts(service):
    with pytest.raises(DocxLiveConflictError) as excinfo:
        service.edit_paragraphs([{"p": 1, "text": "过期编辑", "base_rev": 0}])
    assert excinfo.value.doc_rev == 1
    assert excinfo.value.conflicts == [{"p": 1, "text": "第一段正文内容。", "rev": 1}]
    # 拒绝后快照与版本都不变
    assert service.paragraph_text(1) == "第一段正文内容。"
    assert _rev(service, 1) == 1


def test_conflict_after_agent_apply(service):
    service.apply("replace_paragraph", {"index": 2, "text": "agent 改的第二段。"})
    with pytest.raises(DocxLiveConflictError) as excinfo:
        service.edit_paragraphs([{"p": 2, "text": "用户旧编辑", "base_rev": 1}])
    assert excinfo.value.conflicts[0]["text"] == "agent 改的第二段。"
    assert excinfo.value.conflicts[0]["rev"] == 2

    # 拿到最新版本后可以成功提交
    result = service.edit_paragraphs([{"p": 2, "text": "用户新编辑", "base_rev": 2}])
    assert result["contents"] == {2: "用户新编辑"}


def test_structural_op_resets_all_revs(service):
    service.edit_paragraphs([{"p": 1, "text": "用户先改了一版", "base_rev": 1}])
    service.apply("insert_paragraph", {"index": 0, "text": "顶部插入的一段。"})

    revs = service.store.read_revs()
    doc_rev = revs["doc_rev"]
    assert doc_rev == 3
    # 全部段落版本都被重置到 doc_rev（索引漂移后旧编辑必须失效）
    assert all(v == doc_rev for v in revs["para"].values())

    with pytest.raises(DocxLiveConflictError):
        # 拿插入前的版本编辑新位置 → 冲突
        service.edit_paragraphs([{"p": 2, "text": "漂移前的旧编辑", "base_rev": 2}])


def test_empty_text_clears_paragraph(service):
    result = service.edit_paragraphs([{"p": 1, "text": "", "base_rev": 1}])
    assert result["contents"] == {1: ""}
    assert service.paragraph_text(1) == ""


def test_invalid_inputs_raise(service):
    with pytest.raises(DocxLiveError):
        service.edit_paragraphs([{"p": 99, "text": "x", "base_rev": 0}])
    with pytest.raises(DocxLiveError):
        service.edit_paragraphs([{"p": 1, "text": 123, "base_rev": 1}])
    with pytest.raises(DocxLiveError):
        service.edit_paragraphs([{"p": 1, "text": "x", "base_rev": "1"}])


def test_state_exposes_doc_rev(service):
    assert service.state()["doc_rev"] == 1
    service.edit_paragraphs([{"p": 0, "text": "新标题", "base_rev": 1}])
    assert service.state()["doc_rev"] == 2
