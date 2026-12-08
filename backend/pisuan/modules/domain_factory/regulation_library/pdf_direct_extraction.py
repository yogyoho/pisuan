"""原文 PDF 直连抽取原型。

该模块只做四份代表性文件的原表识别验证，不写 standard_indicators。
DeepSeek-OCR 用于还原候选页；RapidOCR 仅用于扫描件候选页预筛。
"""

from __future__ import annotations

import asyncio
import json
import re
import tempfile
import time
from dataclasses import asdict, dataclass, field
from html import unescape
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
from pypdf import PdfReader
from sqlalchemy import text

from pisuan.infrastructure.minio.client import get_minio_client
from pisuan.infrastructure.observability.logging import logger
from pisuan.infrastructure.postgres.manager import pg_manager
from pisuan.modules.domain_factory.document_text import (
    append_rows,
    drop_first_row,
    header_cells,
    markdown_to_html,
)
from pisuan.modules.domain_factory.regulation_library.indicator_extractor import extract_indicators
from pisuan.modules.domain_factory.regulation_library.table_role_classifier import classify_table_role_by_title
from pisuan.modules.domain_factory.regulation_library.table_splitter import split_table_units

_TABLE_RE = re.compile(r"<table\b[^>]*>.*?</table\s*>", re.IGNORECASE | re.DOTALL)
_UNIT_RE = re.compile(r"(?:mg/L|mg/l|μg/m3|μg/m³|mg/m³|mg/kg|dB\(A\)|pH|t/d|kg/d)", re.I)
_TABLE_TITLE_RE = re.compile(r"表\s*[A-Z0-9]{0,3}[\d-]*")
_TABLE_TITLE_LINE_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?表\s*(\d[\d-]*)\s*(.*)$",
    re.MULTILINE,
)
_CONTINUATION_LINE_RE = re.compile(r"^\s*续\s*表\s*$", re.MULTILINE)
_CLAUSE_HEADING_RE = re.compile(r"^#{1,6}\s*(\d+(?:\.\d+){0,4})\s*(.*)$")
_CLAUSE_LINE_RE = re.compile(r"^(\d+(?:\.\d+){1,4})\s*(.*)$")
_REQUIREMENT_RE = re.compile(r"(?:应|应当|必须|不得|严禁|禁止|宜)")
_MAX_CANDIDATE_PAGES = 4


REPRESENTATIVE_FILES = {
    "file_e3b028": "GB 18599-2020",
    "file_ababa8": "GB 36600-2018",
    "file_2583cf": "GB 8978-1996",
    "file_248892": "GB 3838-2002",
}


@dataclass(slots=True)
class DirectTableCandidate:
    page_number: int
    page_numbers: list[int]
    unit_no: str
    title: str
    table_role: str
    table_html: str
    markdown_chars: int
    table_rows: int
    source_text: str
    indicators: list[dict[str, Any]]
    continuation: bool


@dataclass(slots=True)
class DirectClauseCandidate:
    page_number: int
    clause_no: str
    title: str
    content: str
    requirement_hits: int


@dataclass(slots=True)
class DirectExtractReport:
    file_id: str
    engine_id: str
    kb_id: str
    doc_code: str
    filename: str
    pdf_pages: int
    text_layer: bool
    candidate_pages: list[int]
    page_scores: list[dict[str, Any]]
    tables: list[DirectTableCandidate]
    clauses: list[DirectClauseCandidate]
    started_at: float
    finished_at: float
    errors: list[str]
    # 页级抽取失败的页码(A2 单表失败继续);空列表 = 全部页抽取成功
    failed_pages: list[int] = field(default_factory=list)


def score_pdf_page(page_text: str) -> dict[str, Any]:
    """按表标题、单位、数值行和限值关键词为 PDF 页打分。"""
    normalized = page_text or ""
    table_titles = _TABLE_TITLE_RE.findall(normalized)
    units = _UNIT_RE.findall(normalized)
    numeric_lines = [line for line in normalized.splitlines() if re.search(r"\d+(?:\.\d+)?", line) and len(re.sub(r"\s+", "", line)) > 8]
    requirements = re.findall(r"(?:最高允许|排放浓度|质量标准|限值|标准值|mg/L|μg/m³|mg/m³)", normalized, re.I)
    is_toc = bool(re.search(r"目\s*次|目录", normalized)) and not units
    score = len(units) * 10 + len(set(table_titles)) + min(len(numeric_lines), 30) + min(len(requirements), 20)
    if is_toc:
        score = 0
    return {
        "score": score,
        "table_titles": sorted(set(table_titles)),
        "unit_hits": len(units),
        "numeric_lines": len(numeric_lines),
        "limit_keyword_hits": len(requirements),
    }


def select_candidate_pages(
    page_texts: list[str],
    *,
    max_pages: int = _MAX_CANDIDATE_PAGES,
) -> tuple[list[int], list[dict[str, Any]]]:
    """选择最可能包含结构化表格的 1-based 页码。"""
    scored = [(index + 1, score_pdf_page(page_text)) for index, page_text in enumerate(page_texts)]
    candidates = [(page, score) for page, score in scored if score["score"] > 0]
    candidates.sort(key=lambda pair: (-pair[1]["score"], pair[0]))
    selected = sorted(page for page, _score in candidates[:max_pages])
    evidence = [{"page_number": page, **score} for page, score in scored if page in selected]
    evidence.sort(key=lambda item: item["page_number"])
    return selected, evidence


def _table_layout_events(markdown: str) -> list[dict[str, Any]]:
    """提取页面中的显式表标题和续表标记，按原文位置排序。"""
    events: list[dict[str, Any]] = []
    for match in _TABLE_TITLE_LINE_RE.finditer(markdown):
        events.append(
            {
                "position": match.start(),
                "kind": "title",
                "unit_no": f"表{match.group(1)}",
                "title": match.group(2).strip(),
            }
        )
    for match in _CONTINUATION_LINE_RE.finditer(markdown):
        events.append({"position": match.start(), "kind": "continuation"})
    return sorted(events, key=lambda item: item["position"])


def _table_positions(markdown: str) -> list[int]:
    """定位 Markdown 管道表和内嵌 HTML 表的起始位置。"""
    positions = [match.start() for match in re.finditer(r"(?m)(?:^\|.*\n)+", markdown)]
    positions.extend(match.start() for match in re.finditer(r"<table\b", markdown, re.I))
    return sorted(positions)


def _match_table_events(markdown: str, table_count: int) -> list[dict[str, Any] | None]:
    """为页面中的每张表匹配最近的显式标题/续表事件。"""
    events = _table_layout_events(markdown)
    positions = _table_positions(markdown)
    if not positions:
        return [None] * table_count

    matched: list[dict[str, Any] | None] = []
    event_cursor = 0
    for position in positions[:table_count]:
        prior = [(index, event) for index, event in enumerate(events) if event["position"] <= position and index >= event_cursor]
        if prior:
            index, event = prior[-1]
            event_cursor = index + 1
            matched.append(event)
            continue
        upcoming = events[event_cursor : event_cursor + 1]
        if upcoming:
            event_cursor += 1
            matched.append(upcoming[0])
            continue
        matched.append(None)
    return matched


async def extract_table_candidates(
    page_number: int,
    markdown: str,
    *,
    source_page_text: str = "",
    extract_limit_rows: bool = False,
) -> list[DirectTableCandidate]:
    """从单页 OCR/解析 Markdown 中抽取候选表。"""
    html = markdown_to_html(markdown)
    units = split_table_units(html)
    layout_events = _match_table_events(markdown, len(units))
    candidates: list[DirectTableCandidate] = []
    for index, unit in enumerate(units):
        event = layout_events[index] if index < len(layout_events) else None
        continuation = bool(event and event["kind"] == "continuation")
        unit_no = unit["unit_no"]
        title = unit["title"]
        if event and event["kind"] == "title":
            unit_no = event["unit_no"]
            title = unescape(re.sub(r"<[^>]+>", "", event["title"])).strip()
        elif continuation:
            unit_no = f"{unit['unit_no']}（续）" if unit["unit_no"] != "表?" else "表?（续）"
        fast_role = classify_table_role_by_title(unit["title"])
        row_count = len(re.findall(r"<tr\b", unit["table_content"], re.I)) - 1
        candidates.append(
            DirectTableCandidate(
                page_number=page_number,
                page_numbers=[page_number],
                unit_no=unit_no,
                title=title,
                table_role=(classify_table_role_by_title(title) or fast_role or "review_pending"),
                table_html=unit["table_content"],
                markdown_chars=len(markdown),
                table_rows=max(row_count, 0),
                source_text=source_page_text[:1000],
                indicators=[],
                continuation=continuation,
            )
        )

    if extract_limit_rows:
        for candidate in candidates:
            if candidate.table_role != "limit":
                continue
            candidate.indicators = await extract_indicators(
                candidate.unit_no,
                candidate.title or candidate.unit_no,
                candidate.table_html,
            )
    return candidates


def merge_direct_table_candidates(
    candidates: list[DirectTableCandidate],
) -> list[DirectTableCandidate]:
    """按续表标记和表头一致性合并跨页表格候选。"""
    merged: list[DirectTableCandidate] = []
    for candidate in sorted(candidates, key=lambda item: item.page_number):
        if not candidate.continuation or not merged:
            merged.append(candidate)
            continue

        previous = merged[-1]
        if header_cells(previous.table_html) != header_cells(candidate.table_html):
            merged.append(candidate)
            continue

        previous.table_html = append_rows(
            previous.table_html,
            drop_first_row(candidate.table_html),
        )
        previous.page_numbers = [*previous.page_numbers, *candidate.page_numbers]
        previous.table_rows += candidate.table_rows
        previous.title = previous.title or candidate.title
        previous.unit_no = previous.unit_no if previous.unit_no != "表?" else candidate.unit_no
        if previous.table_role == "review_pending":
            previous.table_role = candidate.table_role

    return merged


async def extract_clause_candidates(
    page_number: int,
    markdown: str,
) -> list[DirectClauseCandidate]:
    """抽取条款级技术要求候选，保留条款编号、正文和页码。"""
    if re.search(r"目\s*次|目录", markdown) and not _REQUIREMENT_RE.search(markdown):
        return []

    clauses: list[DirectClauseCandidate] = []
    current: DirectClauseCandidate | None = None
    for raw_line in (markdown or "").splitlines():
        line = re.sub(r"<[^>]+>", "", raw_line).strip()
        if not line:
            continue

        heading = _CLAUSE_HEADING_RE.match(line)
        clause = _CLAUSE_LINE_RE.match(line)
        if heading:
            match = heading
        elif clause:
            match = clause
        else:
            if current is not None:
                current.content = f"{current.content}\n{line}".strip()
            continue

        if current is not None:
            clauses.append(current)
        clause_no = match.group(1)
        title = match.group(2).strip()
        current = DirectClauseCandidate(
            page_number=page_number,
            clause_no=clause_no,
            title=title,
            content=title,
            requirement_hits=len(_REQUIREMENT_RE.findall(title)),
        )

    if current is not None:
        clauses.append(current)

    for clause in clauses:
        clause.content = clause.content[:4000]
        clause.requirement_hits = len(_REQUIREMENT_RE.findall(clause.content))
    return [clause for clause in clauses if "." in clause.clause_no]


async def _download_pdf(file_id: str, target_dir: Path, doc_code: str | None = None) -> tuple[Path, str, str, str]:
    async with pg_manager.get_async_session_context() as session:
        row = (
            (
                await session.execute(
                    text(
                        """
                    SELECT kb_id, file_id, filename, path
                      FROM knowledge_files
                      WHERE file_id = :file_id
                    """
                    ),
                    {"file_id": file_id},
                )
            )
            .mappings()
            .one()
        )

    object_key = str(row["path"] or "").split("/knowledgebases/", 1)[-1]
    if not object_key:
        raise ValueError(f"文件没有 MinIO 对象路径: file_id={file_id}")
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{file_id}.pdf"
    get_minio_client().client.fget_object("knowledgebases", object_key, str(target))
    resolved_doc_code = doc_code or REPRESENTATIVE_FILES.get(file_id) or row["filename"]
    return target, str(row["kb_id"]), str(row["filename"]), resolved_doc_code


def _inspect_pdf(path: Path) -> tuple[int, bool, list[str]]:
    reader = PdfReader(str(path))
    page_texts = []
    for page in reader.pages:
        try:
            page_texts.append(page.extract_text() or "")
        except Exception:
            page_texts.append("")
    text_layer = any(len(re.sub(r"\s+", "", item)) > 50 for item in page_texts)
    return len(reader.pages), text_layer, page_texts


async def _scan_pages_with_rapid_ocr(path: Path) -> list[str]:
    # 解析层惰性导入：docling 在它的模块顶层，提前导入会破坏知识路由的导入守卫测试
    from pisuan.modules.documents.service import resolve_parse_options

    options = await resolve_parse_options({"ocr_engine": "rapid_ocr"})
    pdf = pdfium.PdfDocument(str(path))
    pages: list[str] = []
    try:
        with tempfile.TemporaryDirectory(prefix="regulation-ocr-prescan-") as directory:
            for index in range(len(pdf)):
                logger.info(f"RapidOCR 预筛页 {index + 1}/{len(pdf)}: {path.name}")
                bitmap = pdf[index].render(scale=2).to_pil()
                pages.append(await _ocr_page_image(bitmap, options=options, output_dir=Path(directory) / f"page-{index + 1}"))
    finally:
        pdf.close()
    return pages


async def _resolve_engine_id(engine_id: str | None) -> str:
    """解析本次抽取实际使用的 OCR 引擎。

    未显式指定时读取「系统设置 - OCR 配置」中的默认 OCR 解析引擎，
    与知识库上传等其它入口保持同一配置源，避免各业务线各自硬编码。
    """
    from pisuan.modules.documents.service import resolve_ocr_engine_id
    from pisuan.modules.system.options import system_options

    default_engine = (await system_options.get())["default_ocr_engine"]
    return resolve_ocr_engine_id(engine_id, default_engine)


async def _ocr_page_image(bitmap: Any, *, options: Any, output_dir: Path) -> str:
    """单张页图走解析层入口取 Markdown；输出目录须事先不存在（与上游 parse 的约定一致）。"""
    from pisuan.infrastructure.document_parsing.parser import parse as parse_document

    image_path = output_dir.with_suffix(".png")
    await asyncio.to_thread(bitmap.save, image_path, "PNG")
    result = await parse_document(image_path, output_dir, options)
    return await asyncio.to_thread(result.markdown_path.read_text, encoding="utf-8")


async def _ocr_pages_with_engine(
    path: Path,
    page_numbers: list[int],
    engine_id: str | None = None,
) -> dict[int, str]:
    """只对候选页按指定引擎做 OCR，返回 {页码: Markdown}。

    0.7 线直接调用解析器的单图方法（process_image），各引擎的方法名并不统一。上游 0.8 的引擎契约
    只有文件级的 process_file，所以这里仍把页渲染成图片（2 倍缩放，与原实现一致），再经解析层入口
    逐张处理；引擎配置只解析一次，不在每页重复读取。
    """
    from pisuan.modules.documents.service import resolve_parse_options

    engine_id = await _resolve_engine_id(engine_id)
    options = await resolve_parse_options({"ocr_engine": engine_id})
    pdf = pdfium.PdfDocument(str(path))
    result: dict[int, str] = {}
    try:
        with tempfile.TemporaryDirectory(prefix="regulation-ocr-") as directory:
            for page_number in page_numbers:
                index = page_number - 1
                logger.info(f"{engine_id} 抽取页 {page_number}/{len(pdf)}: {path.name}")
                bitmap = pdf[index].render(scale=2).to_pil()
                result[page_number] = await _ocr_page_image(bitmap, options=options, output_dir=Path(directory) / f"page-{page_number}")
    finally:
        pdf.close()
    return result


async def extract_pdf_file(
    file_id: str,
    *,
    output_dir: Path,
    max_pages: int = _MAX_CANDIDATE_PAGES,
    extract_limit_rows: bool = False,
    engine_id: str | None = None,
    candidate_pages: list[int] | None = None,
    doc_code: str | None = None,
    page_markdown_sink: dict[int, str] | None = None,
) -> DirectExtractReport:
    """对任意 PDF 执行原文直连抽取，只输出候选结果和验证证据。

    ``engine_id`` 为 None 时使用系统设置中的默认 OCR 解析引擎。
    """
    started_at = time.time()
    errors: list[str] = []
    engine_id = await _resolve_engine_id(engine_id)
    path, kb_id, filename, doc_code = await _download_pdf(
        file_id,
        target_dir=output_dir / "pdf",
        doc_code=doc_code,
    )
    pdf_pages, text_layer, text_pages = await asyncio.to_thread(_inspect_pdf, path)

    if candidate_pages is not None:
        selected_pages = sorted(set(candidate_pages))
        page_scores = [{"page_number": page, **score_pdf_page(text_pages[page - 1] if text_layer else "")} for page in selected_pages]
    elif text_layer:
        selected_pages, page_scores = select_candidate_pages(text_pages, max_pages=max_pages)
    else:
        scanned_pages = await _scan_pages_with_rapid_ocr(path)
        selected_pages, page_scores = select_candidate_pages(scanned_pages, max_pages=max_pages)

    page_markdown = await _ocr_pages_with_engine(path, selected_pages, engine_id)
    if page_markdown_sink is not None:
        page_markdown_sink.update(page_markdown)
    file_output = output_dir / f"{file_id}-{engine_id}"
    for page_number, markdown in page_markdown.items():
        file_output.mkdir(parents=True, exist_ok=True)
        (file_output / f"page-{page_number:02d}.md").write_text(markdown, encoding="utf-8")
    tables: list[DirectTableCandidate] = []
    clauses: list[DirectClauseCandidate] = []
    failed_pages: list[int] = []
    for page_number in selected_pages:
        source_text = text_pages[page_number - 1] if text_layer else page_markdown.get(page_number, "")
        # 单页失败不阻塞其余页(A2 单表失败继续):失败页记入 errors/failed_pages 供重试与 partial 收敛
        try:
            tables.extend(
                await extract_table_candidates(
                    page_number,
                    page_markdown.get(page_number, ""),
                    source_page_text=source_text,
                    extract_limit_rows=extract_limit_rows,
                )
            )
            clauses.extend(
                await extract_clause_candidates(
                    page_number,
                    source_text if text_layer else page_markdown.get(page_number, ""),
                )
            )
        except Exception as exc:
            message = f"第 {page_number} 页候选抽取失败: {exc}"
            errors.append(message)
            failed_pages.append(page_number)
            logger.warning(message)
    tables = merge_direct_table_candidates(tables)

    report = DirectExtractReport(
        file_id=file_id,
        engine_id=engine_id,
        kb_id=kb_id,
        doc_code=doc_code,
        filename=filename,
        pdf_pages=pdf_pages,
        text_layer=text_layer,
        candidate_pages=selected_pages,
        page_scores=page_scores,
        tables=tables,
        clauses=clauses,
        started_at=started_at,
        finished_at=time.time(),
        errors=errors,
        failed_pages=failed_pages,
    )

    file_output = output_dir / file_id
    file_output.mkdir(parents=True, exist_ok=True)
    (file_output / "report.json").write_text(
        json.dumps(asdict(report), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    for index, table in enumerate(tables, 1):
        (file_output / f"table-{table.page_number:02d}-{index:02d}.html").write_text(
            table.table_html,
            encoding="utf-8",
        )
    (file_output / "clauses.json").write_text(
        json.dumps([asdict(item) for item in clauses], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (file_output / "clauses.md").write_text(
        "\n\n".join(f"### {item.clause_no} {item.title}\n\n{item.content}" for item in clauses),
        encoding="utf-8",
    )
    return report


async def extract_representative_file(
    file_id: str,
    *,
    output_dir: Path,
    max_pages: int = _MAX_CANDIDATE_PAGES,
    extract_limit_rows: bool = False,
    engine_id: str | None = None,
    candidate_pages: list[int] | None = None,
) -> DirectExtractReport:
    """兼容原型入口：只允许四类代表文件。"""
    if file_id not in REPRESENTATIVE_FILES:
        raise ValueError(f"原型阶段仅支持代表文件: {', '.join(REPRESENTATIVE_FILES)}")
    return await extract_pdf_file(
        file_id,
        output_dir=output_dir,
        max_pages=max_pages,
        extract_limit_rows=extract_limit_rows,
        engine_id=engine_id,
        candidate_pages=candidate_pages,
    )


async def extract_representative_files(
    *,
    output_dir: Path,
    file_ids: list[str] | None = None,
    max_pages: int = _MAX_CANDIDATE_PAGES,
    extract_limit_rows: bool = False,
    engine_id: str | None = None,
    candidate_pages_by_file: dict[str, list[int]] | None = None,
) -> list[DirectExtractReport]:
    """按四类代表文件执行直连抽取原型。"""
    requested = file_ids or list(REPRESENTATIVE_FILES)
    unknown = set(requested) - set(REPRESENTATIVE_FILES)
    if unknown:
        raise ValueError(f"原型阶段不支持文件: {', '.join(sorted(unknown))}")
    return [
        await extract_representative_file(
            file_id,
            output_dir=output_dir,
            max_pages=max_pages,
            extract_limit_rows=extract_limit_rows,
            engine_id=engine_id,
            candidate_pages=(candidate_pages_by_file or {}).get(file_id),
        )
        for file_id in requested
    ]
