"""验证常驻测试 agent（docx-eia-test）在真实运行时会把正文写进 Word。

与 setup_docx_test_agent.py 配套：配置完成后跑一遍，确认机制真的通。
**只清理本次产生的线程/文档会话/项目目录，保留 agent 本身。**

用法：
    cd backend
    .venv/Scripts/python.exe scripts/verify_docx_test_agent.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
import uuid

import requests

BASE = "http://127.0.0.1:5050"
API_CONTAINER = "pisuan-localized-api-1"
AGENT_SLUG = "docx-eia-test"
DOCX_TOOLS = ["docx_read_outline", "docx_append_section", "docx_write_section", "docx_replace_paragraph"]

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, note: str = "") -> None:
    results.append((name, ok, note))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{note}]" if note else ""))


def make_token() -> str:
    code = (
        "import sys; sys.path.insert(0,'/app'); sys.path.insert(0,'/app/package')\n"
        "from pisuan.utils.auth_utils import AuthUtils\n"
        "print(AuthUtils.create_access_token({'sub':'1'}))"
    )
    out = subprocess.run(
        ["docker", "exec", API_CONTAINER, "python", "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
    )
    token = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else ""
    if not token:
        raise RuntimeError(f"无法生成 token: {out.stderr[:300]}")
    return token


class Client:
    def __init__(self, token: str) -> None:
        self.h = {"Authorization": f"Bearer {token}"}

    def post(self, path: str, payload: dict, timeout: int = 60) -> dict:
        return requests.post(f"{BASE}{path}", headers=self.h, json=payload, timeout=timeout).json()

    def get(self, path: str, params: dict | None = None, timeout: int = 30) -> dict:
        return requests.get(f"{BASE}{path}", headers=self.h, params=params, timeout=timeout).json()

    def delete(self, path: str) -> dict:
        try:
            return requests.delete(f"{BASE}{path}", headers=self.h, timeout=30).json()
        except Exception:
            return {}

    def agent(self) -> dict:
        return self.get(f"/api/agent/{AGENT_SLUG}").get("agent") or {}

    def create_thread(self, title: str) -> str:
        return self.post("/api/chat/thread", {"agent_id": AGENT_SLUG, "title": title}).get("id") or ""

    def start(self, thread_id: str, query: str) -> dict:
        resp = self.post(
            "/api/agent/runs",
            {
                "query": query,
                "agent_slug": AGENT_SLUG,
                "thread_id": thread_id,
                "tool_approval_mode": "always_trust",
            },
        )
        if not resp.get("run_id"):
            raise RuntimeError(f"start 未返回 run_id: {json.dumps(resp, ensure_ascii=False)[:600]}")
        return resp

    def wait(self, run_id: str, rounds: int = 50, gap: int = 6) -> dict:
        last: dict = {}
        for _ in range(rounds):
            time.sleep(gap)
            last = self.get(f"/api/agent/runs/{run_id}").get("run") or {}
            if last.get("status") in {"completed", "failed", "interrupted"}:
                return last
        return last

    def conversation_id(self, thread_id: str) -> int | None:
        sql = f"SELECT id FROM conversations WHERE thread_id='{thread_id}'"
        out = subprocess.run(
            ["docker", "exec", "pisuan-localized-postgres-1", "psql", "-U", "postgres", "-d", "pisuan", "-t", "-A", "-c", sql],
            capture_output=True,
            text=True,
            timeout=60,
        )
        val = out.stdout.strip()
        return int(val) if val.isdigit() else None

    def audits(self, thread_id: str) -> list[dict]:
        conv_id = self.conversation_id(thread_id)
        if not conv_id:
            return []
        sql = (
            "SELECT extra_metadata::text FROM messages "
            f"WHERE conversation_id={conv_id} AND message_type='tool_audit' ORDER BY id"
        )
        out = subprocess.run(
            ["docker", "exec", "pisuan-localized-postgres-1", "psql", "-U", "postgres", "-d", "pisuan", "-t", "-A", "-c", sql],
            capture_output=True,
            text=True,
            timeout=60,
        )
        rows = []
        for line in out.stdout.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return rows


def main() -> int:
    c = Client(make_token())
    agent = c.agent()
    if not agent:
        print(f"测试 agent {AGENT_SLUG} 不存在，先跑 setup_docx_test_agent.py")
        return 1

    ctx = (agent.get("config_json") or {}).get("context") or {}
    tools = ctx.get("tools") or []
    check("配置含 4 个 docx 工具", all(t in tools for t in DOCX_TOOLS), f"{len(tools)} 项工具")
    check("配置挂载 template-recommender 技能", "template-recommender" in (ctx.get("skills") or []), str(ctx.get("skills")))

    thread = ""
    tag = uuid.uuid4().hex[:6]
    try:
        thread = c.create_thread(f"Word联调-{tag}")
        check("线程创建成功", bool(thread), thread)

        query = (
            f"这份报告叫「Word联调报告{tag}」。请只写「1 总则」这一节的标题和一段正文，"
            "正文说明本项目为某矿区总体规划环境影响评价。把内容写进 Word 文档，我要在编辑器里直接看到。"
        )
        run = c.start(thread, query)
        run = c.wait(run["run_id"])

        audits = c.audits(thread)
        names = [a.get("tool_name") for a in audits]
        errors = {a.get("tool_name"): a.get("error_message") for a in audits if a.get("error_message")}
        print("\n实际工具调用序列：", names)
        if errors:
            print("工具报错：", json.dumps(errors, ensure_ascii=False)[:400])

        check("运行未失败", run.get("status") != "failed", str(run.get("status")))
        used = [n for n in names if n in DOCX_TOOLS]
        check("模型调用了 docx_* 工具", bool(used), str(sorted(set(used))))
        check("docx_read_outline 无注入错误", "docx_read_outline" not in errors, str(errors.get("docx_read_outline"))[:120])

        writes = [n for n in names if n in {"docx_write_section", "docx_append_section"}]
        check("发生了 Word 写入", bool(writes), str(writes))
        check(
            "Word 写入不少于 markdown 写入",
            len(writes) >= names.count("write_file"),
            f"docx={len(writes)}, write_file={names.count('write_file')}",
        )

        opened = c.get(f"/api/docx-live/by-thread/{thread}")
        session_id = (opened or {}).get("session_id")
        check("by-thread 查到会话（前端自动打开依据）", bool(session_id), str(opened)[:160])

        if session_id:
            state = c.get(f"/api/docx-live/{session_id}/state")
            paras = state.get("paragraphs")
            check("文档段落数 > 0", isinstance(paras, int) and paras > 0, f"paragraphs={paras}")
            html = requests.get(f"{BASE}/api/docx-live/{session_id}/html", headers=c.h, timeout=30).text
            check("文档 HTML 含写入内容", "总则" in html, f"html 长度={len(html)}")
    finally:
        if thread:
            c.delete(f"/api/chat/thread/{thread}")
        print(f"\n已清理线程（thread={thread}），测试 agent 保留")

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n===== {passed}/{total} 通过 =====")
    for name, ok, note in results:
        if not ok:
            print(f"FAIL: {name} [{note}]")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
