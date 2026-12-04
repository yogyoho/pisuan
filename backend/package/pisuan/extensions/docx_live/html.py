"""docx → 语义化 HTML 渲染。

为什么不用第三方渲染器：
- 需要「段落索引 ↔ DOM 元素」严格对齐，才能做增量高亮。第三方渲染器输出的
  结构（分页容器、自动编号）与 python-docx 的 paragraphs 索引对不上。
- 不引入新的前端依赖，避免 workspace 包管理器冲突。

输出约定：每个块级元素带 data-p="<段落索引>" 与 data-rev="<段落版本>"，前端按它
定位要高亮的段、提交编辑时携带版本做乐观锁。段落默认 contenteditable，
用户可直接在面板里改正文；表格保持只读。
"""

from __future__ import annotations

from html import escape

from docx.table import Table
from docx.text.paragraph import Paragraph

from pisuan.extensions.docx_live.ops import heading_level

_BLOCK_TAGS = {1: "h1", 2: "h2", 3: "h3", 4: "h4", 5: "h5", 6: "h6"}

STYLE = """
body{margin:0;background:#fff}
.eia-doc{font-family:"FangSong","仿宋","SimSun",serif;font-size:16px;line-height:1.9;color:#000;background:#fff;padding:32px 40px;width:100%;box-sizing:border-box}
.eia-doc h1{font-size:22px;font-weight:700;text-align:center;margin:28px 0 18px;line-height:1.5}
.eia-doc h2{font-size:18px;font-weight:700;margin:22px 0 12px}
.eia-doc h3{font-size:16px;font-weight:700;margin:18px 0 10px}
.eia-doc h4,.eia-doc h5,.eia-doc h6{font-size:16px;font-weight:700;margin:14px 0 8px}
.eia-doc p{margin:0 0 12px;text-indent:2em;text-align:justify}
.eia-doc table{border-collapse:collapse;width:100%;margin:12px 0}
.eia-doc td,.eia-doc th{border:1px solid #000;padding:6px 8px;font-size:14px}
.eia-doc th{background:#e9e9e9;font-weight:700}
.eia-doc .eia-empty{color:#888}
.eia-doc .eia-flash{animation:eia-flash 1.4s ease-out}
@keyframes eia-flash{0%{background:#fff3b0}100%{background:transparent}}
.eia-doc [data-p]{position:relative;outline:none;border-radius:2px;transition:background .15s}
.eia-doc [data-p]:hover{background:#f7fafd}
.eia-doc [data-p]:focus{background:#eef5ff;box-shadow:inset 3px 0 0 #1677ff}
.eia-doc .eia-editbtn{position:absolute;right:2px;top:50%;transform:translateY(-50%);opacity:0;pointer-events:none;background:#fff;border:1px solid #d9d9d9;border-radius:4px;font-size:11px;line-height:1;padding:3px 7px;cursor:pointer;color:#8c8c8c;transition:opacity .12s;font-family:system-ui,-apple-system,sans-serif}
.eia-doc [data-p]:hover .eia-editbtn{opacity:1;pointer-events:auto}
.eia-doc .eia-editbtn:hover{color:#1677ff;border-color:#1677ff}
.eia-doc .eia-conflictflash{animation:eia-conflict 2.6s ease-out}
@keyframes eia-conflict{0%,35%{background:#fff1b8;box-shadow:inset 3px 0 0 #faad14}100%{background:transparent}}
.eia-conflictbar{position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:120;background:#fffbe6;border:1px solid #ffe58f;border-radius:6px;padding:6px 14px;font-size:12px;color:#ad6800;box-shadow:0 4px 12px rgba(0,0,0,.14);font-family:system-ui,-apple-system,sans-serif}
"""


def render_html(document, *, title: str = "", revs: dict | None = None) -> str:
    """把 python-docx Document 渲染成带段落索引与版本号的可编辑 HTML。

    revs 为 {段落索引: 版本} 映射；缺失的段落按 0 处理（与旧会话无版本表兼容）。
    """
    rev_map = revs or {}
    blocks = _iter_blocks(document)
    body: list[str] = []
    for index, block in blocks:
        if isinstance(block, Table):
            body.append(_render_table(block, index))
        else:
            body.append(_render_paragraph(block, index, rev=int(rev_map.get(str(index)) or 0)))

    if not body:
        body.append('<p class="eia-empty">（空文档）</p>')

    doc_title = escape(title) if title else ""
    return (
        "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        f"<title>{doc_title}</title><style>{STYLE}</style></head>"
        f'<body><article class="eia-doc" data-title="{doc_title}" spellcheck="false">'
        + "".join(body)
        + "</article></body></html>"
    )


def _iter_blocks(document):
    """按文档流顺序产出 (段落索引, 块)。表格独占一个索引位。

    索引与 document.paragraphs 的序号对齐：只推进段落计数器，
    表格不占用段号，用负数偏移避免与真实段落索引混淆。
    """
    from docx.oxml.ns import qn

    body = document.element.body
    paragraph_index = -1
    table_index = -1
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            paragraph_index += 1
            yield paragraph_index, Paragraph(child, document)
        elif child.tag == qn("w:tbl"):
            table_index -= 1
            yield table_index, Table(child, document)


def _render_paragraph(paragraph: Paragraph, index: int, rev: int = 0) -> str:
    text = paragraph.text
    style_name = paragraph.style.name if paragraph.style else ""
    level = heading_level(style_name)
    editable = ' contenteditable="true"'
    rev_attr = f' data-rev="{max(rev, 0)}"'

    if not text.strip():
        # 空段保留占位，保证前端索引连续可定位。
        return f'<p data-p="{index}"{rev_attr}{editable} class="eia-empty">&#8203;</p>'

    inner = _render_runs(paragraph)
    if level:
        tag = _BLOCK_TAGS.get(min(level, 6), "h6")
        return f'<{tag} data-p="{index}"{rev_attr}{editable}>{inner}</{tag}>'
    if _is_list_item(style_name):
        return f'<p data-p="{index}"{rev_attr}{editable} style="text-indent:0">•　{inner}</p>'
    return f'<p data-p="{index}"{rev_attr}{editable}>{inner}</p>'


def _render_runs(paragraph: Paragraph) -> str:
    parts: list[str] = []
    for run in paragraph.runs:
        text = escape(run.text).replace("\n", "<br>")
        if not text:
            continue
        if run.bold:
            text = f"<strong>{text}</strong>"
        if run.italic:
            text = f"<em>{text}</em>"
        if run.underline:
            text = f"<u>{text}</u>"
        parts.append(text)
    return "".join(parts) or escape(paragraph.text)


def _is_list_item(style_name: str) -> bool:
    lowered = style_name.lower()
    return "list" in lowered or style_name.startswith("列表")


def _render_table(table: Table, index: int) -> str:
    rows: list[str] = []
    for row_pos, row in enumerate(table.rows):
        cells = []
        for cell in row.cells:
            tag = "th" if row_pos == 0 else "td"
            cells.append(f"<{tag}>{escape(cell.text).replace(chr(10), '<br>')}</{tag}>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f'<table data-p="{index}">' + "".join(rows) + "</table>"
