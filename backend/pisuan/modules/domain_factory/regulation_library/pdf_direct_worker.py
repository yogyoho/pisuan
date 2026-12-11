"""原文 PDF 直连抽取 durable task 编排。"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any

from pisuan.infrastructure.observability.logging import logger
from pisuan.modules.domain_factory.jobs import TaskHookOutcome
from pisuan.modules.domain_factory.regulation_library import pdf_direct_job_service as job_service
from pisuan.modules.domain_factory.regulation_library.indicator_extractor import extract_indicators
from pisuan.modules.domain_factory.regulation_library.pdf_direct_extraction import extract_pdf_file
from pisuan.modules.domain_factory.regulation_library.table_role_classifier import TableRoleClassifier


def _terminal_status_for(report) -> tuple[str, str | None]:
    """按抽取报告收敛任务终态。

    有失败且有产物(表格/条款)→ partial;有失败且零产物 → failed;
    无失败 → success。错误摘要逐条以「；」连接，供卡片与详情展示。
    """
    if not report.errors:
        return "success", None
    message = "；".join(report.errors)
    if report.tables or report.clauses:
        return "partial", message
    return "failed", message


async def run_pdf_direct_extract(context) -> dict[str, Any]:
    job_id = str(context.payload.get("job_id") or "")
    if not job_id:
        raise ValueError("直连抽取 job_id 缺失")
    job = await job_service.get_pdf_extract_job(job_id)
    if job is None:
        raise ValueError(f"直连抽取任务不存在: {job_id}")
    if job["status"] != "queued":
        raise ValueError(f"直连抽取任务不是 queued 状态: {job_id}")

    try:
        await context.raise_if_cancelled()
    except asyncio.CancelledError:
        await _converge_cancelled(job_id, context.job_id)
        raise

    await job_service.mark_pdf_extract_running(
        job_id,
        expected_task_id=context.job_id,
    )
    await context.set_progress(5.0, "开始原文 PDF 直连抽取")

    page_markdown: dict[int, str] = {}
    try:
        with tempfile.TemporaryDirectory(prefix=f"regulation-pdf-{job_id}-") as temp_dir:
            # 重试任务携带 candidate_pages(失败页),只重抽这些页
            retry_pages = job["candidate_pages"] if isinstance(job.get("candidate_pages"), list) else None
            report = await extract_pdf_file(
                job["file_id"],
                output_dir=Path(temp_dir),
                max_pages=4,
                engine_id=job["engine_id"],
                doc_code=job["doc_code"],
                page_markdown_sink=page_markdown,
                candidate_pages=retry_pages or None,
            )
        await _classify_and_extract_indicator_candidates(
            report,
            doc_code=job["doc_code"],
        )
        await context.set_progress(90.0, "原文解析完成，写入候选层")
        summary = await job_service.persist_pdf_extract_results(
            job_id,
            expected_task_id=context.job_id,
            report=report,
            page_markdown=page_markdown,
        )
    except asyncio.CancelledError:
        await _converge_cancelled(job_id, context.job_id)
        raise
    except Exception as exc:
        await _converge_failed(job_id, str(exc), context.job_id)
        raise

    try:
        await context.raise_if_cancelled()
    except asyncio.CancelledError:
        await _converge_cancelled(job_id, context.job_id)
        raise

    # A2 单表失败继续:按报告收敛终态(有失败有产物=partial,零产物=failed)
    terminal_status, error_message = _terminal_status_for(report)
    result = {
        "job_id": job_id,
        "failed_pages": report.failed_pages,
        **summary,
        "engine_id": job["engine_id"],
    }
    await finish_pdf_direct_extract(
        job_id,
        terminal_status,
        error_message=error_message,
        result=result,
        expected_task_id=context.job_id,
    )
    await context.set_progress(100.0, "原文直连抽取完成")
    await context.set_result(result)
    return result


async def finish_pdf_direct_extract(
    job_id: str,
    status: str,
    *,
    expected_task_id: str,
    error_message: str | None = None,
    result: dict | None = None,
) -> None:
    """委托候选层服务收敛 job 终态。"""
    await job_service.finish_pdf_extract_job(
        job_id,
        status,
        expected_task_id=expected_task_id,
        error_message=error_message,
        result=result,
    )


async def fail_pdf_direct_extract(session, task_record, error: str):
    """作业收尾时同步收敛直连抽取 job。

    上游 0.8 没有独立的取消钩子，取消路径也调用本函数：排队中的作业被取消时 handler 不会运行，
    job 的取消收敛只能在这里完成，所以先按作业记录上的取消标记分流。
    """
    if getattr(task_record, "cancel_requested", 0):
        return await cancel_pdf_direct_extract(session, task_record)
    job_id = (task_record.payload or {}).get("job_id")
    if not job_id:
        return None
    try:
        await job_service.finish_pdf_extract_job(
            job_id,
            "failed",
            expected_task_id=task_record.id,
            error_message=error,
        )
        return TaskHookOutcome(status="failed", message="原文直连抽取失败")
    except ValueError:
        job = await job_service.get_pdf_extract_job_status(job_id, task_record.id)
        if job is None:
            return None
        if job["status"] in {"success", "partial"}:
            return TaskHookOutcome(status="success", message="原文直连抽取已完成")
        if job["status"] in {"failed", "conflict"}:
            return TaskHookOutcome(status="failed", message="原文直连抽取失败")
        return None


async def cancel_pdf_direct_extract(session, task_record):
    """在作业记录所在的事务内把直连抽取 job 收敛为 canceled，并返回作业应对齐的终态。"""
    job_id = (task_record.payload or {}).get("job_id")
    if not job_id:
        return None
    job = await job_service.get_pdf_extract_job_status(job_id, task_record.id)
    if job and job["status"] in {"success", "partial"}:
        return TaskHookOutcome(status="success", message="原文直连抽取已完成")
    try:
        cancelled = await job_service.cancel_pdf_extract_job(
            job_id,
            expected_task_id=task_record.id,
        )
    except Exception as exc:
        logger.exception("原文直连抽取取消收敛失败")
        raise exc
    if not cancelled:
        return None
    return TaskHookOutcome(status="cancelled", message="原文直连抽取已取消")


async def _converge_cancelled(job_id: str, task_id: str) -> None:
    try:
        await job_service.cancel_pdf_extract_job(job_id, expected_task_id=task_id)
    except Exception:
        logger.exception("原文直连抽取取消收敛失败；继续传播取消")


async def _converge_failed(job_id: str, error: str, task_id: str) -> None:
    try:
        await job_service.finish_pdf_extract_job(
            job_id,
            "failed",
            expected_task_id=task_id,
            error_message=error,
        )
    except Exception:
        logger.exception("原文直连抽取失败收敛失败；继续传播原始异常")


async def _classify_and_extract_indicator_candidates(report, *, doc_code: str) -> None:
    """对表格候选做角色判别；limit 表继续抽取指标候选。"""
    classifier = TableRoleClassifier()
    for table in report.tables:
        try:
            if table.table_role == "review_pending":
                table.table_role = await classifier.classify(
                    doc_code,
                    table.unit_no,
                    table.title,
                    table.table_html,
                )
            if table.table_role != "limit":
                continue
            table.indicators = await extract_indicators(
                doc_code,
                table.unit_no,
                table.table_html,
            )
        except Exception as exc:
            message = f"表格候选解析失败 {table.unit_no}: {exc}"
            report.errors.append(message)
            logger.warning(message)
