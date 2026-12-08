"""语义分块的保型元素字节上限：超 Milvus varchar 上限的表格降级为带元素名的切分块。

[pisuan-custom] 0.7 线行为重放：保型元素（表格等）优先整块直出，但 UTF-8 字节数超过
_SPECIAL_ELEMENT_BYTE_CAP 时降级切分——否则超 Milvus varchar 上限（65535 字节）入库失败。
"""

import pytest

from pisuan.modules.knowledge.chunking.ragflow_like.parsers import semantic

pytestmark = pytest.mark.unit


def _oversize_table(target_bytes: int) -> str:
    """一行两列的表格，撑到目标 UTF-8 字节数（中文每字 3 字节）。"""
    filler = "矿" * (target_bytes // 3)
    return f"<table><tr><td>项目</td><td>{filler}</td></tr></table>"


def _chunks(markdown, monkeypatch):
    calls = []

    def fake_embed(texts):
        calls.append(texts)
        return [[0.0] * 4 for _ in texts]

    monkeypatch.setattr(semantic, "count_tokens", lambda text: len(text))
    return semantic.chunk_markdown(markdown, {"chunk_token_num": 512}, embed_fn=fake_embed)


async def test_oversize_special_element_is_split_with_element_header(monkeypatch):
    """超 60000 字节的保型表格降级为切分块，块头保留 Table 元素名。"""
    markdown = f"# 章节标题\n\n{_oversize_table(70000)}"
    chunks = _chunks(markdown, monkeypatch)
    # 上游把 <table> 识别为 html_block 元素；header 出现 Part 序号即已降级切分
    table_chunks = [c for c in chunks if "<table>" in c]
    assert all("|html_block|Part" in c for c in table_chunks), "超限表格应降级为带元素名的切分块"
    assert any("|Part 1" in c for c in table_chunks)


async def test_within_cap_special_element_stays_whole(monkeypatch):
    """上限内的保型表格整块直出（原子性），带 Table 元素名。"""
    markdown = f"# 章节标题\n\n{_oversize_table(30000)}"
    chunks = _chunks(markdown, monkeypatch)
    table_chunks = [c for c in chunks if "<table>" in c]
    assert len(table_chunks) == 1, "上限内的保型表格应整块直出"
    assert "|html_block" in table_chunks[0]
    assert "|Part" not in table_chunks[0]
