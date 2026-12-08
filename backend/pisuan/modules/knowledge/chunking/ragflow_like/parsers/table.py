"""表格原子分块：`<table>` 块永不拦腰切，每表配最近前置的表标题行独立成 chunk。

[pisuan-custom] 来自 0.7 线（上游 ragflow_like 重写时未带上）；标准规范类文档（GBT14848 等
国标表格链路）的主分块器，配合 dispatcher 的表格占比自动检测使用。

表格优先于 chunk_token_num——表块整体出块（原子性由本模块保证，不经 hard_split）；
表间正文段落沿用 general 的合并 + 1.5x 硬切保护。单表超嵌入上限（8192 token）时按
裁决 a) 允许超限整表入库，logger.warning 记表标题与 token 数（可观测，不续切分：
写作侧权威接口是结构化指标行，不依赖表格 chunk 向量检索）。

全部块经 SourceText 组装保留字符来源：上游的入库定位（SourceSpanLocator）要求每个
chunk 可定位到原文，表标题行与表块的拼接、去标题行后的正文都不得丢失来源。
"""

from __future__ import annotations

import re
from typing import Any

from pisuan.infrastructure.observability.logging import logger
from pisuan.modules.knowledge.chunking.ragflow_like import nlp
from pisuan.modules.knowledge.chunking.ragflow_like.parsers.general import (
    _ensure_chunk_token_limit,
    _iter_sections,
    unescape_delimiter,
)
from pisuan.modules.knowledge.chunking.source_spans import SourceText, join_source_text

EMBED_TOKEN_LIMIT = 8192

_TABLE_BLOCK_RE = re.compile(r"<table\b[^>]*>.*?</table\s*>", re.IGNORECASE | re.DOTALL)
# 表标题行（与 enrich 侧 unit_parser 同款行首形态）：表1 / 表 2-1
_TABLE_TITLE_RE = re.compile(r"^表\s*\d")


def _chunk_text(text: str, chunk_token_num: int, delimiter: str, overlapped_percent: int) -> list[str]:
    """表间正文：常规 token 上限合并 + 1.5x 硬切保护（沿用 general 配方）。"""
    sections = _iter_sections(text, delimiter)
    chunks = nlp.naive_merge(sections, chunk_token_num=chunk_token_num, delimiter=delimiter, overlapped_percent=overlapped_percent)
    return _ensure_chunk_token_limit(chunks, chunk_token_num)


def _split_title_line(leading: SourceText) -> tuple[str, SourceText]:
    """取表块前置文本的最近非空行；命中表标题行则作为表 chunk 标题并从正文流中移除。

    Returns:
        (移除标题行后的前置正文, 标题行；非标题行原样留在正文流中)
    """
    lines = leading.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        line = lines[i].strip()
        if line:
            if _TABLE_TITLE_RE.match(str(line)):
                return join_source_text(lines[:i], "\n").strip("\n"), line
            return join_source_text(lines, "\n"), line
    return "", leading[:0]


def chunk_markdown(markdown_content: str, parser_config: dict[str, Any] | None = None) -> list[str]:
    parser_config = parser_config or {}
    delimiter = unescape_delimiter(str(parser_config.get("delimiter", "\n") or "\n"))
    chunk_token_num = int(parser_config.get("chunk_token_num", 512) or 512)
    overlapped_percent = int(parser_config.get("overlapped_percent", 0) or 0)

    text = SourceText(markdown_content or "")
    blocks = list(_TABLE_BLOCK_RE.finditer(str(text)))
    if not blocks:
        return _chunk_text(text, chunk_token_num, delimiter, overlapped_percent)

    chunks: list[str] = []
    cursor = 0
    for block in blocks:
        leading = text[cursor : block.start()].strip()
        body, title = _split_title_line(leading) if leading else (leading[:0], leading[:0])
        if str(body).strip():
            chunks.extend(_chunk_text(body, chunk_token_num, delimiter, overlapped_percent))
        # 表块与标题行都是原文切片，join 保留来源：入库定位可直接投影回原文
        table_chunk = (
            join_source_text([title, "\n", text[block.start() : block.end()]]) if str(title) else text[block.start() : block.end()]
        )
        tokens = nlp.count_tokens(str(table_chunk))
        if tokens > EMBED_TOKEN_LIMIT:
            logger.warning(f"表格原子分块: 单表 {tokens} token 超嵌入上限 {EMBED_TOKEN_LIMIT}，允许超限整表入库（标题: {title or '无'}）")
        chunks.append(table_chunk)
        cursor = block.end()
    if tail := text[cursor:].strip():
        chunks.extend(_chunk_text(tail, chunk_token_num, delimiter, overlapped_percent))
    return chunks
