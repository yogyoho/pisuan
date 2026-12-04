"""验证测试 agent 在「逐节引导写作」真实流程下工具链完整。

重点：该 agent 的 tools 是显式列表（不是 "all"），需要确认技能激活后
list_kbs / get_templates 等依赖工具能正常执行，不发 "not a valid tool"。

用法：
    cd backend
    .venv/Scripts/python.exe scripts/verify_docx_test_agent_flow.py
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
    out = subprocess.run(["docker", "exec", API_CONTAINER, "python", "-c", code], capture_output=True, text=True, timeout=60)
    token = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else ""
    if not token:
        raise RuntimeError(f"无法生成 token: {out.stderr[:300]}")
    return token


class Client:
    def __init__(self, token: str) -> None:
        self.h = {"Authorization": f"Bearer {token}"}

    def post(self, path: str, payload: dict) -> dict:
        return requests.post(f"{BASE}{path}", headers=self.h, json=payload, timeout=60).json()

    def get(self, path: str, params: dict | None = None) -> dict:
        return requests.get(f"{BASE}{path}", headers=self.h, params=params, timeout=30).json()

    def delete(self, path: str) -> dict:
        try:
            return requests.delete(f"{BASE}{path}", headers=self.h, timeout=30).json()
        except Exception:
            return {}

    def create_thread(self, title: str) -> str:
        return self.post("/api/chat/thread", {"agent_id": AGENT_SLUG, "title": title}).get("id") or ""

    def start(self, thread_id: str, query: str) -> dict:
        return self.post(
            "/api/agent/runs",
            {"query": query, "agent_slug": AGENT_SLUG, "thread_id": thread_id, "tool_approval_mode": "always_trust"},
        )

    def wait(self, run_id: str, rounds: int = 40, gap: int = 6) -> dict:
        last: dict = {}
        for _ in range(rounds):
            time.sleep(gap)
            last = self.get(f"/api/agent/runs/{run_id}").get("run") or {}
            if last.get("status") in {"completed", "failed", "interrupted"}:
                return last
        return last

    def audits(self, conversation_id: int) -> list[dict]:
        sql = (
            "SELECT extra_metadata::text FROM messages "
            f"WHERE conversation_id={conversation_id} AND message_type='tool_audit' ORDER BY id"
        )
        out = subprocess.run(
            ["docker", "exec", "pisuan-localized-postgres-1", "psql", "-U", "postgres", "-d", "pisuan", "-t", "-A", "-c", sql],
            capture_output=True,
            text=True,
            timeout=60,
        )
        rows = []
        for line in out.stdout.splitlines():
            if line.strip().startswith("{"):
                try:
                    rows.append(json.loads(line.strip()))
                except json.JSONDecodeError:
                    pass
        return rows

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
        thread = c.create_thread(f"流程联调-{tag}")
        query = "我要逐节写一份煤矿环评报告，报告名叫「流程联调报告{0}」，先给我第一节的候选让我选。".format(tag)
        run = c.start(thread, query)
        if not run.get("run_id"):
            print("启动失败：", json.dumps(run, ensure_ascii=False)[:600])
            return 1
        run = c.wait(run["run_id"])

        conv = c.conversation_id(thread)
        audits = c.audits(conv) if conv else []
        names = [a.get("tool_name") for a in audits]
        errors = {a.get("tool_name"): a.get("error_message") for a in audits if a.get("error_message")}
        print("\n工具序列：", names)
        if errors:
            print("报错：", json.dumps(errors, ensure_ascii=False)[:600])

        check("运行未失败", run.get("status") != "failed", str(run.get("status")))
        check("技能依赖工具可执行（无 not a valid tool）",
              not any("not a valid tool" in str(v) or "is not a valid" in str(v) for v in errors.values()),
              str(list(errors))[:150])

        kb_tools = {"list_kbs", "get_templates", "list_leaf_sections", "list_report_types", "query_kb"}
        used_kb = [n for n in names if n in kb_tools]
        check("知识库/模板工具被调用", bool(used_kb), str(used_kb))
        check("ask_user_question 发卡", "ask_user_question" in names, str(names[:8]))
        check("本轮未误写 Word（应停在发卡）",
              not any(n in {"docx_write_section", "docx_append_section"} for n in names),
              "发卡即停符合预期")
    finally:
        if thread:
            c.delete(f"/api/chat/thread/{thread}")
        print(f"\n已清理线程（thread={thread}）")

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n===== {passed}/{len(results)} 通过 =====")
    for name, ok, note in results:
        if not ok:
            print(f"FAIL: {name} [{note}]")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
