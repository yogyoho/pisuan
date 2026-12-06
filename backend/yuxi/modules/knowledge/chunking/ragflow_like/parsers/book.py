"""书籍类文本分块：标题层级识别、层级合并与 token 上限保护。"""

from __future__ import annotations

from typing import Any

from yuxi.modules.knowledge.chunking.ragflow_like import nlp
from yuxi.modules.knowledge.chunking.ragflow_like.parsers.general import unescape_delimiter
from yuxi.modules.knowledge.chunking.source_spans import SourceText, join_source_text


def chunk_markdown(markdown_content: str, parser_config: dict[str, Any] | None = None) -> list[str]:
    """书籍分块主入口：识别层级后优先层级合并，退回 naive 合并兜底。"""
    parser_config = parser_config or {}

    # 只有反引号声明的自定义切分配置需要透传；普通值对按行取段的 book 是切分配置，
    # 不是连接符，透传会把行间换行改写掉。
    delimiter = nlp.custom_delimiter_config(unescape_delimiter(str(parser_config.get("delimiter", "") or "")))
    chunk_token_num = int(parser_config.get("chunk_token_num", 512) or 512)
    overlapped_percent = int(parser_config.get("overlapped_percent", 0) or 0)

    sections = _iter_sections(markdown_content)
    if not sections:
        return []

    nlp.remove_contents_table(sections, eng=nlp.is_english(nlp.random_choices(sections, k=200)))

    bull = nlp.bullets_category(nlp.random_choices(sections, k=100))

    if bull >= 0:
        # [pisuan-custom] hierarchical_merge 每组头部都带完整祖先标题链，直接拼接会让同一面包屑
        # 在块内反复出现（bug-4116 所见「分片重复」）。按块预算合并层级产物：与前一组合共享的
        # 头部行只保留一次，预算打满新起块时恢复完整面包屑置于块首，块内无重复
        # （0.7 线行为，depth 亦沿用其现网值 5）。
        chunks = _merge_groups_to_chunks(nlp.hierarchical_merge(bull, sections, depth=5), chunk_token_num)
    else:
        chunks = nlp.naive_merge(
            sections,
            chunk_token_num=chunk_token_num,
            delimiter=delimiter,
            overlapped_percent=overlapped_percent,
        )

    if chunks:
        return _ensure_chunk_token_limit(chunks, chunk_token_num)

    return _ensure_chunk_token_limit(
        nlp.naive_merge(
            sections,
            chunk_token_num=chunk_token_num,
            delimiter=delimiter,
            overlapped_percent=overlapped_percent,
        ),
        chunk_token_num,
    )


def _iter_sections(markdown_content: str) -> list[str]:
    """逐行切段并保留字符来源，空文档返回空列表。"""
    sections: list[str] = []
    markdown_content = SourceText(markdown_content or "")
    for line in (markdown_content or "").splitlines():
        text = line.strip()
        if not text:
            continue
        sections.append(text)

    if not sections and markdown_content and markdown_content.strip():
        sections.append(markdown_content.strip())

    return sections


def _ensure_chunk_token_limit(chunks: list[str], chunk_token_num: int) -> list[str]:
    """超上限的 chunk 直接按 token 硬切。"""
    max_tokens = int(chunk_token_num or 0)
    normalized = [chunk.strip() for chunk in chunks if chunk and chunk.strip()]
    if max_tokens <= 0:
        return normalized

    protected: list[str] = []
    for chunk in normalized:
        if nlp.count_tokens(chunk) <= max_tokens:
            protected.append(chunk)
        else:
            protected.extend(nlp.hard_split_by_token_limit(chunk, max_tokens))
    return protected


def _merge_groups_to_chunks(groups: list[list[str]], chunk_token_num: int) -> list[str]:
    """[pisuan-custom] 层级产物按块预算回填合并（0.7 线 bug-4116 修复）。

    hierarchical_merge 每组头部都带完整祖先标题链，直接拼接会让同一面包屑在块内反复出现。
    与前一组合共享的头部行只保留一次；预算打满新起块时恢复完整面包屑置于块首，块首保持
    标题对齐且块内无重复。全部块经 join_source_text 组装保留字符来源（入库定位依赖）。
    """
    chunks: list[str] = []
    buf: list[str] = []
    prev: list[str] = []
    for group in groups:
        lines = join_source_text(group, "\n").splitlines() if group else []
        common = 0
        for x, y in zip(prev, lines):
            if str(x) != str(y):
                break
            common += 1
        delta = lines[common:]
        prev = lines
        if not delta:
            continue

        if not buf:
            buf = list(lines)
        elif nlp.count_tokens(str(join_source_text(buf, "\n"))) <= chunk_token_num:
            buf += delta
            continue
        else:
            chunks.append(join_source_text(buf, "\n"))
            buf = list(lines)

        if nlp.count_tokens(str(join_source_text(buf, "\n"))) > chunk_token_num:
            # 单组自身超预算：硬切后各段直接成块
            chunks.extend(nlp.hard_split_by_token_limit(str(join_source_text(buf, "\n")), chunk_token_num))
            buf = []
    if buf:
        chunks.append(join_source_text(buf, "\n"))
    return chunks
