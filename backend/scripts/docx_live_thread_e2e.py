"""验证 docx_live 新增能力：线程绑定 + 三级会话回退 + by-thread 查询 + SSE 增量。

与 docx_live_e2e.py 同一套 Windows stub，只挂 docx_live 路由。
运行两段：先起服务（无参数），再在另一进程跑 check。
"""

from __future__ import annotations

import json
import os
import sys
import types
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "package"))
sys.path.insert(0, str(ROOT))

for name, value in [("O_DIRECTORY", 0o200000), ("O_NOFOLLOW", 0o400000)]:
    if not hasattr(os, name):
        setattr(os, name, value)
stub = types.ModuleType("fcntl")
stub.flock = lambda *a, **k: None
stub.LOCK_EX, stub.LOCK_SH, stub.LOCK_UN, stub.LOCK_NB = 2, 1, 8, 4
sys.modules.setdefault("fcntl", stub)

import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from pisuan.extensions.docx_live.router import docx_live  # noqa: E402
import server.utils.auth_middleware as auth  # noqa: E402

BASE = "http://127.0.0.1:5098"
THREAD_ID = "e2e-thread-lazy"


class _FakeUser:
    uid = "test-user"


async def _fake_user():
    return _FakeUser()


app = FastAPI()
app.dependency_overrides[auth.get_required_user] = _fake_user
app.include_router(docx_live, prefix="/api")


def get(path):
    with urllib.request.urlopen(f"{BASE}{path}", timeout=10) as response:
        return json.loads(response.read().decode("utf8"))


def expect_404(path):
    try:
        get(path)
    except urllib.error.HTTPError as exc:
        assert exc.code == 404, f"期望 404，实际 {exc.code}"
        return
    raise AssertionError(f"期望 404，但请求成功了：{path}")


def _runtime(thread_id: str, **configurable):
    class _Ctx:
        workdir_relative_path = ""

    class _Runtime:
        def __init__(self):
            self.config = {"configurable": {"thread_id": thread_id, "uid": "test-user", **configurable}}
            self.context = _Ctx()

    return _Runtime()


def check_fallback_chain(tmp: Path) -> str:
    """三级回退：显式配置 > 线程绑定 > 懒建新会话。"""
    from pisuan.extensions.docx_live import threads
    from pisuan.extensions.docx_live import tools as docx_tools

    threads.clear(THREAD_ID)

    # 1) 未绑定时 by-thread 应 404
    expect_404(f"/api/docx-live/by-thread/{THREAD_ID}")
    print("[1] 未绑定线程 -> 404：OK")

    # 2) 第一级：configurable 里显式给了 session 就直接用
    from pisuan.extensions.docx_live.service import SessionService

    seeded = SessionService.open_document(source_path=tmp / "seeded.docx", title="显式会话")
    assert docx_tools._ensure_session(_runtime(THREAD_ID, docx_live_session=seeded.session_id)) == seeded.session_id
    print("[2] 一级回退（configurable 直给）：OK")

    # 3) 第三级：没有任何绑定 -> 懒建会话并绑定线程
    #    _default_doc_path 依赖真实 Workdir（Linux 专有 open 语义），测试里替换为临时目录。
    original = docx_tools._default_doc_path
    docx_tools._default_doc_path = lambda runtime: tmp / "报告.docx"
    try:
        session_id = docx_tools._ensure_session(_runtime(THREAD_ID))
        assert session_id and session_id != seeded.session_id, "应新建独立会话"
        print(f"[3] 三级回退（懒建并绑定）：{session_id}")

        # 4) 第二级：线程已绑定 -> 复用同一会话，不再新建
        assert docx_tools._ensure_session(_runtime(THREAD_ID)) == session_id, "同线程应复用会话"
        print("[4] 二级回退（线程绑定复用）：OK")
    finally:
        docx_tools._default_doc_path = original

    return session_id


def check_by_thread_and_sse(session_id: str) -> None:
    from pisuan.extensions.docx_live.service import SessionService

    state = get(f"/api/docx-live/by-thread/{THREAD_ID}")
    assert state["session_id"] == session_id, "by-thread 返回的会话不一致"
    assert state["doc_path"].endswith(".docx"), "会话未绑定 docx 路径"
    print(f"[5] by-thread 查询：{state['title']} / {state['paragraphs']} 段")

    service = SessionService(session_id)
    service.apply("append_paragraph", {"text": "自动打开验证标题", "heading_level": 1})
    service.apply("append_paragraph", {"text": "第一段正文。"})

    after = get(f"/api/docx-live/by-thread/{THREAD_ID}")
    assert after["paragraphs"] == state["paragraphs"] + 2, "段落数未累加"
    assert after["head_seq"] > state["head_seq"], "事件游标未推进"
    print(f"[6] 写入后：{after['paragraphs']} 段 / head_seq={after['head_seq']}")

    with urllib.request.urlopen(
        f"{BASE}/api/docx-live/{session_id}/events?after=0", timeout=15
    ) as response:
        text = ""
        for raw in response:
            text += raw.decode("utf8", errors="ignore")
            if "event: patch" in text:
                break
    assert "event: opened" in text, "SSE 未推送 opened 事件"
    assert "event: patch" in text, "SSE 未推送 patch 事件"
    print("[7] SSE opened/patch 事件：OK")


def check_unbind() -> None:
    from pisuan.extensions.docx_live import threads

    assert threads.lookup(THREAD_ID), "应存在绑定"
    threads.clear(THREAD_ID, session_id="not-the-same")
    assert threads.lookup(THREAD_ID), "session 不匹配时不应解绑"
    threads.clear(THREAD_ID)
    assert threads.lookup(THREAD_ID) is None, "解绑失败"
    expect_404(f"/api/docx-live/by-thread/{THREAD_ID}")
    print("[8] 解绑保护 + 解绑后 404：OK")


if __name__ == "__main__":
    tmp = ROOT / ".tmp" / "docxlibe-thread"
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("PISUAN_USER_DATA_DIR", str(tmp / "user-data"))

    if len(sys.argv) > 1 and sys.argv[1] == "check":
        session_id = check_fallback_chain(tmp)
        check_by_thread_and_sse(session_id)
        check_unbind()
        print("ALL OK")
    else:
        uvicorn.run(app, host="127.0.0.1", port=5098, log_level="warning")
