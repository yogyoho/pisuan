"""在测试 agent 上跑通「逐节引导写作」全流程，验证最终成稿进了 Word。

这一步回答用户最初的问题：「为什么段落还是写进 markdown 文件」。
前面的 verify_docx_test_agent_flow.py 只验证到卡1 发卡，本脚本把 4 步走完：
卡1 选节 → 卡2 选模板 → 卡3 填数据 → 卡4 确认，然后检查
1) Word 文档里是否出现该节正文（docx_append_section / write_section 真的被调用）；
2) markdown 归档是否照技能要求写（不冲突，二者并存）。

用法：
    cd backend
    .venv/Scripts/python.exe scripts/verify_docx_test_agent_section_flow.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import requests

BASE = "http://127.0.0.1:5050"
API_CONTAINER = "pisuan-localized-api-1"
AGENT_SLUG = "docx-eia-test"
DOCX_WRITE_TOOLS = {"docx_write_section", "docx_append_section"}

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
    tok = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else ""
    if not tok:
        raise RuntimeError(f"无法生成 token: {out.stderr[:300]}")
    return tok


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

    def cancel(self, run_id: str) -> None:
        try:
            self.post(f"/api/agent/runs/{run_id}/cancel", {})
        except Exception:
            pass

    def resume(self, thread_id: str, prev_run: str, answer: dict) -> dict:
        body = {
            "query": None,
            "agent_slug": AGENT_SLUG,
            "thread_id": thread_id,
            "meta": {},
            "resume": answer,
            "created_by_run_id": prev_run,
            "tool_approval_mode": "always_trust",
        }
        last: dict = {}
        for attempt in range(4):
            self.cancel(prev_run)
            time.sleep(2 + attempt * 2)
            last = self.post("/api/agent/runs", body)
            if last.get("run_id"):
                return last
            if (last.get("detail") or {}).get("code") != "run_busy":
                break
            active = (last.get("detail") or {}).get("active_run_id")
            if active:
                self.cancel(active)
        raise RuntimeError(f"resume 未返回 run_id: {json.dumps(last, ensure_ascii=False)[:500]}")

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

    def cards(self, thread_id: str) -> list[dict]:
        out = []
        for m in self.history(thread_id):
            for tc in m.get("tool_calls") or []:
                if tc.get("name") != "ask_user_question":
                    continue
                args = tc.get("args") or {}
                raw = args.get("questions")
                try:
                    qs = json.loads(raw) if isinstance(raw, str) else (raw or [])
                except (TypeError, json.JSONDecodeError):
                    qs = []
                out.append({"questions": qs, "form": args.get("form")})
        return out

    def tool_names(self, thread_id: str) -> list[str]:
        return [tc.get("name") for m in self.history(thread_id) for tc in (m.get("tool_calls") or [])]

    def audits(self, thread_id: str) -> list[dict]:
        conv = self.conversation_id(thread_id)
        if not conv:
            return []
        sql = (
            "SELECT extra_metadata::text FROM messages "
            f"WHERE conversation_id={conv} AND message_type='tool_audit' ORDER BY id"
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


def answer_for(questions: list[dict]) -> dict:
    ans: dict = {}
    for i, q in enumerate(questions):
        key = str(q.get("question_id") or q.get("questionId") or f"q-{i + 1}")
        opts = q.get("options") or []
        if not opts:
            cur = q.get("value")
            ans[key] = str(cur) if cur not in (None, "") else "300"
            continue
        values = [str(o.get("value")) for o in opts]
        picked = ""
        for v in values:
            if v.startswith("CH_"):
                picked = v
                break
        if not picked:
            rec = [o for o in opts if "推荐" in str(o.get("label", ""))]
            chosen = rec[0] if rec else opts[0]
            picked = str(chosen.get("value"))
        ans[key] = picked
    return ans


def purge_archive(report: str) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    for base in repo_root.glob("docker/volumes/pisuan/threads/shared/admin/workspace/workspace/template-writing"):
        target = base / report
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
            print(f"已清理写作档案: {target}")


def main() -> int:
    c = Client(make_token())
    tag = uuid.uuid4().hex[:6]
    report = f"Word流程验证{tag}"
    thread = ""
    try:
        thread = c.create_thread(f"Word流程-{tag}")
        query = (
            f"我要逐节写一份煤矿环评报告，报告名叫「{report}」。"
            "只写「总则」这一节，请先给我候选让我选。"
        )
        run = c.start(thread, query)
        if not run.get("run_id"):
            print("启动失败：", json.dumps(run, ensure_ascii=False)[:600])
            return 1
        run = c.wait(run["run_id"])

        # 逐张卡作答，最多 6 轮（选节/选模板/补数据/确认 + 可能的追问）
        for step in range(6):
            if run.get("status") != "interrupted":
                break
            cards = c.cards(thread)
            if not cards:
                print("停车但未取到卡片，终止")
                break
            card = cards[-1]
            qs = card.get("questions") or []
            labels = [q.get("question") for q in qs]
            print(f"\n--- 第 {step + 1} 张卡：{labels}")
            ans = answer_for(qs)
            print("    作答：", json.dumps(ans, ensure_ascii=False)[:300])
            run = c.resume(thread, run.get("id") or run.get("run_id"), ans)
            run = c.wait(run["run_id"])

        names = c.tool_names(thread)
        audits = c.audits(thread)
        n_audit = [a.get("tool_name") for a in audits]
        errors = {a.get("tool_name"): a.get("error_message") for a in audits if a.get("error_message")}
        print("\n工具序列：", names or n_audit)
        if errors:
            print("工具报错：", json.dumps(errors, ensure_ascii=False)[:500])

        check("流程走完未失败", run.get("status") != "failed", str(run.get("status")))

        all_names = names or n_audit
        writes = [n for n in all_names if n in DOCX_WRITE_TOOLS]
        check("Word 收到该节正文", bool(writes), str(writes))
        check(
            "docx 写入无报错",
            not any(k in DOCX_WRITE_TOOLS for k in errors),
            str({k: v for k, v in errors.items() if k in DOCX_WRITE_TOOLS})[:200],
        )

        opened = c.get(f"/api/docx-live/by-thread/{thread}")
        sid = (opened or {}).get("session_id")
        check("by-thread 会话在场（前端会自动展开）", bool(sid), str(opened)[:140])

        if sid:
            state = c.get(f"/api/docx-live/{sid}/state")
            paras = state.get("paragraphs") or 0
            html = requests.get(f"{BASE}/api/docx-live/{sid}/html", headers=c.h, timeout=30).text
            check("文档有内容", paras > 0, f"paragraphs={paras}")
            check("文档 HTML 含「总则」", "总则" in html, f"len={len(html)}")

        check("markdown 归档同时存在（技能要求，二者不冲突）", "write_file" in all_names, str(all_names.count("write_file")))
    finally:
        if thread:
            c.delete(f"/api/chat/thread/{thread}")
        purge_archive(report)
        print(f"\n已清理线程与写作档案（report={report}）")

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n===== {passed}/{len(results)} 通过 =====")
    for name, ok, note in results:
        if not ok:
            print(f"FAIL: {name} [{note}]")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
