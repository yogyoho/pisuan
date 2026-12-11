"""编辑会话编排：文档操作为原子单元，成功即落快照并追加事件。

不变量：
1. 快照永远反映「已成功应用的全部操作」，前端重连时只拉快照 + 后续事件。
2. 事件只描述增量（改了哪几段、新增了什么文字），不含整篇全文，避免 SSE 包体积爆炸。
3. 任何操作失败都不改变快照，也不会写事件——成败对前端是一致的。
"""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

from pisuan.modules.docx_live.ops import DocxDocument, DocxOpError, count_words
from pisuan.modules.docx_live.store import DocxLiveError, SessionStore


class DocxLiveConflictError(DocxLiveError):
    """段落乐观锁冲突：用户提交的 base_rev 与服务端当前版本不一致。

    attributes 里的 conflicts 携带每段的最新文本与版本，路由层原样返回 409，
    前端据此把该段刷新成最新内容，而不是丢弃用户的输入。
    """

    def __init__(self, conflicts: list[dict], doc_rev: int):
        self.conflicts = conflicts
        self.doc_rev = doc_rev
        first = conflicts[0] if conflicts else {}
        index = first.get("p")
        super().__init__(f"段落 {index} 已被其他修改更新（当前版本 {first.get('rev')}）")


# 结构性操作会移动段落索引，之后所有旧索引的编辑都必须失效，故全量重置版本。
_STRUCTURAL_OPS = {"insert_paragraph", "delete_paragraph", "write_section"}


class SessionService:
    """面向一次编辑会话的操作入口。"""

    def __init__(self, session_id: str):
        self.store = SessionStore(session_id)
        self.session_id = self.store.session_id

    # -- 生命周期 ---------------------------------------------------------

    @classmethod
    def open_document(
        cls,
        *,
        source_path: str | Path,
        title: str = "",
        created_by: str = "",
        thread_id: str = "",
    ) -> SessionService:
        """基于现有 docx 建会话；文件不存在时新建空文档。"""
        path = Path(source_path)
        content = path.read_bytes() if path.is_file() else _blank_docx()

        session_id = _new_id()
        store = SessionStore(session_id)
        meta = store.create(
            doc_path=str(path),
            doc_format=path.suffix.lstrip(".").lower() or "docx",
            title=title or path.name,
            created_by=created_by,
            thread_id=thread_id,
        )
        store.write_snapshot(content)
        paragraph_count = DocxDocument(content).paragraph_count()
        # 初始版本表：doc_rev 与每段版本都从 1 起，用户编辑据此做乐观锁。
        store.write_revs({"doc_rev": 1, "para": {str(i): 1 for i in range(paragraph_count)}})
        if thread_id:
            # 绑定到线程，前端凭 thread_id 就能找回这次编辑会话（写作时自动开面板用）。
            from pisuan.modules.docx_live.threads import register as _bind_thread

            try:
                _bind_thread(thread_id, session_id=session_id, doc_path=str(path), title=meta.title)
            except Exception as exc:  # noqa: BLE001 - 绑定失败不影响会话本身
                from pisuan.infrastructure.observability.logging import logger

                logger.warning(f"docx_live 线程绑定失败（session={session_id}）: {exc}")
        store.append(
            "opened",
            {
                "title": meta.title,
                "doc_path": meta.doc_path,
                "outline": DocxDocument(content).outline(),
                "paragraphs": DocxDocument(content).paragraph_count(),
            },
        )
        return cls(session_id)

    def meta(self) -> dict:
        return self.store.meta().to_dict()

    def state(self) -> dict:
        """会话当前状态：元信息 + 最新大纲 + 段落数 + 事件游标。

        前端首屏用一次请求拿到全部所需，后续只订阅增量事件。
        """
        doc = DocxDocument(self.snapshot())
        return {
            **self.meta(),
            "outline": doc.outline(),
            "paragraphs": doc.paragraph_count(),
            "head_seq": self.store.head_seq(),
            "doc_rev": self.store.read_revs().get("doc_rev", 0),
        }

    def snapshot(self) -> bytes:
        content = self.store.read_snapshot()
        if content is None:
            raise DocxLiveError("snapshot not found")
        return content

    def paragraph_text(self, index: int) -> str:
        """读当前快照中某一段的文字，供校验与测试。"""
        return DocxDocument(self.snapshot()).paragraph_text(index)

    def save_to(self, target_path: str | Path | None = None) -> dict:
        """把当前快照落盘为真正的 docx，供用户下载或后续预览。

        target_path 为空时写回会话记录的 doc_path。写入用「临时文件 + 原子替换」，
        避免中途失败把原文件截断。
        """
        meta = self.store.meta()
        dest = Path(target_path or meta.doc_path)
        if dest.suffix.lower() != ".docx":
            raise DocxLiveError("只能保存为 .docx")
        if not dest.parent.exists():
            raise DocxLiveError(f"目标目录不存在：{dest.parent}")

        payload = self.snapshot()
        fd, tmp_name = tempfile.mkstemp(prefix=".docx-live-", suffix=".docx", dir=str(dest.parent))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
            os.replace(tmp_name, dest)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

        self.store.append(
            "saved",
            {"doc_path": str(dest), "bytes": len(payload)},
        )
        return {"doc_path": str(dest), "bytes": len(payload)}

    # -- 操作 -------------------------------------------------------------

    def apply(self, op: str, params: dict, *, by: str = "agent") -> dict:
        """执行一次文档操作，成功则更新快照、版本表并广播增量事件。"""
        revs = self.store.read_revs()
        current = self.snapshot()
        doc = DocxDocument(current)

        try:
            touched = self._dispatch(doc, op, params)
        except DocxOpError as exc:
            raise DocxLiveError(str(exc)) from exc

        updated = doc.to_bytes()
        self.store.write_snapshot(updated)
        doc_rev, para_revs = _bump_revs(self.store, revs, doc, touched, structural=op in _STRUCTURAL_OPS)

        payload = {
            "op": op,
            "by": by,
            "touched": touched,
            "contents": {index: doc.paragraph_text(index) for index in touched if index < doc.paragraph_count()},
            "outline": doc.outline(),
            "paragraphs": doc.paragraph_count(),
            "word_delta": sum(count_words(doc.paragraph_text(i)) for i in touched if i < doc.paragraph_count()),
            "doc_rev": doc_rev,
            "revs": {str(i): para_revs.get(str(i), doc_rev) for i in touched},
        }
        record = self.store.append("apply", payload)
        return {"seq": record["seq"], **payload}

    def edit_paragraphs(self, edits: list[dict], *, by: str = "user") -> dict:
        """用户在编辑器里直接改正文：按 base_rev 做乐观锁，全部通过才落盘。

        edits 每项：{p: 段落索引, text: 新文本（允许空串=清空）, base_rev: 用户看到的段落版本}。
        任何一段版本不匹配即整体拒绝（DocxLiveConflictError），避免把过期编辑
        悄悄写到已被 agent 改过的段上。
        """
        revs = self.store.read_revs()
        para_revs: dict = revs.get("para") or {}
        doc = DocxDocument(self.snapshot())
        total = doc.paragraph_count()

        conflicts: list[dict] = []
        normalized: list[tuple[int, str]] = []
        for edit in edits:
            index = edit.get("p")
            if isinstance(index, bool) or not isinstance(index, int) or index < 0 or index >= total:
                raise DocxLiveError(f"段落索引越界：{index}（共 {total} 段）")
            text = edit.get("text")
            if not isinstance(text, str):
                raise DocxLiveError(f"段落 {index} 的 text 必须是字符串")
            base_rev = edit.get("base_rev")
            if isinstance(base_rev, bool) or not isinstance(base_rev, int):
                raise DocxLiveError(f"段落 {index} 的 base_rev 必须是整数")
            current_rev = int(para_revs.get(str(index)) or 0)
            if base_rev != current_rev:
                conflicts.append({"p": index, "text": doc.paragraph_text(index), "rev": current_rev})
            else:
                normalized.append((index, text))

        if conflicts:
            raise DocxLiveConflictError(conflicts, int(revs.get("doc_rev") or 0))

        # 同一段出现多次时以最后一次为准
        normalized = list({index: (index, text) for index, text in normalized}.values())
        if not normalized:
            return {
                "seq": self.store.head_seq(),
                "op": "user_edit",
                "by": by,
                "touched": [],
                "contents": {},
                "revs": {},
                "outline": doc.outline(),
                "paragraphs": total,
                "doc_rev": int(revs.get("doc_rev") or 0),
                "word_delta": 0,
            }

        touched: list[int] = []
        for index, text in normalized:
            doc.set_paragraph_text(index, text)
            touched.append(index)

        self.store.write_snapshot(doc.to_bytes())
        doc_rev, para_revs = _bump_revs(self.store, revs, doc, touched, structural=False)

        payload = {
            "op": "user_edit",
            "by": by,
            "touched": touched,
            "contents": {index: doc.paragraph_text(index) for index in touched},
            "outline": doc.outline(),
            "paragraphs": doc.paragraph_count(),
            "word_delta": sum(count_words(doc.paragraph_text(i)) for i in touched),
            "doc_rev": doc_rev,
            "revs": {str(i): para_revs.get(str(i), doc_rev) for i in touched},
        }
        record = self.store.append("apply", payload)
        return {"seq": record["seq"], **payload}

    def _dispatch(self, doc: DocxDocument, op: str, params: dict) -> list[int]:
        if op == "replace_paragraph":
            index = _require_int(params, "index")
            doc.set_paragraph_text(index, _require_str(params, "text"))
            return [index]

        if op == "insert_paragraph":
            index = _require_int(params, "index")
            new_index = doc.insert_paragraph_after(index, _require_str(params, "text"), style=params.get("style"))
            return [new_index]

        if op == "append_paragraph":
            new_index = doc.append_paragraph(
                _require_str(params, "text"),
                style=params.get("style"),
                heading_level=int(params.get("heading_level") or params.get("as_heading") or 0),
            )
            return [new_index]

        if op == "delete_paragraph":
            index = _require_int(params, "index")
            doc.delete_paragraph(index)
            return [index]

        if op == "replace_text":
            index = _require_int(params, "index")
            doc.replace_in_paragraph(
                index,
                _require_str(params, "old"),
                _require_str(params, "new"),
                all_occurrences=bool(params.get("all_occurrences")),
            )
            return [index]

        if op == "write_section":
            return self._write_section(doc, params)

        raise DocxLiveError(f"不支持的操作：{op}")

    def _write_section(self, doc: DocxDocument, params: dict) -> list[int]:
        """把一段 markdown 风格文本写入指定标题下，覆盖原有正文。

        这是写作链路的主入口：agent 产出「节」的全文，一次调用完成替换，
        避免逐段插入产生的中间态。
        """
        heading = _require_str(params, "heading")
        body = _require_str(params, "body", allow_empty=True)
        doc.clear_section_body(heading)

        heading_index, _start, end = doc.section_range(heading)
        cursor = heading_index
        touched: list[int] = []
        for block in _split_blocks(body):
            cursor = doc.insert_paragraph_after(cursor, block)
            touched.append(cursor)
            end += 1
        return touched or [heading_index]


def _split_blocks(body: str) -> list[str]:
    """按空行切段，保留段内换行。"""
    blocks = [chunk.strip() for chunk in body.replace("\r\n", "\n").split("\n\n")]
    return [block for block in blocks if block]


def _bump_revs(store: SessionStore, revs: dict, doc: DocxDocument, touched: list[int], *, structural: bool) -> tuple[int, dict]:
    """推进段落版本表并落盘，返回 (新 doc_rev, 新段落版本表)。

    - 文本级改动：只推进被触碰的段；
    - 结构性改动（增删段/整节重写）：索引整体漂移，全部段落版本重置，
      使旧索引上的未提交编辑必然冲突，宁可让用户重取最新内容也不能写错位置。
    """
    doc_rev = int(revs.get("doc_rev") or 0) + 1
    if structural:
        para_revs = {str(i): doc_rev for i in range(doc.paragraph_count())}
    else:
        para_revs = dict(revs.get("para") or {})
        for index in touched:
            if 0 <= index < doc.paragraph_count():
                para_revs[str(index)] = doc_rev
    store.write_revs({"doc_rev": doc_rev, "para": para_revs})
    return doc_rev, para_revs


def _blank_docx() -> bytes:
    from docx import Document as _Document

    return _to_bytes(_Document())


def _to_bytes(document) -> bytes:
    import io

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _new_id() -> str:
    from pisuan.modules.docx_live.store import new_session_id

    return new_session_id()


def _require_int(params: dict, key: str) -> int:
    value = params.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise DocxLiveError(f"参数 {key} 必须是整数")
    return value


def _require_str(params: dict, key: str, *, allow_empty: bool = False) -> str:
    value = params.get(key)
    if not isinstance(value, str):
        raise DocxLiveError(f"参数 {key} 必须是字符串")
    if not allow_empty and not value.strip():
        raise DocxLiveError(f"参数 {key} 不能为空")
    return value


def now_ts() -> float:
    return time.time()
