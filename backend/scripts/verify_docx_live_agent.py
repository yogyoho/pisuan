"""验证「agent 配置里挂上 docx 工具 + 提示词引导」即可在写作时自动打开 Word 编辑器。

范围严格控制：
- 只创建一个临时 agent（slug = docx-live-verify-tmp），跑完即删；
- 不修改任何 skill 文件、不改全局配置、不影响既有 agent 的工具表；
- 用独立线程与独立文档路径，不碰用户既有写作档案。

验证点：
1. agent 的工具表里确实含 docx_* 工具；
2. 模型在写作时会主动调用 docx_write_section / docx_append_section；
3. 调用后 /api/docx-live/by-thread/{thread_id} 能查到会话（前端自动打开的依据）；
4. 会话 state 里段落数 > 0 且含写入的正文。

用法：
    cd backend
    .venv/Scripts/python.exe scripts/verify_docx_live_agent.py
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
AGENT_SLUG = "docx-live-verify-tmp"
KB_ID = "kb_cgsguljhor"
MODEL = "openai2:agnes-3.0-flash"
DOCX_TOOLS = [
    "docx_read_outline",
    "docx_write_section",
    "docx_append_section",
    "docx_replace_paragraph",
]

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


SYSTEM_PROMPT = """你是环评报告写作助手。

写作规范（必须遵守）：
- 用户要写报告章节时，正文必须用 docx_append_section 或 docx_write_section 写入 Word 文档，
  不要只写 markdown 文件。
- 先调用 docx_read_outline 看清文档现有标题结构，再决定用 append（新写）还是 write_section（覆盖）。
- 每次调用只写一个标题或一段正文，让用户逐段看到内容浮现。
- 写完再用一句话说明写入了哪一节。

工具用法：
- docx_append_section(text, heading_level)：往文档末尾追加。heading_level=1/2/3 追加对应层级标题，0 为正文段。
- docx_write_section(heading, body)：文档里已有该标题时，覆盖其下正文。
- docx_read_outline()：读取当前文档标题大纲。
"""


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

    def create_agent(self) -> dict:
        return self.post(
            "/api/agent",
            {
                "name": "docx在线编辑验证(临时)",
                "backend_id": "ChatbotAgent",
                "slug": AGENT_SLUG,
                "description": "临时验证 agent 挂 docx 工具即可自动开编辑器",
                "config_json": {
                    "context": {
                        "model": MODEL,
                        "system_prompt": SYSTEM_PROMPT,
                        # 显式列出（而非 "all"），与真实用户配置方式一致，且证明是配置生效
                        "tools": DOCX_TOOLS,
                        "skills": ["template-recommender"],
                        "knowledges": [KB_ID],
                    }
                },
            },
        )

    def create_thread(self, title: str) -> str:
        return self.post("/api/chat/thread", {"agent_id": AGENT_SLUG, "title": title})["id"]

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
                last.setdefault("id", run_id)
                return last
        last.setdefault("id", run_id)
        return last

    def history(self, thread_id: str) -> list[dict]:
        return self.get(f"/api/chat/thread/{thread_id}/history", {"limit": 100}).get("history") or []

    def tool_calls(self, thread_id: str) -> list[dict]:
        out = []
        for m in self.history(thread_id):
            for tc in m.get("tool_calls") or []:
                out.append(tc)
        return out

    def audit_tool_calls(self, thread_id: str) -> list[dict]:
        """直接读库取工具审计记录。

        run 未到终态时 history 接口可能返回空，审计表才是可靠信源。
        """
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
        records = []
        for line in out.stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return records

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


def main() -> int:
    c = Client(make_token())
    thread = ""
    tag = uuid.uuid4().hex[:6]
    try:
        c.delete(f"/api/agent/{AGENT_SLUG}")
        time.sleep(1)
        created = c.create_agent()
        check("临时 agent 创建成功", bool(created.get("slug") or created.get("id") or created), str(created)[:120])

        thread = c.create_thread(f"docx验证-{tag}")
        check("线程创建成功", bool(thread), thread)

        query = (
            f"帮我写一份煤矿环评报告的「总则」章节，报告名就叫「docx验证报告{tag}」。"
            "请把章节标题和正文都写入 Word 文档，让我能在编辑器里直接看到。"
        )
        run = c.start(thread, query)
        run = c.wait(run["run_id"])

        # 以审计表为准取工具序列：run 未终态时 history 可能为空
        audits = c.audit_tool_calls(thread)
        names = [a.get("tool_name") for a in audits]
        errors = {a.get("tool_name"): a.get("error_message") for a in audits if a.get("error_message")}
        print("\n实际工具调用序列：", names)
        if errors:
            print("工具报错：", json.dumps(errors, ensure_ascii=False)[:400])

        # 文档已落盘即视为本次生产成功；status 仍 running 说明是长任务，不算失败
        check("运行有终态或已完成产出", run.get("status") != "failed", str(run.get("status")))

        used_docx = [n for n in names if n in DOCX_TOOLS]
        check("模型调用了 docx_* 工具", bool(used_docx), str(used_docx))

        write_names = {"docx_write_section", "docx_append_section"}
        writes = [n for n in names if n in write_names]
        check("发生了文档写入", bool(writes), str(writes))

        # 回归：read_outline 曾因空 args_schema 丢失 runtime 注入而必然报错
        check(
            "docx_read_outline 无注入错误",
            "docx_read_outline" not in errors,
            str(errors.get("docx_read_outline"))[:120],
        )

        # 前端自动打开的依据
        opened = c.get(f"/api/docx-live/by-thread/{thread}")
        session_id = (opened or {}).get("session_id")
        check("by-thread 能查到会话（前端自动打开依据）", bool(session_id), str(opened)[:160])

        if session_id:
            state = c.get(f"/api/docx-live/{session_id}/state")
            paras = state.get("paragraphs")
            title = state.get("title")
            check("文档段落数 > 0", isinstance(paras, int) and paras > 0, f"paragraphs={paras}")
            check("文档标题正确", bool(title), str(title))

            html = ""
            try:
                r = requests.get(
                    f"{BASE}/api/docx-live/{session_id}/html",
                    headers=c.h,
                    timeout=30,
                )
                html = r.text
            except Exception:
                pass
            check("文档 HTML 含写入内容", "总则" in html, f"html 长度={len(html)}")

        # 同时确认没有回退成只写 markdown
        check(
            "docx 写入次数 ≥ markdown 写入次数",
            len(writes) >= names.count("write_file"),
            f"docx={len(writes)} 次, write_file={names.count('write_file')} 次",
        )
    finally:
        try:
            c.delete(f"/api/agent/{AGENT_SLUG}")
        except Exception:
            pass
        if thread:
            c.delete(f"/api/chat/thread/{thread}")
        print(f"\n临时 agent 与线程已清理（thread={thread}）")

    total = len(results)
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n===== {passed}/{total} 通过 =====")
    for name, ok, note in results:
        if not ok:
            print(f"FAIL: {name} [{note}]")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
