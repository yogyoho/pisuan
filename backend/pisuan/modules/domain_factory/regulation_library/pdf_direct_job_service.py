"""原文 PDF 直连抽取任务与候选层持久化。"""

from __future__ import annotations

import json
import math
import uuid
from html import escape
from html.parser import HTMLParser
from typing import Any

from sqlalchemy import text

from pisuan.infrastructure.observability.logging import logger
from pisuan.infrastructure.postgres.manager import pg_manager
from pisuan.modules.background_jobs.dispatch import dispatch_job, register_job_in_session
from pisuan.modules.domain_factory.jobs import enqueue_domain_factory_job
from pisuan.modules.domain_factory.regulation_library.enrichment_service import _suggest_doc_code
from pisuan.modules.domain_factory.regulation_library.indicator_extractor import extract_indicators

_JOB_STATUS_COUNTS = ("queued", "running", "success", "partial", "failed", "conflict", "canceled")


async def create_pdf_extract_jobs(
    *,
    kb_id: str,
    file_ids: list[str],
    operator: str,
    engine_id: str | None = None,
    max_pages: int = 4,
    doc_codes: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """为规范 PDF 创建直连抽取任务；每个文件一个 job 和一个后台作业。

    ``engine_id`` 为 None 时读取「系统设置 - OCR 配置」的默认 OCR 解析引擎。
    """
    normalized_file_ids = [file_id.strip() for file_id in file_ids]
    if not normalized_file_ids or any(not file_id for file_id in normalized_file_ids):
        raise ValueError("file_ids 必须是非空字符串列表")
    if len(set(normalized_file_ids)) != len(normalized_file_ids):
        raise ValueError("file_ids 不能重复")

    created: list[dict[str, Any]] = []
    registered: list[str] = []
    async with pg_manager.get_async_session_context() as session:
        from pisuan.modules.documents.service import resolve_ocr_engine_id
        from pisuan.modules.system.options import system_options

        engine_id = resolve_ocr_engine_id(engine_id, (await system_options.get(session))["default_ocr_engine"])
        for file_id in normalized_file_ids:
            active = await session.scalar(
                text(
                    """
                    SELECT 1
                      FROM regulation_pdf_extract_jobs
                     WHERE kb_id = :kb_id
                       AND file_id = :file_id
                       AND engine_id = :engine_id
                       AND status IN ('queued', 'running')
                     LIMIT 1
                    """
                ),
                {"kb_id": kb_id, "file_id": file_id, "engine_id": engine_id},
            )
            if active:
                raise ValueError(f"{file_id} 已有同引擎直连抽取任务正在执行")

            file_row = (
                (
                    await session.execute(
                        text(
                            """
                        SELECT filename
                          FROM knowledge_files
                         WHERE kb_id = :kb_id AND file_id = :file_id
                        """
                        ),
                        {"kb_id": kb_id, "file_id": file_id},
                    )
                )
                .mappings()
                .first()
            )
            if file_row is None:
                raise ValueError(f"文件不存在或不属于当前规范库: {file_id}")

            chunk_code = await session.scalar(
                text(
                    """
                    SELECT tags->>'doc_code'
                      FROM knowledge_chunks
                     WHERE kb_id = :kb_id AND file_id = :file_id
                       AND tags ? 'doc_code'
                     LIMIT 1
                    """
                ),
                {"kb_id": kb_id, "file_id": file_id},
            )
            filename = str(file_row["filename"] or file_id)
            doc_code = str((doc_codes or {}).get(file_id) or chunk_code or _suggest_doc_code(filename, []))
            if not doc_code:
                raise ValueError(f"{filename} 缺少标准号，请先补充 doc_code")

            job_id = uuid.uuid4().hex
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_jobs
                        (job_id, kb_id, file_id, doc_code, doc_name, engine_id,
                         status, candidate_pages, started_by)
                    VALUES
                        (:job_id, :kb_id, :file_id, :doc_code, :doc_name, :engine_id,
                         'queued', CAST(:candidate_pages AS JSONB), :started_by)
                    """
                ),
                {
                    "job_id": job_id,
                    "kb_id": kb_id,
                    "file_id": file_id,
                    "doc_code": doc_code,
                    "doc_name": filename,
                    "engine_id": engine_id,
                    "candidate_pages": json.dumps([]),
                    "started_by": operator,
                },
            )
            # 后台作业与 job 同事务登记；投递推迟到事务提交后，
            # 避免批次中途失败回滚留下已投递的孤儿作业，或 worker 抢先读到未提交的 job
            job, _created = await register_job_in_session(
                session,
                name=f"regulation pdf direct extract {doc_code}",
                job_type="regulation_pdf_direct_extract",
                payload={"job_id": job_id},
            )
            await session.execute(
                text(
                    """
                    UPDATE regulation_pdf_extract_jobs
                       SET task_id = :task_id
                     WHERE job_id = :job_id
                    """
                ),
                {"task_id": job.id, "job_id": job_id},
            )
            created.append(
                {
                    "job_id": job_id,
                    "task_id": job.id,
                    "file_id": file_id,
                    "doc_code": doc_code,
                    "status": "queued",
                    "engine_id": engine_id,
                }
            )
            registered.append(job.id)
        await session.commit()

    for registered_job_id in registered:
        await dispatch_job(registered_job_id)
    return created


async def create_pdf_extract_retry_job(
    source_job_id: str,
    *,
    operator: str,
    expected_kb_id: str,
    pages: list[int] | None = None,
) -> dict[str, Any]:
    """为部分成功/失败任务重抽失败页：新任务仅处理指定页(默认源任务 failed_pages)。

    源任务须属于绑定库且终态为 partial/failed;失败页取自任务 result JSONB 的
    failed_pages。新任务复用源任务的文件/标准号/引擎,candidate_pages=失败页,
    result 记录 retry_of/retry_pages 供追溯;与进行中的同文件同引擎任务互斥。
    """
    async with pg_manager.get_async_session_context() as session:
        source = (
            (
                await session.execute(
                    text("SELECT * FROM regulation_pdf_extract_jobs WHERE job_id = :job_id"),
                    {"job_id": source_job_id},
                )
            )
            .mappings()
            .first()
        )
        if source is None or source["kb_id"] != expected_kb_id:
            raise ValueError(f"直连抽取任务不存在: {source_job_id}")
        if source["status"] not in {"partial", "failed"}:
            raise ValueError(f"仅部分成功/失败任务可重试失败页，当前状态: {source['status']}")

        source_result = source["result"] if isinstance(source["result"], dict) else {}
        failed_pages = [int(p) for p in (source_result.get("failed_pages") or [])]
        if pages is not None:
            try:
                target_pages = sorted({int(p) for p in pages})
            except (TypeError, ValueError) as exc:
                raise ValueError("pages 必须是正整数列表") from exc
        else:
            target_pages = sorted(set(failed_pages))
        if not target_pages:
            raise ValueError("源任务没有可重试的失败页")

        active = await session.scalar(
            text(
                """
                SELECT 1
                  FROM regulation_pdf_extract_jobs
                 WHERE kb_id = :kb_id
                   AND file_id = :file_id
                   AND engine_id = :engine_id
                   AND status IN ('queued', 'running')
                 LIMIT 1
                """
            ),
            {"kb_id": expected_kb_id, "file_id": source["file_id"], "engine_id": source["engine_id"]},
        )
        if active:
            raise ValueError("该文件已有同引擎直连抽取任务正在执行")

        new_job_id = uuid.uuid4().hex
        retry_meta = {"retry_of": source_job_id, "retry_pages": target_pages}
        await session.execute(
            text(
                """
                INSERT INTO regulation_pdf_extract_jobs
                    (job_id, kb_id, file_id, doc_code, doc_name, engine_id,
                     status, candidate_pages, result, started_by)
                VALUES
                    (:job_id, :kb_id, :file_id, :doc_code, :doc_name, :engine_id,
                     'queued', CAST(:candidate_pages AS JSONB), CAST(:result AS JSONB), :started_by)
                """
            ),
            {
                "job_id": new_job_id,
                "kb_id": source["kb_id"],
                "file_id": source["file_id"],
                "doc_code": source["doc_code"],
                "doc_name": source["doc_name"],
                "engine_id": source["engine_id"],
                "candidate_pages": json.dumps(target_pages),
                "result": json.dumps(retry_meta, ensure_ascii=False),
                "started_by": operator,
            },
        )
        job, _created = await register_job_in_session(
            session,
            name=f"regulation pdf direct extract retry {source['doc_code']}",
            job_type="regulation_pdf_direct_extract",
            payload={"job_id": new_job_id},
        )
        await session.execute(
            text("UPDATE regulation_pdf_extract_jobs SET task_id = :task_id WHERE job_id = :job_id"),
            {"task_id": job.id, "job_id": new_job_id},
        )
        await session.commit()

    await dispatch_job(job.id)
    return {
        "job_id": new_job_id,
        "task_id": job.id,
        "source_job_id": source_job_id,
        "doc_code": str(source["doc_code"] or ""),
        "file_id": str(source["file_id"]),
        "retry_pages": target_pages,
        "status": "queued",
    }


async def get_pdf_extract_job(job_id: str, kb_id: str | None = None) -> dict[str, Any] | None:
    """读取直连抽取任务；详情包含页、表格和条款候选。"""
    async with pg_manager.get_async_session_context() as session:
        job = (
            (
                await session.execute(
                    text("SELECT * FROM regulation_pdf_extract_jobs WHERE job_id = :job_id"),
                    {"job_id": job_id},
                )
            )
            .mappings()
            .first()
        )
        if job is None or (kb_id and job["kb_id"] != kb_id):
            return None

        pages = (
            (
                await session.execute(
                    text(
                        """
                    SELECT page_number, engine_id, score, markdown
                      FROM regulation_pdf_extract_pages
                     WHERE job_id = :job_id
                     ORDER BY page_number
                    """
                    ),
                    {"job_id": job_id},
                )
            )
            .mappings()
            .all()
        )
        tables = (
            (
                await session.execute(
                    text(
                        """
                    SELECT id, page_numbers, unit_no, title, table_role, table_html,
                           row_count, confidence, source_text, indicators, continuation,
                           corrected_html, edited_by, edited_at
                      FROM regulation_pdf_extract_tables
                     WHERE job_id = :job_id
                     ORDER BY id
                    """
                    ),
                    {"job_id": job_id},
                )
            )
            .mappings()
            .all()
        )
        clauses = (
            (
                await session.execute(
                    text(
                        """
                    SELECT id, page_number, clause_no, title, content, requirement_hits
                      FROM regulation_pdf_extract_clauses
                     WHERE job_id = :job_id
                     -- 点分数组逐元素比较(短数组在前)即 4.1 < 4.2 < ... < 4.10 的层级序;
                 -- 勿改回 VARCHAR 字典序。写入端正则保证 clause_no 为纯点分数字
                 ORDER BY page_number, string_to_array(clause_no, '.')::int[]
                    """
                    ),
                    {"job_id": job_id},
                )
            )
            .mappings()
            .all()
        )
        indicators = (
            (
                await session.execute(
                    text(
                        """
                    SELECT id, table_id, row_number, pollutant, metric,
                           limit_value::double precision AS limit_value,
                           unit_no, unit, condition, category, period, page_numbers, status,
                           review_note, reviewed_by, reviewed_at, published_indicator_id
                      FROM regulation_pdf_extract_indicators
                     WHERE job_id = :job_id
                     ORDER BY table_id, row_number
                    """
                    ),
                    {"job_id": job_id},
                )
            )
            .mappings()
            .all()
        )

    item = dict(job)
    item["pages"] = [dict(page) for page in pages]
    item["tables"] = [dict(table) for table in tables]
    item["clauses"] = [dict(clause) for clause in clauses]
    item["indicators"] = [dict(indicator) for indicator in indicators]
    return item


_TABLE_ALLOWED_TAGS = ("table", "tr", "td", "th", "br")
_TABLE_ALLOWED_ATTRS = ("colspan", "rowspan")


def _sanitize_table_html(html: str) -> str:
    """白名单重建候选表格 HTML:仅保留表结构标签与整数 colspan/rowspan,文本转义。"""

    class _AllowlistParser(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.parts: list[str] = []

        def handle_starttag(self, tag: str, attrs) -> None:
            if tag not in _TABLE_ALLOWED_TAGS:
                return
            if tag == "br":
                self.parts.append("<br>")
                return
            keep = "".join(f' {name}="{int(value)}"' for name, value in attrs if name in _TABLE_ALLOWED_ATTRS and value and value.isdigit())
            self.parts.append(f"<{tag}{keep}>")

        def handle_startendtag(self, tag: str, attrs) -> None:
            if tag == "br":
                self.parts.append("<br>")

        def handle_endtag(self, tag: str) -> None:
            if tag in _TABLE_ALLOWED_TAGS and tag != "br":
                self.parts.append(f"</{tag}>")

        def handle_data(self, data: str) -> None:
            self.parts.append(escape(data))

    parser = _AllowlistParser()
    parser.feed(html)
    return "".join(parser.parts)


async def save_pdf_extract_table_correction(
    table_id: int,
    *,
    corrected_html: str | None,
    kb_id: str,
    operator: str,
) -> dict[str, Any]:
    """保存候选表格的人工修正;corrected_html 为 None 表示恢复 OCR 原文。

    原始 table_html 只读保留作对照;仅影响候选阅读层,不触碰已发布指标。
    """
    if corrected_html is not None and not isinstance(corrected_html, str):
        raise ValueError("corrected_html 必须是字符串或 null")
    if corrected_html is not None and not corrected_html.strip():
        raise ValueError("修正内容不能为空")
    async with pg_manager.get_async_session_context() as session:
        owner = (
            await session.execute(
                text(
                    """
                    SELECT j.kb_id
                      FROM regulation_pdf_extract_tables t
                      JOIN regulation_pdf_extract_jobs j ON j.job_id = t.job_id
                     WHERE t.id = :table_id
                    """
                ),
                {"table_id": table_id},
            )
        ).first()
        if owner is None or owner.kb_id != kb_id:
            raise ValueError("候选表格不存在")
        if corrected_html is None:
            await session.execute(
                text(
                    """
                    UPDATE regulation_pdf_extract_tables
                       SET corrected_html = NULL, edited_by = NULL, edited_at = NULL
                     WHERE id = :table_id
                    """
                ),
                {"table_id": table_id},
            )
        else:
            # 白名单过滤后再查非空:纯注释类输入过滤后为空,拒绝入库造成"已修正"假象
            sanitized = _sanitize_table_html(corrected_html)
            if not sanitized.strip():
                raise ValueError("修正内容无效(过滤后为空)")
            await session.execute(
                text(
                    """
                    UPDATE regulation_pdf_extract_tables
                       SET corrected_html = :corrected_html,
                           edited_by = :operator,
                           edited_at = now()
                     WHERE id = :table_id
                    """
                ),
                {
                    "table_id": table_id,
                    "corrected_html": sanitized,
                    "operator": operator,
                },
            )
        await session.commit()
        updated = (
            (
                await session.execute(
                    text(
                        """
                    SELECT id, corrected_html, edited_by, edited_at
                      FROM regulation_pdf_extract_tables
                     WHERE id = :table_id
                    """
                    ),
                    {"table_id": table_id},
                )
            )
            .mappings()
            .first()
        )
        return dict(updated) if updated else {}


async def reparse_pdf_extract_table_indicators(
    table_id: int,
    *,
    kb_id: str,
    operator: str,
) -> dict[str, Any]:
    """从修正后表格重新解析候选指标行。

    仅替换 status='candidate' 行;published/discarded 是专家结论,不动。
    新行 row_number 从现有最大值之后接续,避免与已发布行冲突。
    """
    async with pg_manager.get_async_session_context() as session:
        row = (
            (
                await session.execute(
                    text(
                        """
                    SELECT t.job_id, t.unit_no, t.title, t.table_role, t.page_numbers,
                           COALESCE(t.corrected_html, t.table_html) AS source_html,
                           j.kb_id, j.doc_code
                      FROM regulation_pdf_extract_tables t
                      JOIN regulation_pdf_extract_jobs j ON j.job_id = t.job_id
                     WHERE t.id = :table_id
                    """
                    ),
                    {"table_id": table_id},
                )
            )
            .mappings()
            .first()
        )
        if row is None or row.kb_id != kb_id:
            raise ValueError("候选表格不存在")
        if row.table_role != "limit":
            raise ValueError(f"仅限值表可解析指标(当前角色: {row.table_role})")
        replaced = int(
            (
                await session.execute(
                    text(
                        """
                        SELECT count(*) AS n
                          FROM regulation_pdf_extract_indicators
                         WHERE table_id = :table_id AND status = 'candidate'
                        """
                    ),
                    {"table_id": table_id},
                )
            )
            .mappings()
            .first()["n"]
            or 0
        )

    # 与真实抽取链路(worker)同约定:doc_code 在前
    # raise_on_error=True:LLM 失败不得伪装为「0 条指标行」而清空旧候选
    indicators = await extract_indicators(row.doc_code, row.unit_no, row.source_html, raise_on_error=True)
    async with pg_manager.get_async_session_context() as session:
        await session.execute(
            text(
                """
                DELETE FROM regulation_pdf_extract_indicators
                 WHERE table_id = :table_id AND status = 'candidate'
                """
            ),
            {"table_id": table_id},
        )
        base = int(
            (
                await session.execute(
                    text(
                        """
                        SELECT COALESCE(MAX(row_number), 0) AS m
                          FROM regulation_pdf_extract_indicators
                         WHERE table_id = :table_id
                        """
                    ),
                    {"table_id": table_id},
                )
            )
            .mappings()
            .first()["m"]
            or 0
        )
        for offset, indicator in enumerate(indicators, 1):
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_indicators
                        (job_id, table_id, row_number, pollutant, metric, limit_value,
                         unit_no, unit, condition, category, period, page_numbers, status)
                    VALUES
                        (:job_id, :table_id, :row_number, :pollutant, :metric,
                         :limit_value, :unit_no, :unit, :condition, :category, :period,
                         CAST(:page_numbers AS JSONB), 'candidate')
                    """
                ),
                {
                    "job_id": row.job_id,
                    "table_id": table_id,
                    "row_number": base + offset,
                    "unit_no": row.unit_no,
                    "page_numbers": json.dumps(row.page_numbers or []),
                    **indicator,
                },
            )
        await session.execute(
            text(
                """
                UPDATE regulation_pdf_extract_tables
                   SET indicators = CAST(:indicators AS JSONB)
                 WHERE id = :table_id
                """
            ),
            {
                "table_id": table_id,
                "indicators": json.dumps(indicators, ensure_ascii=False),
            },
        )
        await session.commit()
    logger.info(f"候选表格重新解析指标: table={table_id} operator={operator} 替换={replaced} 解析={len(indicators)}")
    return {
        "table_id": table_id,
        "replaced": replaced,
        "parsed": len(indicators),
    }


async def list_pdf_extract_jobs(
    kb_id: str,
    *,
    status: str | None = None,
    file_id: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """列出直连抽取任务及进度/产物统计。"""
    filters = ["kb_id = :kb_id"]
    params: dict[str, Any] = {"kb_id": kb_id, "limit": limit}
    if status:
        filters.append("status = :status")
        params["status"] = status
    if file_id:
        filters.append("file_id = :file_id")
        params["file_id"] = file_id
    where = " AND ".join(filters)
    async with pg_manager.get_async_session_context() as session:
        total = int(
            await session.scalar(
                text(f"SELECT count(*) FROM regulation_pdf_extract_jobs WHERE {where}"),
                params,
            )
            or 0
        )
        rows = (
            (
                await session.execute(
                    text(
                        f"""
                    SELECT *
                      FROM regulation_pdf_extract_jobs
                     WHERE {where}
                     ORDER BY started_at DESC, job_id DESC
                     LIMIT :limit
                    """
                    ),
                    params,
                )
            )
            .mappings()
            .all()
        )
    return {"items": [dict(row) for row in rows], "total": total}


async def mark_pdf_extract_running(job_id: str, *, expected_task_id: str) -> None:
    """把 queued job 收敛为 running；task_id 不匹配时拒绝更新。"""
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(
            text(
                """
                UPDATE regulation_pdf_extract_jobs
                   SET status = 'running', progress = 5, updated_at = now()
                 WHERE job_id = :job_id
                   AND status = 'queued'
                   AND task_id = :task_id
                """
            ),
            {"job_id": job_id, "task_id": expected_task_id},
        )
        if result.rowcount == 0:
            raise ValueError(f"直连抽取任务不存在或已离开 queued 状态: {job_id}")
        await session.commit()


async def persist_pdf_extract_results(
    job_id: str,
    *,
    expected_task_id: str,
    report: Any,
    page_markdown: dict[int, str],
) -> dict[str, int]:
    """持久化页/表格/条款候选，并更新 job 统计。"""
    async with pg_manager.get_async_session_context() as session:
        job = (
            (
                await session.execute(
                    text(
                        """
                    SELECT task_id, status
                      FROM regulation_pdf_extract_jobs
                     WHERE job_id = :job_id
                    """
                    ),
                    {"job_id": job_id},
                )
            )
            .mappings()
            .first()
        )
        if job is None or job["task_id"] != expected_task_id:
            raise ValueError(f"直连抽取任务不匹配: {job_id}")
        if job["status"] not in {"queued", "running"}:
            raise ValueError(f"直连抽取任务已是终态: {job_id}")

        await session.execute(
            text("DELETE FROM regulation_pdf_extract_pages WHERE job_id = :job_id"),
            {"job_id": job_id},
        )
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_tables WHERE job_id = :job_id"),
            {"job_id": job_id},
        )
        await session.execute(
            text("DELETE FROM regulation_pdf_extract_clauses WHERE job_id = :job_id"),
            {"job_id": job_id},
        )

        for page_score in sorted(report.page_scores, key=lambda item: item["page_number"]):
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_pages
                        (job_id, page_number, engine_id, score, markdown)
                    VALUES
                        (:job_id, :page_number, :engine_id, :score, :markdown)
                    """
                ),
                {
                    "job_id": job_id,
                    "page_number": page_score["page_number"],
                    "engine_id": report.engine_id,
                    "score": int(page_score.get("score") or 0),
                    "markdown": page_markdown.get(page_score["page_number"], ""),
                },
            )

        for table in report.tables:
            table_id = await session.scalar(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_tables
                        (job_id, page_numbers, unit_no, title, table_role, table_html,
                         row_count, source_text, indicators, continuation)
                    VALUES
                        (:job_id, CAST(:page_numbers AS JSONB), :unit_no, :title,
                         :table_role, :table_html, :row_count, :source_text,
                         CAST(:indicators AS JSONB), :continuation)
                    RETURNING id
                    """
                ),
                {
                    "job_id": job_id,
                    "page_numbers": json.dumps(table.page_numbers),
                    "unit_no": table.unit_no,
                    "title": table.title,
                    "table_role": table.table_role,
                    "table_html": table.table_html,
                    "row_count": table.table_rows,
                    "source_text": table.source_text,
                    "indicators": json.dumps(table.indicators, ensure_ascii=False),
                    "continuation": table.continuation,
                },
            )
            for row_number, indicator in enumerate(table.indicators, 1):
                await session.execute(
                    text(
                        """
                        INSERT INTO regulation_pdf_extract_indicators
                            (job_id, table_id, row_number, pollutant, metric, limit_value,
                         unit_no, unit, condition, category, period, page_numbers, status)
                        VALUES
                            (:job_id, :table_id, :row_number, :pollutant, :metric,
                         :limit_value, :unit_no, :unit, :condition, :category, :period,
                             CAST(:page_numbers AS JSONB), 'candidate')
                        """
                    ),
                    {
                        "job_id": job_id,
                        "table_id": table_id,
                        "row_number": row_number,
                        "unit_no": table.unit_no,
                        "page_numbers": json.dumps(table.page_numbers),
                        **indicator,
                    },
                )

        for clause in report.clauses:
            await session.execute(
                text(
                    """
                    INSERT INTO regulation_pdf_extract_clauses
                        (job_id, page_number, clause_no, title, content, requirement_hits)
                    VALUES
                        (:job_id, :page_number, :clause_no, :title, :content, :requirement_hits)
                    ON CONFLICT (job_id, page_number, clause_no) DO UPDATE SET
                        title = EXCLUDED.title,
                        content = EXCLUDED.content,
                        requirement_hits = EXCLUDED.requirement_hits
                    """
                ),
                {
                    "job_id": job_id,
                    "page_number": clause.page_number,
                    "clause_no": clause.clause_no,
                    "title": clause.title,
                    "content": clause.content,
                    "requirement_hits": clause.requirement_hits,
                },
            )

        await session.execute(
            text(
                """
                UPDATE regulation_pdf_extract_jobs
                   SET total_pages = :total_pages,
                       total_tables = :total_tables,
                       total_clauses = :total_clauses,
                       candidate_pages = CAST(:candidate_pages AS JSONB),
                       progress = 90,
                       updated_at = now()
                 WHERE job_id = :job_id
                """
            ),
            {
                "total_pages": report.pdf_pages,
                "total_tables": len(report.tables),
                "total_clauses": len(report.clauses),
                "candidate_pages": json.dumps(report.candidate_pages),
                "job_id": job_id,
            },
        )
        await session.commit()

    return {
        "pages": report.pdf_pages,
        "tables": len(report.tables),
        "clauses": len(report.clauses),
    }


async def finish_pdf_extract_job(
    job_id: str,
    status: str,
    *,
    expected_task_id: str,
    error_message: str | None = None,
    result: dict[str, Any] | None = None,
) -> None:
    """guarded 收敛直连抽取任务终态。"""
    if status not in {"success", "partial", "failed", "canceled", "conflict"}:
        raise ValueError(f"不支持的直连抽取任务终态: {status}")
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(
            text(
                """
                UPDATE regulation_pdf_extract_jobs
                   SET status = CAST(:status AS VARCHAR),
                       progress = 100,
                       error_message = :error_message,
                       result = CAST(:result AS JSONB),
                       finished_at = now(),
                       updated_at = now()
                 WHERE job_id = :job_id
                   AND status IN ('queued', 'running')
                   AND task_id = :task_id
                """
            ),
            {
                "job_id": job_id,
                "status": status,
                "task_id": expected_task_id,
                "error_message": error_message,
                "result": json.dumps(result, ensure_ascii=False) if result else None,
            },
        )
        if result.rowcount == 0:
            raise ValueError(f"直连抽取任务不存在或已是终态: {job_id}")
        await session.commit()


async def cancel_pdf_extract_job(job_id: str, *, expected_task_id: str) -> bool:
    """取消仍处 active 状态的直连抽取 job。"""
    async with pg_manager.get_async_session_context() as session:
        result = await session.execute(
            text(
                """
                UPDATE regulation_pdf_extract_jobs
                   SET status = 'canceled',
                       progress = 100,
                       error_message = 'cancelled',
                       finished_at = now(),
                       updated_at = now()
                 WHERE job_id = :job_id
                   AND status IN ('queued', 'running')
                   AND task_id = :task_id
                """
            ),
            {"job_id": job_id, "task_id": expected_task_id},
        )
        await session.commit()
        return result.rowcount > 0


async def get_pdf_extract_job_status(job_id: str, task_id: str) -> dict[str, Any] | None:
    """供作业的终态钩子校验 job 与后台作业对齐。"""
    async with pg_manager.get_async_session_context() as session:
        row = (
            (
                await session.execute(
                    text(
                        """
                    SELECT status, task_id
                      FROM regulation_pdf_extract_jobs
                     WHERE job_id = :job_id
                    """
                    ),
                    {"job_id": job_id},
                )
            )
            .mappings()
            .first()
        )
    if row is None or row["task_id"] != task_id:
        return None
    return dict(row)


async def get_pdf_extract_indicator_candidate(candidate_id: int) -> dict[str, Any] | None:
    """读取候选指标及其任务库归属。"""
    async with pg_manager.get_async_session_context() as session:
        row = (
            (
                await session.execute(
                    text(
                        """
                    SELECT i.*, j.kb_id
                      FROM regulation_pdf_extract_indicators i
                      JOIN regulation_pdf_extract_jobs j ON j.job_id = i.job_id
                     WHERE i.id = :candidate_id
                    """
                    ),
                    {"candidate_id": candidate_id},
                )
            )
            .mappings()
            .first()
        )
    return dict(row) if row else None


async def _apply_indicator_review(
    session: Any,
    candidate_id: int,
    *,
    action: str,
    operator: str,
    updates: dict[str, Any] | None = None,
    note: str | None = None,
    skip_processed: bool = False,
    expected_kb_id: str | None = None,
) -> dict[str, Any]:
    """单条候选审核的事务内核心：不加锁外层、不提交，由调用方统一提交。

    skip_processed=True 时（批量场景），已处理候选直接返回 skipped 而不报错；
    expected_kb_id 提供时校验候选归属，跨库候选按行报错。
    """
    updates = updates or {}
    reviewable = ("pollutant", "metric", "limit_value", "unit", "condition", "category", "period")
    candidate = (
        (
            await session.execute(
                text(
                    """
                SELECT i.*, j.doc_code, j.doc_name, j.kb_id
                  FROM regulation_pdf_extract_indicators i
                  JOIN regulation_pdf_extract_jobs j ON j.job_id = i.job_id
                 WHERE i.id = :candidate_id
                 FOR UPDATE OF i
                """
                ),
                {"candidate_id": candidate_id},
            )
        )
        .mappings()
        .first()
    )
    if candidate is None:
        raise ValueError(f"候选指标不存在: {candidate_id}")
    if expected_kb_id and candidate["kb_id"] != expected_kb_id:
        raise ValueError("候选指标不属于当前绑定知识库")
    if candidate["status"] not in {"candidate"}:
        if skip_processed:
            return {"candidate_id": candidate_id, "skipped": True}
        raise ValueError("候选指标已处理，不可重复操作")

    after = {key: candidate.get(key) for key in ("pollutant", "metric", "limit_value", "unit", "condition", "category", "period")}
    if action in {"confirm", "modify", "save_only"}:
        for key, value in updates.items():
            if key not in reviewable:
                raise ValueError(f"不允许修改字段: {key}")
            if key == "limit_value":
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError("限值必须是有限数字")
                numeric_value = float(value)
                if not math.isfinite(numeric_value) or numeric_value < 0:
                    raise ValueError("限值必须是不小于 0 的有限数字")
                after[key] = numeric_value
            elif not isinstance(value, str):
                raise ValueError(f"{key} 必须是字符串")
            else:
                after[key] = value.strip()

    if action in {"confirm", "modify", "save_only"}:
        if not str(after.get("pollutant") or "").strip():
            raise ValueError("pollutant 不能为空")
        if after.get("limit_value") is None:
            raise ValueError("limit_value 不能为空")

    published_indicator_id = candidate.get("published_indicator_id")
    if action == "save_only":
        await session.execute(
            text(
                """
                UPDATE regulation_pdf_extract_indicators
                   SET pollutant = :pollutant, metric = :metric, limit_value = :limit_value,
                       unit = :unit, condition = :condition, category = :category, period = :period,
                       review_note = :note, updated_at = now()
                 WHERE id = :candidate_id
                """
            ),
            {
                "candidate_id": candidate_id,
                "note": note,
                **after,
            },
        )
        return {
            "candidate_id": candidate_id,
            "doc_code": str(candidate["doc_code"] or ""),
            "action": action,
            "status": "candidate",
            "published_indicator_id": published_indicator_id,
            "after": after,
        }
    if action in {"confirm", "modify"}:
        indicator_id = published_indicator_id or uuid.uuid4().hex
        await session.execute(
            text(
                """
                INSERT INTO standard_indicators
                    (id, doc_code, unit_no, pollutant, metric, limit_value,
                     unit, condition, category, period, verified_at, verified_by,
                     source, doc_name, table_key, review_state, review_note,
                     conflict_state, updated_at)
                VALUES
                    (:id, :doc_code, :unit_no, :pollutant, :metric, :limit_value,
                     :unit, :condition, :category, :period, now(), :operator,
                     'pdf_direct', :doc_name, :table_key, 'published', :note,
                     'none', now())
                ON CONFLICT (id) DO UPDATE SET
                    pollutant = EXCLUDED.pollutant,
                    metric = EXCLUDED.metric,
                    limit_value = EXCLUDED.limit_value,
                    unit = EXCLUDED.unit,
                    condition = EXCLUDED.condition,
                    category = EXCLUDED.category,
                    period = EXCLUDED.period,
                    review_state = 'published',
                    review_note = EXCLUDED.review_note,
                    updated_at = now()
                """
            ),
            {
                **after,
                "id": indicator_id,
                "doc_code": candidate["doc_code"],
                "unit_no": candidate["unit_no"],
                "doc_name": candidate["doc_name"],
                "table_key": str(candidate["job_id"]),
                "operator": operator,
                "note": note,
            },
        )
        status = "published"
        indicator_id_final = indicator_id
    else:
        indicator_id_final = published_indicator_id
        status = "discarded"
        if indicator_id_final:
            await session.execute(
                text(
                    """
                    UPDATE standard_indicators
                       SET review_state = 'discarded',
                           discarded_at = now(),
                           discarded_by = :operator,
                           review_note = :note,
                           updated_at = now()
                     WHERE id = :indicator_id
                    """
                ),
                {"indicator_id": indicator_id_final, "operator": operator, "note": note},
            )

    await session.execute(
        text(
            """
            UPDATE regulation_pdf_extract_indicators
               SET status = :status,
                   review_note = :note,
                   reviewed_by = :operator,
                   reviewed_at = now(),
                   published_indicator_id = :indicator_id,
                   pollutant = :pollutant,
                   metric = :metric,
                   limit_value = :limit_value,
                   unit = :unit,
                   condition = :condition,
                   category = :category,
                   period = :period,
                   updated_at = now()
             WHERE id = :candidate_id
            """
        ),
        {
            "status": status,
            "note": note,
            "operator": operator,
            "indicator_id": indicator_id_final,
            "candidate_id": candidate_id,
            **after,
        },
    )

    return {
        "candidate_id": candidate_id,
        "doc_code": str(candidate["doc_code"] or ""),
        "action": action,
        "status": status,
        "published_indicator_id": indicator_id_final,
        "after": after if action in {"confirm", "modify"} else {},
    }


def _validate_review_action(action: str, updates: dict[str, Any] | None) -> None:
    """校验审核动作与字段修改的合法性；批量路径不允许携带 updates。"""
    if action not in {"confirm", "modify", "discard", "save_only"}:
        raise ValueError(f"不支持的候选指标动作: {action}")
    if updates:
        for key in updates:
            if key not in ("pollutant", "metric", "limit_value", "unit", "condition", "category", "period"):
                raise ValueError(f"不允许修改字段: {key}")


async def review_pdf_extract_indicator(
    candidate_id: int,
    *,
    action: str,
    operator: str,
    updates: dict[str, Any] | None = None,
    note: str | None = None,
    expected_kb_id: str | None = None,
) -> dict[str, Any]:
    """确认/修改/丢弃原文直连指标候选；确认后发布为 reviewed 行。"""
    updates = updates or {}
    if not isinstance(updates, dict):
        raise ValueError("updates 必须是对象")
    if note is not None and not isinstance(note, str):
        raise ValueError("note 必须是字符串")
    _validate_review_action(action, updates)
    async with pg_manager.get_async_session_context() as session:
        result = await _apply_indicator_review(
            session,
            candidate_id,
            action=action,
            operator=operator,
            updates=updates,
            note=note,
            expected_kb_id=expected_kb_id,
        )
        await session.commit()
    # 提交后把已核验限值的物化(refs commit/push/传播,实测 ~50s)转入后台任务,
    # 不阻塞核验请求;导出幂等,失败可由下一次核验或重试自愈。
    if result["status"] in {"published", "discarded"} and result.get("doc_code"):
        await enqueue_domain_factory_job(
            name=f"limits materialize {result['doc_code']}",
            job_type="limits_materialize",
            payload={"doc_code": str(result["doc_code"]), "operator": operator},
        )
    return result


async def review_pdf_extract_indicators_batch(
    candidate_ids: list[int],
    *,
    action: str,
    operator: str,
    note: str | None = None,
    expected_kb_id: str | None = None,
) -> dict[str, Any]:
    """批量确认/丢弃候选指标（按抽取原样发布，不支持逐行改值）。

    单行失败不阻塞整批：已处理行计 skipped，非法行计入 failed 明细；
    全部行在同一事务内提交。
    """
    _validate_review_action(action, None)
    # 批量按抽取原样发布/丢弃，不支持逐行改值语义（modify 仅限单条路径）
    if action not in {"confirm", "discard"}:
        raise ValueError(f"批量审核仅支持 confirm/discard，收到: {action}")
    if not candidate_ids:
        raise ValueError("candidate_ids 不能为空")
    # KB 归属在 executor 处 fail-closed：未提供绑定库时拒绝整批而非放行跨库候选
    if not expected_kb_id:
        raise ValueError("expected_kb_id 不能为空")
    published = 0
    discarded = 0
    skipped = 0
    failed: list[dict[str, Any]] = []
    doc_codes_touched: dict[str, bool] = {}
    async with pg_manager.get_async_session_context() as session:
        for candidate_id in candidate_ids:
            try:
                result = await _apply_indicator_review(
                    session,
                    candidate_id,
                    action=action,
                    operator=operator,
                    note=note,
                    skip_processed=True,
                    expected_kb_id=expected_kb_id,
                )
            except ValueError as e:
                failed.append({"candidate_id": candidate_id, "error": str(e)})
                continue
            if result.get("skipped"):
                skipped += 1
            else:
                if result["status"] == "published":
                    published += 1
                else:
                    discarded += 1
                doc_codes_touched[result["doc_code"]] = True
        await session.commit()

    # 提交后按受影响 doc_code 入队后台物化(导出幂等,失败不阻塞核验结果)
    materialization = []
    for doc_code in sorted(doc_codes_touched):
        await enqueue_domain_factory_job(
            name=f"limits materialize {doc_code}",
            job_type="limits_materialize",
            payload={"doc_code": doc_code, "operator": operator},
        )
        materialization.append({"doc_code": doc_code, "queued": True})
    return {
        "action": action,
        "total": len(candidate_ids),
        "published": published,
        "discarded": discarded,
        "skipped": skipped,
        "failed": failed,
        "materialization": materialization,
    }
