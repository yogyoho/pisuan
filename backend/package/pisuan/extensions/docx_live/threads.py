"""thread -> 编辑会话 的索引。

为什么需要这一层：
- 工具在 worker 进程里执行，前端在浏览器里，两边只共享 thread_id；
- 前端要「写作开始时自动打开编辑器」，就必须凭 thread_id 反查到会话；
- 一个对话线程只应有一个正在使用的文档会话，重复写不新建文档。

存储位置与事件日志同卷：`<user_data>/_docx_live/_threads/<thread_id>.json`。
只做读写，不参与任何既有链路。
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from pisuan.extensions.docx_live.store import DocxLiveError, session_root, validate_session_id

THREAD_DIR_NAME = "_threads"


def _thread_dir() -> Path:
    path = session_root() / THREAD_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def _thread_file(thread_id: str) -> Path:
    value = str(thread_id or "").strip()
    if not value or len(value) > 128:
        raise DocxLiveError("invalid thread id")
    # thread_id 由平台生成，限定字符集避免路径穿越
    if any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in value):
        raise DocxLiveError("invalid thread id")
    return _thread_dir() / f"{value}.json"


def register(thread_id: str, *, session_id: str, doc_path: str, title: str = "") -> dict:
    """把线程绑定到会话；同一线程后写覆盖先写。"""
    record = {
        "thread_id": str(thread_id),
        "session_id": validate_session_id(session_id),
        "doc_path": str(doc_path),
        "title": str(title),
        "updated_at": time.time(),
    }
    path = _thread_file(thread_id)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)
    return record


def lookup(thread_id: str) -> dict | None:
    """返回线程当前绑定的会话；没有或已损坏返回 None（不抛错，调用方按未绑定处理）。"""
    try:
        path = _thread_file(thread_id)
    except DocxLiveError:
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    if not payload.get("session_id"):
        return None
    return payload


def clear(thread_id: str, session_id: str | None = None) -> None:
    """解绑；给定 session_id 时只在匹配时解绑，避免误删新会话。"""
    record = lookup(thread_id)
    if record is None:
        return
    if session_id and record.get("session_id") != session_id:
        return
    try:
        _thread_file(thread_id).unlink()
    except FileNotFoundError:
        pass
