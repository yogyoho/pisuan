"""docx 文档操作：以「段落索引 + 标题锚点」为寻址单位。

为什么不用字符偏移（WorkBuddy 的做法）：
- docx 的正文分散在 word/document.xml 的 w:p/w:r 树里，同一段文字会被
  rPr、bookmarkStart、fldChar 切碎，字符偏移需要自己重建全文并反查，成本高且脆弱。
- 报告写作的真实意图单元是「章 / 节 / 段」，不是第几个字符。
因此这里以段落索引为主键，辅以标题文本锚定，语义更贴近写作场景。

所有写入都返回受影响的段落索引，供前端做增量高亮，不做整篇重渲染。
"""

from __future__ import annotations

import io
import re

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

HEADING_STYLE_RE = re.compile(r"^(?:Heading|标题)\s*(\d+)$", re.IGNORECASE)


class DocxOpError(Exception):
    """文档操作错误。"""


def heading_level(style_name: str | None) -> int:
    """返回标题层级；非标题返回 0。"""
    if not style_name:
        return 0
    match = HEADING_STYLE_RE.match(style_name.strip())
    if match:
        return int(match.group(1))
    return 0


class DocxDocument:
    """对 python-docx Document 的轻量包装，提供按段落寻址的读写。"""

    def __init__(self, content: bytes):
        self._buffer = io.BytesIO(content)
        try:
            self.doc = Document(self._buffer)
        except Exception as exc:  # noqa: BLE001 - 交由上层统一转成 DocxOpError
            raise DocxOpError(f"无法解析 docx：{exc}") from exc

    # -- 读取 -------------------------------------------------------------

    def paragraph_count(self) -> int:
        return len(self.doc.paragraphs)

    def paragraph_text(self, index: int) -> str:
        return self._require(index).text

    def outline(self) -> list[dict]:
        """全部标题及其索引，供 agent 概览文档结构。"""
        items = []
        for index, para in enumerate(self.doc.paragraphs):
            level = heading_level(para.style.name if para.style else None)
            if level and para.text.strip():
                items.append({"index": index, "level": level, "text": para.text.strip()})
        return items

    def find(self, query: str, *, exact: bool = False) -> list[int]:
        """按文本查找段落索引。exact 为真时要求整段相等。"""
        needle = query.strip()
        if not needle:
            return []
        hits = []
        for index, para in enumerate(self.doc.paragraphs):
            text = para.text.strip()
            if (text == needle) if exact else (needle in text):
                hits.append(index)
        return hits

    def section_range(self, heading_text: str) -> tuple[int, int, int]:
        """定位标题所在节的范围，返回 (heading_index, start, end)。

        end 为下一个同级或更高级标题的索引（独占）；找不到标题抛错。
        start 等于 heading_index + 1，即标题之后的第一段。
        """
        needle = heading_text.strip()
        target_index = -1
        target_level = 0
        for index, para in enumerate(self.doc.paragraphs):
            level = heading_level(para.style.name if para.style else None)
            if not level:
                continue
            if target_index < 0:
                if para.text.strip() == needle or (needle and needle in para.text.strip()):
                    target_index = index
                    target_level = level
                continue
            if level <= target_level:
                return target_index, target_index + 1, index
        if target_index < 0:
            raise DocxOpError(f"未找到标题：{heading_text}")
        return target_index, target_index + 1, self.paragraph_count()

    # -- 写入 -------------------------------------------------------------

    def set_paragraph_text(self, index: int, text: str) -> int:
        """替换整段文字，保留首个 run 的字符格式，清除其余 run。"""
        para = self._require(index)
        runs = para.runs
        if not runs:
            para.add_run(text)
            return index
        runs[0].text = text
        for extra in runs[1:]:
            extra._element.getparent().remove(extra._element)
        return index

    def insert_paragraph_after(self, index: int, text: str, *, style: str | None = None) -> int:
        """在指定段落之后插入新段，返回新段索引。"""
        anchor = self._require(index)
        new_para = self.doc.add_paragraph(text)
        if style:
            try:
                new_para.style = self.doc.styles[style]
            except KeyError as exc:
                raise DocxOpError(f"样式不存在：{style}") from exc
        anchor._p.addnext(new_para._p)
        return index + 1

    def append_paragraph(
        self, text: str, *, style: str | None = None, heading_level: int = 0
    ) -> int:
        """在文末追加一段。heading_level>0 时套用 Heading N 样式（构建新章节用）。

        style 显式给定优先；其次是 heading_level；都没有则用正文默认样式。
        """
        para = self.doc.add_paragraph(text)
        target = style
        if target is None and heading_level and heading_level > 0:
            target = f"Heading {int(heading_level)}"
        if target:
            try:
                para.style = self.doc.styles[target]
            except KeyError as exc:
                raise DocxOpError(f"样式不存在：{target}") from exc
        return self.paragraph_count() - 1

    def delete_paragraph(self, index: int) -> int:
        para = self._require(index)
        element = para._p
        parent = element.getparent()
        if parent is not None:
            parent.remove(element)
        return index

    def clear_section_body(self, heading_text: str) -> int:
        """清空某一节标题下的正文段落，返回删除条数。"""
        _heading_index, start, end = self.section_range(heading_text)
        for index in range(end - 1, start - 1, -1):
            self.delete_paragraph(index)
        return end - start

    def replace_in_paragraph(self, index: int, old: str, new: str, *, all_occurrences: bool = False) -> int:
        """段内文本替换，返回替换次数。

        逐 run 拼接后再回填首个命中的 run，保证不破坏跨 run 的短语
        （Word 常把一个词切成多个 run）。
        """
        para = self._require(index)
        if not para.runs or not old:
            return 0
        combined = "".join(run.text for run in para.runs)
        count = combined.count(old)
        if count == 0:
            return 0
        replaced = combined.replace(old, new) if all_occurrences else combined.replace(old, new, 1)
        para.runs[0].text = replaced
        for run in para.runs[1:]:
            run.text = ""
        return count if all_occurrences else 1

    def ensure_style(self, name: str, *, size_pt: float | None = None) -> None:
        """确保样式存在；不存在则基于正文新建。供首次写入时兜底。"""
        try:
            style = self.doc.styles[name]
        except KeyError:
            style = self.doc.styles.add_style(name, 1)
        if size_pt is not None:
            style.font.size = Pt(size_pt)

    # -- 输出 -------------------------------------------------------------

    def to_bytes(self) -> bytes:
        out = io.BytesIO()
        self.doc.save(out)
        return out.getvalue()

    def plain_text(self) -> str:
        return "\n".join(para.text for para in self.doc.paragraphs)

    # -- 内部 -------------------------------------------------------------

    def _require(self, index: int):
        total = self.paragraph_count()
        if not isinstance(index, int) or index < 0 or index >= total:
            raise DocxOpError(f"段落索引越界：{index}（共 {total} 段）")
        return self.doc.paragraphs[index]


def count_words(text: str) -> int:
    """中文按字、英文按词粗略统计，用于给前端展示增量字数。"""
    chinese = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9]+", text))
    return chinese + words
