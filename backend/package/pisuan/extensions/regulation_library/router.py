"""标准规范库 API - /api/regulation-library/*"""

from __future__ import annotations

import traceback
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query
from fastapi.responses import Response

from server.utils.auth_middleware import get_admin_user
from pisuan.extensions.regulation_library import enrichment_service
from pisuan.extensions.regulation_library import quality_report_service
from pisuan.extensions.regulation_library.enrichment_service import EnrichRunStateError
from pisuan.extensions.regulation_library.models import ensure_schema
from pisuan.services.standard_governance_service import get_standard_governance_snapshot
from pisuan.services.standard_registry_service import import_reference_registry
from pisuan.extensions.regulation_library.enrichment_service import retry_regulation_extract_table
from pisuan.extensions.regulation_library.enrichment_service import review_standard_indicator
from pisuan.extensions.regulation_library import pdf_direct_job_service
from pisuan.services.task_service import (
    TaskCancellationUnsupportedError,
    TaskNotCancellableError,
    TaskNotFoundError,
    tasker,
)
from pisuan.storage.postgres.models_knowledge import KnowledgeFile
from pisuan.storage.postgres.models_business import User
from pisuan.utils import logger

regulation_library = APIRouter(prefix="/regulation-library", tags=["Regulation Library"])


@regulation_library.get("/quality/report")
async def get_quality_report(
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """返回标准规范库直连抽取质量诊断报告：覆盖度 KPI 与可操作问题清单。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    if not bound_kb_id:
        raise HTTPException(status_code=400, detail="尚未绑定标准规范库知识库")
    try:
        return await quality_report_service.build_quality_report(bound_kb_id)
    except Exception as e:
        logger.error(f"质量诊断报告查询失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"质量诊断报告查询失败: {str(e)}")


@regulation_library.get("/documents")
async def list_documents(
    kb_id: str | None = Query(None, description="标准规范库知识库 ID；省略时读取全局绑定"),
    keyword: str | None = Query(None),
  status: str | None = Query(None, description="empty/indexed/queued/running/success/partial/failed/conflict/canceled"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """列出规范文档、加工状态与指标分层统计。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    if kb_id and kb_id != bound_kb_id:
        raise HTTPException(status_code=400, detail="kb_id 与当前部署绑定的标准规范库不一致")
    try:
        resolved_kb_id = bound_kb_id
        if not resolved_kb_id:
            return {
                "kb_id": "",
                "bound": False,
                "items": [],
                "total": 0,
                "page": page,
                "page_size": page_size,
                "summary": {
                    "documents": 0,
                    "enriched": 0,
                    "indexed": 0,
                    "empty": 0,
                    "indicators": 0,
                    "verified": 0,
  "status_counts": {},
                },
            }
        return await enrichment_service.list_regulation_documents(
            resolved_kb_id,
            keyword=keyword,
  status=status,
            page=page,
            page_size=page_size,
        )
    except Exception as e:
        logger.error(f"规范文档列表查询失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"规范文档列表查询失败: {str(e)}")


@regulation_library.get("/kb/binding")
async def get_binding(current_user: User = Depends(get_admin_user)) -> dict[str, Any]:
    """读取当前部署绑定的标准规范库。"""
    return {"kb_id": await enrichment_service.get_bound_kb_id()}


@regulation_library.get("/governance/standards")
async def get_standard_governance(
    domain: str = Query("all", description="all / eia / general"),
    source: str = Query("all", description="all / registry / postgres / enrich / expert"),
    layer: str = Query("all", description="all / authority / reviewed / candidate / conflict / discarded"),
    keyword: str = Query("", description="匹配 doc_code、标题、污染物或 unit_no"),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """返回 references 注册表、canonical registry 与 PostgreSQL 限值行的统一治理快照。"""
    try:
        await ensure_schema()
        return await get_standard_governance_snapshot(
            domain=domain,
            source=source,
            layer=layer,
            keyword=keyword,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=f"标准注册表文件缺失: {str(e)}")
    except Exception as e:
        logger.error(f"标准限值治理快照查询失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"标准限值治理快照查询失败: {str(e)}")


@regulation_library.post("/governance/registry/import")
async def import_reference_registry_endpoint(
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """将 references standards projection 导入 DB canonical registry；checksum 不变时幂等。"""
    try:
        return await import_reference_registry(operator=current_user.username)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"标准注册表导入失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"标准注册表导入失败: {str(e)}")


@regulation_library.post("/governance/tables/retry")
async def retry_regulation_extract_table_endpoint(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """重试 failed/skipped 表格，并同步收敛 run 与 partial_summary。"""
    run_id = str(payload.get("run_id") or "").strip()
    unit_no = str(payload.get("unit_no") or "").strip()
    if not run_id or not unit_no:
        raise HTTPException(status_code=400, detail="run_id 与 unit_no 必填")
    try:
        return await retry_regulation_extract_table(
            run_id=run_id,
            unit_no=unit_no,
            operator=current_user.username,
        )
    except EnrichRunStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as e:
        logger.error(f"表格重试失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"表格重试失败: {str(e)}")


@regulation_library.post("/kb/bind")
async def bind_knowledge_base(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """手动绑定当前部署的标准规范库。"""
    try:
        kb_id = await enrichment_service.bind_kb(payload.get("kb_id") or "", current_user.username)
        return {"success": True, "kb_id": kb_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"规范库绑定失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"规范库绑定失败: {str(e)}")


@regulation_library.post("/enrich")
async def enrich_file(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """对已入库的规范文档执行富化（条款解析+指标提取+建图）"""
    try:
        kb_id = payload.get("kb_id", "")
        file_id = payload.get("file_id", "")
        doc_code = payload.get("doc_code", "")
        doc_name = payload.get("doc_name", "")
        doc_type = payload.get("doc_type", "technical_standard")
        if not kb_id or not file_id or not doc_code:
            raise HTTPException(status_code=400, detail="kb_id/file_id/doc_code 必填")
        bound_kb_id = await enrichment_service.get_bound_kb_id()
        if kb_id != bound_kb_id:
            raise HTTPException(status_code=400, detail="kb_id 与当前部署绑定的标准规范库不一致")
        run_id = await enrichment_service.start_enrich_run(
            kb_id,
            file_id,
            doc_code,
            doc_name,
            doc_type,
            current_user.username,
        )
        try:
            result = await enrichment_service.enrich_regulation_file(kb_id, file_id, doc_code, doc_name, doc_type)
        except enrichment_service.StandardConflictError as e:
            await enrichment_service.finish_enrich_run(run_id, "conflict", error_message=str(e))
            raise
        except Exception as e:
            await enrichment_service.finish_enrich_run(run_id, "failed", error_message=str(e))
            raise
        if "error" in result:
            error = str(result["error"])
            await enrichment_service.finish_enrich_run(run_id, "failed", error_message=error)
            raise HTTPException(status_code=400, detail=error)
        await enrichment_service.finish_enrich_run(run_id, "success", result=result)
        return {"success": True, "result": result}
    except HTTPException:
        raise
    except enrichment_service.StandardConflictError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except enrichment_service.EnrichRunInProgressError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        logger.error(f"规范富化失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"富化失败: {str(e)}")


@regulation_library.post("/jobs")
async def enqueue_regulation_jobs(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """批量创建规范富化运行，并为每份文件排入一个 durable 任务。"""
    file_ids = payload.get("file_ids")
    if (
        not isinstance(file_ids, list)
        or not file_ids
        or any(not isinstance(file_id, str) or not file_id.strip() for file_id in file_ids)
    ):
        raise HTTPException(status_code=400, detail="file_ids 必须是非空列表")
    if "options" in payload:
        raise HTTPException(status_code=400, detail="options 尚未受 worker 支持，不能传入")
    explicit_kb_id = str(payload.get("kb_id") or "").strip()
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    if explicit_kb_id and explicit_kb_id != bound_kb_id:
        raise HTTPException(status_code=400, detail="kb_id 与当前部署绑定的标准规范库不一致")
    if not bound_kb_id:
        raise HTTPException(status_code=400, detail="当前部署未绑定标准规范库")
    try:
        return await enrichment_service.enqueue_batch_enrich_jobs(
            file_ids,
            current_user.username,
            tasker,
        )
    except enrichment_service.EnrichRunInProgressError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"批量规范富化排入失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"批量规范富化排入失败: {str(e)}")


@regulation_library.get("/jobs")
async def list_regulation_jobs(
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    kb_id: str | None = Query(None),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """列出规范富化 durable 任务及其绑定运行。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    if kb_id and kb_id != bound_kb_id:
        raise HTTPException(status_code=400, detail="kb_id 与当前部署绑定的标准规范库不一致")
    if not bound_kb_id:
        raise HTTPException(status_code=400, detail="当前部署未绑定标准规范库")
    try:
        return await enrichment_service.list_enrich_jobs(bound_kb_id, status, limit)
    except Exception as e:
        logger.error(f"规范富化任务列表查询失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"规范富化任务列表查询失败: {str(e)}")


@regulation_library.post("/jobs/{task_id}/cancel")
async def cancel_regulation_job(
    task_id: str,
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """通过 dedicated cancel hook 取消规范富化 durable 任务并收敛运行。"""
    try:
        bound_kb_id = await enrichment_service.get_bound_kb_id()
        job = await enrichment_service.get_enrich_job_task(task_id, bound_kb_id)
        if job is None:
            raise HTTPException(status_code=404, detail="规范富化任务不存在")
        task = await tasker.cancel_task(task_id)
    except TaskNotFoundError as exc:
        raise HTTPException(status_code=404, detail="规范富化任务不存在") from exc
    except TaskCancellationUnsupportedError as exc:
        if exc.reason == "unsupported_handler_version":
            raise HTTPException(
                status_code=409,
                detail="Task cancellation is not supported for this handler version",
            ) from exc
        raise HTTPException(status_code=400, detail="规范富化任务不支持取消") from exc
    except TaskNotCancellableError as exc:
        raise HTTPException(status_code=409, detail="规范富化任务已是终态") from exc
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"规范富化任务取消失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"规范富化任务取消失败: {str(e)}")
    return {"success": True, "task": asdict(task) if task is not None else None}


@regulation_library.post("/pdf-extract/jobs")
async def create_pdf_extract_jobs(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """创建原文 PDF 直连抽取任务；结果只进入候选层。"""
    file_ids = payload.get("file_ids")
    if (
        not isinstance(file_ids, list)
        or not file_ids
        or any(not isinstance(file_id, str) or not file_id.strip() for file_id in file_ids)
    ):
        raise HTTPException(status_code=400, detail="file_ids 必须是非空列表")
    doc_codes_payload = payload.get("doc_codes")
    if doc_codes_payload is not None and not isinstance(doc_codes_payload, dict):
        raise HTTPException(status_code=400, detail="doc_codes 必须是对象")
    doc_codes = {
        str(file_id): str(doc_code)
        for file_id, doc_code in (doc_codes_payload or {}).items()
    }
    # 不指定引擎时交由 job service 读取「系统设置 - OCR 配置」的默认 OCR 解析引擎
    engine_id = str(payload.get("engine_id") or "").strip() or None
    max_pages = int(payload.get("max_pages") or 4)
    if max_pages < 1 or max_pages > 20:
        raise HTTPException(status_code=400, detail="max_pages 必须在 1-20 之间")
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    if not bound_kb_id:
        raise HTTPException(status_code=400, detail="当前部署未绑定标准规范库")
    try:
        jobs = await pdf_direct_job_service.create_pdf_extract_jobs(
            kb_id=bound_kb_id,
            file_ids=file_ids,
            operator=current_user.username,
            tasker=tasker,
            engine_id=engine_id,
            max_pages=max_pages,
            doc_codes=doc_codes,
        )
        return {"jobs": jobs}
    except ValueError as e:
        raise HTTPException(status_code=409 if "正在执行" in str(e) else 400, detail=str(e))
    except Exception as e:
        logger.error(f"原文直连抽取任务创建失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"原文直连抽取任务创建失败: {str(e)}")


@regulation_library.post("/pdf-extract/jobs/{job_id}/retry")
async def retry_pdf_extract_failed_pages(
    job_id: str = Path(...),
    payload: dict[str, Any] = Body(default={}),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """重抽部分成功/失败任务的失败页：创建仅处理失败页的新直连任务。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    if not bound_kb_id:
        raise HTTPException(status_code=400, detail="当前部署未绑定标准规范库")
    pages = payload.get("pages")
    if pages is not None and (
        not isinstance(pages, list)
        or any(not isinstance(p, int) or isinstance(p, bool) or p < 1 for p in pages)
    ):
        raise HTTPException(status_code=400, detail="pages 必须是正整数列表")
    try:
        return await pdf_direct_job_service.create_pdf_extract_retry_job(
            job_id,
            operator=current_user.username,
            tasker=tasker,
            expected_kb_id=bound_kb_id,
            pages=pages,
        )
    except ValueError as e:
        raise HTTPException(status_code=409 if "正在执行" in str(e) else 400, detail=str(e))
    except Exception as e:
        logger.error(f"失败页重试创建失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"失败页重试创建失败: {str(e)}")


@regulation_library.get("/pdf-extract/jobs")
async def list_pdf_extract_jobs(
    status: str | None = Query(None),
    file_id: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    kb_id: str | None = Query(None),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """列出原文 PDF 直连抽取任务。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    if kb_id and kb_id != bound_kb_id:
        raise HTTPException(status_code=400, detail="kb_id 与当前部署绑定的标准规范库不一致")
    try:
        return await pdf_direct_job_service.list_pdf_extract_jobs(
            bound_kb_id,
            status=status,
            file_id=file_id,
            limit=limit,
        )
    except Exception as e:
        logger.error(f"原文直连抽取任务查询失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"原文直连抽取任务查询失败: {str(e)}")


@regulation_library.get("/pdf-extract/jobs/{job_id}")
async def get_pdf_extract_job(
    job_id: str = Path(...),
    kb_id: str | None = Query(None),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """读取原文直连抽取任务及其候选结果。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    try:
        job = await pdf_direct_job_service.get_pdf_extract_job(job_id, bound_kb_id)
    except Exception as e:
        logger.error(f"原文直连抽取详情查询失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"原文直连抽取详情查询失败: {str(e)}")
    if job is None:
        raise HTTPException(status_code=404, detail="原文直连抽取任务不存在")
    return job


@regulation_library.get("/pdf-extract/jobs/{job_id}/indicators")
async def list_pdf_extract_indicators(
    job_id: str = Path(...),
    status: str | None = Query(None),
    kb_id: str | None = Query(None),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """列出原文直连抽取的指标候选。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    job = await pdf_direct_job_service.get_pdf_extract_job(job_id, bound_kb_id)
    if job is None:
        raise HTTPException(status_code=404, detail="原文直连抽取任务不存在")
    indicators = job["indicators"]
    if status:
        indicators = [item for item in indicators if item["status"] == status]
    return {"items": indicators, "total": len(indicators)}


@regulation_library.post("/pdf-extract/indicators/{candidate_id}/review")
async def review_pdf_extract_indicator(
    candidate_id: int = Path(...),
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """确认/修改/丢弃原文直连指标候选；确认后发布为 reviewed 行。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    candidate = await pdf_direct_job_service.get_pdf_extract_indicator_candidate(candidate_id)
    if candidate is None or candidate["kb_id"] != bound_kb_id:
        raise HTTPException(status_code=404, detail="候选指标不存在")
    try:
        return await pdf_direct_job_service.review_pdf_extract_indicator(
            candidate_id,
            action=str(payload.get("action") or ""),
            operator=current_user.username,
            updates=payload.get("updates") or {},
            note=payload.get("note"),
            expected_kb_id=bound_kb_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"原文直连指标审查失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"原文直连指标审查失败: {str(e)}")


@regulation_library.post("/pdf-extract/indicators/batch-review")
async def batch_review_pdf_extract_indicators(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """批量确认/丢弃原文直连指标候选；确认按抽取原样发布为 reviewed 行。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    if not bound_kb_id:
        raise HTTPException(status_code=400, detail="当前部署未绑定标准规范库")
    candidate_ids = payload.get("candidate_ids")
    action = payload.get("action")
    if not isinstance(candidate_ids, list) or not candidate_ids:
        raise HTTPException(status_code=400, detail="candidate_ids 不能为空")
    if not all(isinstance(cid, int) for cid in candidate_ids):
        raise HTTPException(status_code=400, detail="candidate_ids 必须全为整数")
    if action not in {"confirm", "discard"}:
        raise HTTPException(status_code=400, detail="action 仅支持 confirm/discard")
    note = payload.get("note")
    if note is not None and not isinstance(note, str):
        raise HTTPException(status_code=400, detail="note 必须是字符串")
    try:
        result = await pdf_direct_job_service.review_pdf_extract_indicators_batch(
            candidate_ids,
            action=action,
            operator=current_user.username,
            note=note,
            expected_kb_id=bound_kb_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return result


@regulation_library.post("/pdf-extract/tables/{table_id}/correction")
async def save_pdf_extract_table_correction(
    table_id: int = Path(...),
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """保存/恢复原文直连候选表格的人工修正;corrected_html 为空表示恢复 OCR 原文。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    try:
        return await pdf_direct_job_service.save_pdf_extract_table_correction(
            table_id,
            corrected_html=payload.get("corrected_html"),
            kb_id=bound_kb_id,
            operator=current_user.username,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"候选表格修正保存失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"候选表格修正保存失败: {str(e)}")


@regulation_library.post("/pdf-extract/tables/{table_id}/reparse-indicators")
async def reparse_pdf_extract_table_indicators(
    table_id: int = Path(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """从修正后表格重新解析候选指标行;仅替换 candidate,已发布行不动。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    try:
        return await pdf_direct_job_service.reparse_pdf_extract_table_indicators(
            table_id,
            kb_id=bound_kb_id,
            operator=current_user.username,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"候选指标重新解析失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"候选指标重新解析失败: {str(e)}")


@regulation_library.post("/pdf-extract/jobs/{job_id}/cancel")
async def cancel_pdf_extract_job(
    job_id: str = Path(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """取消原文直连抽取 durable task，并同步候选 job 状态。"""
    bound_kb_id = await enrichment_service.get_bound_kb_id()
    if not bound_kb_id:
        raise HTTPException(status_code=404, detail="原文直连抽取任务不存在")
    job = await pdf_direct_job_service.get_pdf_extract_job(job_id, bound_kb_id)
    if job is None:
        raise HTTPException(status_code=404, detail="原文直连抽取任务不存在")
    task_id = str(job.get("task_id") or "")
    if not task_id:
        raise HTTPException(status_code=409, detail="直连抽取任务尚未绑定 durable task")
    try:
        task = await tasker.cancel_task(task_id)
    except TaskNotFoundError as exc:
        raise HTTPException(status_code=404, detail="原文直连抽取任务不存在") from exc
    except TaskNotCancellableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as e:
        logger.error(f"原文直连抽取取消失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"原文直连抽取取消失败: {str(e)}")
    final_job = await pdf_direct_job_service.get_pdf_extract_job(job_id)
    return {"success": True, "task": asdict(task) if task is not None else None, "job": final_job}


@regulation_library.get("/documents/{file_id}/detail")
async def get_document_detail(
    kb_id: str = Query(..., description="标准规范库知识库 ID"),
    file_id: str = Path(..., description="规范文档文件 ID"),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """返回单份规范的结构单元、表格分类、指标预览与运行历史。"""
    try:
        bound_kb_id = await enrichment_service.get_bound_kb_id()
        if kb_id != bound_kb_id:
            raise HTTPException(status_code=400, detail="kb_id 与当前部署绑定的标准规范库不一致")
        result = await enrichment_service.get_regulation_document_detail(kb_id, file_id)
        if not result:
            raise HTTPException(status_code=404, detail="规范文档不存在")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"规范文档详情查询失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"规范文档详情查询失败: {str(e)}")


@regulation_library.get("/files/{file_id}/pdf")
async def get_file_pdf(
    file_id: str,
    kb_id: str = Query(...),
    current_user: User = Depends(get_admin_user),
) -> Response:
    """原文 PDF 代理流：从 MinIO 读取原始 PDF 供详情弹窗 iframe 预览（带管理端鉴权）"""
    try:
        await ensure_schema()
        from sqlalchemy import select

        from pisuan.storage.minio import get_minio_client
        from pisuan.storage.postgres.manager import pg_manager

        async with pg_manager.get_async_session_context() as session:
            file = (
                await session.execute(
                    select(KnowledgeFile).where(
                        KnowledgeFile.kb_id == kb_id,
                        KnowledgeFile.file_id == file_id,
                        KnowledgeFile.is_folder.is_(False),
                    )
                )
            ).scalar_one_or_none()
        if file is None:
            raise HTTPException(status_code=404, detail=f"文件 {file_id} 不存在")
        key = (file.path or "").split("/knowledgebases/", 1)[-1]
        if not key or key == (file.path or ""):
            raise HTTPException(status_code=404, detail="文件无 MinIO 存储路径")
        data = await get_minio_client().adownload_file("knowledgebases", key)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": "inline"},
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"PDF 预览读取失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"PDF 预览读取失败: {str(e)}")


@regulation_library.get("/taxonomy/rows")
async def list_taxonomy_rows(
    kb_id: str = Query(...),
    doc_code: str | None = Query(None),
    q: str | None = Query(None, description="按代码或名称精确/子串匹配"),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """分类编码表行查询：写作链路查表校验（如地类代码 011 → 水浇地）"""
    try:
        await enrichment_service.ensure_schema()
        from sqlalchemy import text

        from pisuan.storage.postgres.manager import pg_manager

        # eia_taxonomy_rows 无 kb_id 列（doc_code 即作用域键，跨库唯一）；kb_id 参数仅作 API 兼容保留
        conditions = ["1=1"]
        params: dict[str, Any] = {}
        if doc_code:
            conditions.append("doc_code = :doc_code")
            params["doc_code"] = doc_code
        if q:
            conditions.append("(code = :q OR name ILIKE :q_like OR meaning ILIKE :q_like)")
            params["q"] = q
            params["q_like"] = f"%{q}%"
        where = " AND ".join(conditions)
        sql = (
            f"SELECT code, name, meaning, parent_code, doc_code, unit_no FROM eia_taxonomy_rows "
            f"WHERE {where} ORDER BY code LIMIT 500"
        )
        async with pg_manager.get_async_session_context() as session:
            rows = (await session.execute(text(sql), params)).mappings().all()
        return {"items": [dict(r) for r in rows], "total": len(rows)}
    except Exception as e:
        logger.error(f"分类表查询失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@regulation_library.get("/indicators")
async def list_indicators(
    doc_code: str | None = Query(None),
    pollutant: str | None = Query(None),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """精确查询标准指标"""
    try:
        rows = await enrichment_service.query_indicators(doc_code, pollutant)
        return {"items": rows, "total": len(rows)}
    except Exception as e:
        logger.error(f"指标查询失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


async def _set_verification(payload: dict[str, Any], verified: bool, username: str) -> dict[str, Any]:
    doc_code = str(payload.get("doc_code") or "").strip()
    unit_no = str(payload.get("unit_no") or "").strip()
    if not doc_code or not unit_no:
        raise HTTPException(status_code=400, detail="doc_code/unit_no 必填")
    try:
        updated = await enrichment_service.set_unit_verification(doc_code, unit_no, verified, username)
        return {"updated": updated}
    except HTTPException:
        raise
    except Exception as e:
        action = "核验" if verified else "撤销核验"
        logger.error(f"指标{action}失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"{action}失败: {str(e)}")


@regulation_library.post("/indicators/verify")
async def verify_indicators(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """核验指定表单元（doc_code+unit_no）的全部指标行（enrich 重跑会重置核验态）"""
    return await _set_verification(payload, verified=True, username=current_user.username)


@regulation_library.post("/indicators/unverify")
async def unverify_indicators(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """撤销指定表单元的核验态"""
    return await _set_verification(payload, verified=False, username=current_user.username)


@regulation_library.post("/indicators/{indicator_id}/review")
async def review_indicator_row(
    indicator_id: str,
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """行级候选指标治理：确认、修改后核验、丢弃或冲突裁决。"""
    try:
        return await review_standard_indicator(
            indicator_id=indicator_id,
            action=str(payload.get("action") or ""),
            updates=payload.get("updates") or {},
            note=payload.get("note"),
            operator=current_user.username,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"行级指标治理失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"行级指标治理失败: {str(e)}")


def _manual_meta_and_rows(payload: dict[str, Any], require_doc_code: bool = True) -> tuple[str, str | None, list[Any]]:
    """手工标准载荷解析：返回 (doc_code, doc_name, rows)，越界即 400。

    doc_type 接收即忽略：无消费场景（YAGNI），不持久化。
    PUT 整标准替换的 doc_code 走路径参数，body 内 doc_code 免填（require_doc_code=False）。
    """
    doc_code = str(payload.get("doc_code") or "").strip()
    doc_name = str(payload.get("doc_name") or "").strip() or None
    rows = payload.get("rows")
    missing_code = require_doc_code and not doc_code
    if missing_code or not isinstance(rows, list) or not rows:
        raise HTTPException(status_code=400, detail="doc_code 与非空 rows 必填")
    return doc_code, doc_name, rows


@regulation_library.post("/manual-standards")
async def create_manual_standard(
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """专家手工新建标准（行 born-verified 直入权威表，保存即核验生效）"""
    doc_code, doc_name, rows = _manual_meta_and_rows(payload)
    try:
        inserted = await enrichment_service.create_manual_standard(doc_code, doc_name, rows, current_user.username)
        return {"success": True, "doc_code": doc_code, "inserted": inserted}
    except enrichment_service.StandardConflictError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"手工标准创建失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"创建失败: {str(e)}")


@regulation_library.put("/manual-standards/{doc_code:path}")
async def update_manual_standard(
    doc_code: str,
    payload: dict[str, Any] = Body(...),
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """整标准替换手工行（事务内删旧插新，重插行 born-verified；仅 expert 行可替换）"""
    _, doc_name, rows = _manual_meta_and_rows(payload, require_doc_code=False)
    try:
        inserted = await enrichment_service.replace_manual_standard(doc_code, doc_name, rows, current_user.username)
        return {"success": True, "doc_code": doc_code, "inserted": inserted}
    except enrichment_service.StandardConflictError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"手工标准替换失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"替换失败: {str(e)}")


@regulation_library.delete("/manual-standards/{doc_code:path}")
async def delete_manual_standard(
    doc_code: str,
    current_user: User = Depends(get_admin_user),
) -> dict[str, Any]:
    """删除该标准全部手工行（enrich 行拒删；删除后 lookup 立即失效且不可撤销）"""
    try:
        deleted = await enrichment_service.delete_manual_standard(doc_code)
        return {"success": True, "doc_code": doc_code, "deleted": deleted}
    except enrichment_service.StandardConflictError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        logger.error(f"手工标准删除失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")
