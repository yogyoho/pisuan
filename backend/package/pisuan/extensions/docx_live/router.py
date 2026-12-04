"""docx 在线编辑的独立 HTTP 面。

刻意与现有链路隔离：
- 独立前缀 /api/docx-live，不挂在 chat / agent 路由下；
- 独立 SSE 端点，不复用 agent run 事件流，避免与 run 生命周期耦合；
- 只依赖 auth 依赖项和 SessionService，不 import chat_service / run_worker。

因此本模块可以整体删除而不影响任何既有功能。
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from server.utils.auth_middleware import get_required_user
from pisuan.extensions.docx_live import DocxLiveError, SessionService
from pisuan.extensions.docx_live.html import render_html
from pisuan.extensions.docx_live.ops import DocxDocument
from pisuan.extensions.docx_live.service import DocxLiveConflictError
from pisuan.extensions.docx_live.store import SessionStore
from pisuan.storage.postgres.models_business import User
from pisuan.utils import logger

docx_live = APIRouter(prefix="/docx-live", tags=["docx-live"])

# 编辑器侧长轮询节奏：有事件立即返回，无事件则挂起到该秒数后心跳。
POLL_INTERVAL_SECONDS = 0.5
HEARTBEAT_SECONDS = 15.0
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class OpenRequest(BaseModel):
    """打开一个编辑会话。doc_path 为宿主机可见路径。"""

    doc_path: str = Field(description="docx 文件的宿主机绝对路径")
    title: str | None = Field(default=None, description="显示标题，省略取文件名")
    thread_id: str | None = Field(default=None, description="关联的对话线程，可选")


class PatchRequest(BaseModel):
    """对会话应用一次文档操作。"""

    op: str = Field(
        description=(
            "replace_paragraph|insert_paragraph|append_paragraph|delete_paragraph|"
            "replace_text|write_section。append_paragraph 支持 heading_level(0-9) 建新章节"
        )
    )
    params: dict = Field(default_factory=dict, description="操作参数")


class OpenResponse(BaseModel):
    session_id: str
    title: str
    doc_path: str
    paragraphs: int
    head_seq: int


class SaveRequest(BaseModel):
    """落盘目标。省略则写回会话原始的 doc_path。"""

    target_path: str | None = Field(default=None, description="保存到的 .docx 绝对路径")


class ParagraphEdit(BaseModel):
    """单段编辑：整段替换文本，携带编辑时看到的段落版本做乐观锁。"""

    p: int = Field(description="段落索引")
    text: str = Field(default="", description="替换后的整段文字，空串表示清空该段")
    base_rev: int = Field(default=0, description="编辑时看到的段落版本号（data-rev）")


class EditParagraphsRequest(BaseModel):
    """用户在编辑器里直接改正文的批量提交。任一段冲突则整体拒绝。"""

    edits: list[ParagraphEdit] = Field(min_length=1, description="段落编辑列表")
    by: str = Field(default="user", description="编辑来源标识")


def _service(session_id: str) -> SessionService:
    store = SessionStore(session_id)
    if not store.exists():
        raise HTTPException(status_code=404, detail="编辑会话不存在")
    return SessionService(session_id)


@docx_live.post("/open", response_model=OpenResponse)
async def open_session(
    payload: OpenRequest,
    current_user: User = Depends(get_required_user),
):
    """为一个 docx 建编辑会话；同一路径重复调用会新建独立会话。"""
    target = Path(payload.doc_path)
    if target.suffix.lower() != ".docx":
        raise HTTPException(status_code=400, detail="当前仅支持 .docx")
    try:
        service = SessionService.open_document(
            source_path=target,
            title=payload.title or target.stem,
            created_by=str(current_user.uid),
            thread_id=payload.thread_id or "",
        )
        state = service.state()
    except DocxLiveError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.error(f"docx-live open failed: {exc}")
        raise HTTPException(status_code=500, detail="打开文档失败") from exc

    return OpenResponse(
        session_id=state["session_id"],
        title=state["title"],
        doc_path=state["doc_path"],
        paragraphs=state["paragraphs"],
        head_seq=state["head_seq"],
    )


@docx_live.get("/by-thread/{thread_id}")
async def get_by_thread(thread_id: str, current_user: User = Depends(get_required_user)):
    """按对话线程查当前绑定的编辑会话。

    前端拿不到 worker 进程里建的 session_id，只能靠 thread_id 反查；
    写作工具第一次落笔时会自动建会话并绑定，此处跟随生效。
    """
    from pisuan.extensions.docx_live import threads as thread_index

    record = thread_index.lookup(thread_id)
    if not record or not SessionStore(record["session_id"]).exists():
        raise HTTPException(status_code=404, detail="该对话还没有可编辑的文档")
    try:
        state = _service(record["session_id"]).state()
    except DocxLiveError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return state


@docx_live.get("/{session_id}/state")
async def get_state(session_id: str, current_user: User = Depends(get_required_user)):
    """首屏状态：大纲、段落数、当前事件游标。"""
    try:
        return _service(session_id).state()
    except DocxLiveError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@docx_live.get("/{session_id}/snapshot")
async def get_snapshot(session_id: str, current_user: User = Depends(get_required_user)):
    """下载当前快照 docx，供编辑器首次渲染。"""
    try:
        content = _service(session_id).snapshot()
    except DocxLiveError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    title = quote(_service(session_id).meta()["title"] or "document")
    return Response(
        content=content,
        media_type=DOCX_MEDIA_TYPE,
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{title}.docx"},
    )


@docx_live.get("/{session_id}/html")
async def get_html(session_id: str, current_user: User = Depends(get_required_user)):
    """渲染为带段落索引与版本号的可编辑 HTML，供编辑器右侧面板直接展示。"""
    try:
        service = _service(session_id)
        meta = service.meta()
        document = DocxDocument(service.snapshot()).doc
        revs = service.store.read_revs().get("para") or {}
    except DocxLiveError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(
        content=render_html(document, title=meta["title"], revs=revs),
        media_type="text/html; charset=utf-8",
    )


@docx_live.post("/{session_id}/save")
async def save_document(
    session_id: str,
    payload: SaveRequest | None = None,
    current_user: User = Depends(get_required_user),
):
    """把当前内容落盘为真正的 docx。不传 target_path 则写回原路径。"""
    try:
        target = payload.target_path if payload else None
        return _service(session_id).save_to(target)
    except DocxLiveError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@docx_live.post("/{session_id}/patch")
async def apply_patch(
    session_id: str,
    payload: PatchRequest,
    current_user: User = Depends(get_required_user),
):
    """执行一次文档操作，返回增量（受影响段落与最新游标）。"""
    try:
        return _service(session_id).apply(payload.op, payload.params)
    except DocxLiveError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@docx_live.patch("/{session_id}/paragraphs")
async def edit_paragraphs(
    session_id: str,
    payload: EditParagraphsRequest,
    current_user: User = Depends(get_required_user),
):
    """用户直接编辑正文：整段替换 + 段落版本乐观锁。

    任一段的 base_rev 与服务端当前版本不一致即整体拒绝（409），
    detail 里带每段的最新文本与版本，前端据此刷新该段而不是丢输入。
    """
    try:
        return _service(session_id).edit_paragraphs(
            [edit.model_dump() for edit in payload.edits], by=payload.by
        )
    except DocxLiveConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "该段已被其他修改更新，已为你加载最新内容",
                "conflicts": exc.conflicts,
                "doc_rev": exc.doc_rev,
            },
        ) from exc
    except DocxLiveError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@docx_live.get("/{session_id}/events")
async def stream_events(
    session_id: str,
    request: Request,
    after: int = Query(0, ge=0, description="只返回 seq 大于该值的事件"),
    current_user: User = Depends(get_required_user),
):
    """独立 SSE：推送增量事件，不经过 agent run 管线。"""
    store = SessionStore(session_id)
    if not store.exists():
        raise HTTPException(status_code=404, detail="编辑会话不存在")

    async def generator():
        cursor = after
        last_beat = 0.0
        yield _sse({"session_id": session_id, "head_seq": store.head_seq()}, event="ready")
        while True:
            if await request.is_disconnected():
                return
            events = await asyncio.to_thread(store.read_events, cursor, 200)
            for record in events:
                cursor = int(record["seq"])
                # 事件名跟随类型：opened 表示会话建立，patch 表示文档已变更。
                name = "opened" if record.get("type") == "opened" else "patch"
                yield _sse(record, event=name, event_id=str(cursor))
            if events:
                last_beat = 0.0
                continue
            last_beat += POLL_INTERVAL_SECONDS
            if last_beat >= HEARTBEAT_SECONDS:
                last_beat = 0.0
                yield ": keep-alive\n\n"
            await asyncio.sleep(POLL_INTERVAL_SECONDS)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


def _sse(payload: dict, *, event: str, event_id: str | None = None) -> str:
    lines = []
    if event_id:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(payload, ensure_ascii=False)}")
    return "\n".join(lines) + "\n\n"
