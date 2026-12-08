"""docx 在线编辑会话的持久层：append-only 事件日志 + 快照。

设计约束（与现有 harness 松耦合）：
- 不引入新表、不新增 Redis key、不改动 agent run 事件管线。
- api 与 worker 是两个进程但共享 PISUAN_USER_DATA_DIR 卷，因此会话状态落在该卷下的
  `_docx_live/` 目录，靠文件系统做跨进程交换。
- 事件日志只追加（JSONL），seq 单调递增；编辑器侧按 seq 拉取增量，
  与 WorkBuddy 的 revision 语义一致：任何写入都会让既有全文偏移失效。
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from pisuan.infrastructure.runtime_settings import get_user_data_dir

SESSION_DIR_NAME = "_docx_live"
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_EVENTS_PER_SESSION = 20000

# 同一进程内的日志文件句柄缓存；跨进程写入靠 O_APPEND 保证原子追加。
_append_locks: dict[str, threading.Lock] = {}
_append_locks_guard = threading.Lock()


class DocxLiveError(Exception):
    """会话层错误，由路由层翻译成 HTTP 状态码。"""


def _lock_for(session_id: str) -> threading.Lock:
    with _append_locks_guard:
        lock = _append_locks.get(session_id)
        if lock is None:
            lock = threading.Lock()
            _append_locks[session_id] = lock
        return lock


def validate_session_id(session_id: str) -> str:
    value = str(session_id or "").strip()
    if not SAFE_ID_RE.match(value):
        raise DocxLiveError("invalid session id")
    return value


def session_root() -> Path:
    root = get_user_data_dir() / SESSION_DIR_NAME
    root.mkdir(parents=True, exist_ok=True)
    return root


@dataclass
class SessionMeta:
    """一次编辑会话的元信息，落盘为 meta.json。"""

    session_id: str
    doc_path: str
    doc_format: str
    title: str
    created_at: float
    created_by: str = ""
    thread_id: str = ""
    extras: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "doc_path": self.doc_path,
            "doc_format": self.doc_format,
            "title": self.title,
            "created_at": self.created_at,
            "created_by": self.created_by,
            "thread_id": self.thread_id,
            "extras": self.extras,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> SessionMeta:
        return cls(
            session_id=str(payload["session_id"]),
            doc_path=str(payload["doc_path"]),
            doc_format=str(payload.get("doc_format") or "docx"),
            title=str(payload.get("title") or ""),
            created_at=float(payload.get("created_at") or 0),
            created_by=str(payload.get("created_by") or ""),
            thread_id=str(payload.get("thread_id") or ""),
            extras=dict(payload.get("extras") or {}),
        )


class SessionStore:
    """单个会话的目录视图：meta.json + events.jsonl + snapshot.docx + revs.json。"""

    def __init__(self, session_id: str):
        self.session_id = validate_session_id(session_id)
        self.dir = session_root() / self.session_id
        self.events_path = self.dir / "events.jsonl"
        self.meta_path = self.dir / "meta.json"
        self.snapshot_path = self.dir / "snapshot.docx"
        self.revs_path = self.dir / "revs.json"

    # -- 创建 / 读取 ------------------------------------------------------

    def create(self, *, doc_path: str, doc_format: str, title: str, created_by: str = "", thread_id: str = "") -> SessionMeta:
        self.dir.mkdir(parents=True, exist_ok=True)
        meta = SessionMeta(
            session_id=self.session_id,
            doc_path=doc_path,
            doc_format=doc_format,
            title=title,
            created_at=time.time(),
            created_by=created_by,
            thread_id=thread_id,
        )
        self.meta_path.write_text(json.dumps(meta.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        self.events_path.touch(exist_ok=True)
        return meta

    def exists(self) -> bool:
        return self.meta_path.is_file()

    def meta(self) -> SessionMeta:
        try:
            payload = json.loads(self.meta_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise DocxLiveError("session not found") from exc
        except json.JSONDecodeError as exc:
            raise DocxLiveError("session meta corrupted") from exc
        return SessionMeta.from_dict(payload)

    # -- 事件日志 ---------------------------------------------------------

    def append(self, event_type: str, payload: dict) -> dict:
        """追加一条事件并返回完整记录。seq 在进程内加锁分配。"""
        self.dir.mkdir(parents=True, exist_ok=True)
        with _lock_for(self.session_id):
            seq = self._last_seq_locked() + 1
            record = {
                "seq": seq,
                "ts": time.time(),
                "type": event_type,
                "payload": payload,
            }
            line = json.dumps(record, ensure_ascii=False) + "\n"
            with open(self.events_path, "a", encoding="utf-8") as handle:
                handle.write(line)
        return record

    def _last_seq_locked(self) -> int:
        """读最后一行拿 seq；文件不存在或为空返回 0。"""
        try:
            with open(self.events_path, "rb") as handle:
                handle.seek(0, os.SEEK_END)
                size = handle.tell()
                if size == 0:
                    return 0
                # 从尾部回退读取最后一行，避免长会话全量扫描。
                chunk = min(size, 8192)
                handle.seek(size - chunk)
                tail = handle.read().decode("utf-8", errors="ignore")
                for raw in reversed(tail.splitlines()):
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        return int(json.loads(raw).get("seq") or 0)
                    except (json.JSONDecodeError, TypeError, ValueError):
                        continue
                return 0
        except FileNotFoundError:
            return 0

    def read_events(self, after_seq: int = 0, limit: int = 500) -> list[dict]:
        """返回 seq > after_seq 的事件，最多 limit 条。"""
        events: list[dict] = []
        try:
            with open(self.events_path, encoding="utf-8") as handle:
                for raw in handle:
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        record = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    if int(record.get("seq") or 0) <= after_seq:
                        continue
                    events.append(record)
                    if len(events) >= limit:
                        break
        except FileNotFoundError:
            return []
        return events

    def head_seq(self) -> int:
        with _lock_for(self.session_id):
            return self._last_seq_locked()

    # -- 快照 -------------------------------------------------------------

    def write_snapshot(self, content: bytes) -> None:
        """原子写入 docx 快照，避免编辑器读到半截文件。"""
        self.dir.mkdir(parents=True, exist_ok=True)
        temp = self.snapshot_path.with_suffix(".docx.tmp")
        temp.write_bytes(content)
        os.replace(temp, self.snapshot_path)

    def read_snapshot(self) -> bytes | None:
        try:
            return self.snapshot_path.read_bytes()
        except FileNotFoundError:
            return None

    # -- 段落版本（乐观锁） -------------------------------------------------

    def read_revs(self) -> dict:
        """读段落版本表：{"doc_rev": int, "para": {段落索引: 版本}}。

        旧会话没有该文件，返回全零版本——与旧 HTML 缺 data-rev 时的前端默认值
        对齐，保证存量会话的用户编辑不会被误判冲突。
        """
        try:
            payload = json.loads(self.revs_path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                return {
                    "doc_rev": int(payload.get("doc_rev") or 0),
                    "para": {str(k): int(v or 0) for k, v in (payload.get("para") or {}).items()},
                }
        except FileNotFoundError:
            pass
        except (json.JSONDecodeError, TypeError, ValueError):
            pass
        return {"doc_rev": 0, "para": {}}

    def write_revs(self, payload: dict) -> None:
        """原子写入段落版本表，与快照的更新顺序保持一致（先快照后版本）。"""
        self.dir.mkdir(parents=True, exist_ok=True)
        temp = self.revs_path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, self.revs_path)


def new_session_id() -> str:
    return uuid.uuid4().hex
