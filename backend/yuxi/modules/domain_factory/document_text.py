"""文档文本的纯函数工具：Markdown 转 HTML、HTML 表格的表头比对与续表拼接。

[pisuan-custom] 取自 0.7 线 knowledge/parser/table_merge.py（三个表格辅助函数）与
knowledge/parser/unified.py（_markdown_to_html），函数体原样。上游 0.8 的文档解析层没有对应物。
两个使用方都在领域工厂模块内：法规库的 PDF 原文直连抽取、ETL 流水线解析步骤。

A9 批次迁入完整的国标表格处理链路（跨页断表合并等）时，这些函数随 table_merge 整体归位。
"""

import re
import unicodedata

from markdown_it import MarkdownIt

_FIRST_ROW_RE = re.compile(r"<tr\b[^>]*>[\s\S]*?</tr>", re.IGNORECASE)
_CELL_RE = re.compile(r"<t[dh]\b[^>]*>([\s\S]*?)</t[dh]>", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")

# OCR 易混字符折叠（仅用于表头比对，I/i/l 与全角竖线常被混识为 1）
_HEADER_FOLD = str.maketrans({"I": "1", "i": "1", "l": "1", "｜": "1"})


def markdown_to_html(markdown: str) -> str:
    """将 Markdown 全文转换为 HTML（启用表格扩展，供 ETL 表格提取）。"""
    return MarkdownIt("commonmark", {"typographer": True}).enable("table").render(markdown)


def _normalize_cell(text: str) -> str:
    plain = _TAG_RE.sub("", text)
    folded = unicodedata.normalize("NFKC", plain).translate(_HEADER_FOLD)
    return re.sub(r"\s+", "", folded)


def header_cells(table_html: str) -> list[str]:
    """提取表格首行的归一化单元格文本（空表返回 []）。"""
    first_row = _FIRST_ROW_RE.search(table_html)
    if not first_row:
        return []
    return [_normalize_cell(cell) for cell in _CELL_RE.findall(first_row.group(0))]


def drop_first_row(table_html: str) -> str:
    """去掉表格的首行（续片里逐字重复的表头）。"""
    row = _FIRST_ROW_RE.search(table_html)
    if not row:
        return table_html
    return table_html[: row.start()] + table_html[row.end() :]


def append_rows(prev_html: str, continuation_html: str) -> str:
    """把续片表体行追加到前表（续片标记行与间隙由调用方丢弃）。"""
    continuation_inner = re.sub(r"^<table\b[^>]*>|</table>\s*$", "", continuation_html.strip(), flags=re.IGNORECASE)
    prev_inner = re.sub(r"</table>\s*$", "", prev_html, flags=re.IGNORECASE)
    return prev_inner + continuation_inner + "</table>"
