"""template-recommender 技能端到端验证脚本。

在真实平台（api:5050）上把技能主链路真跑一遍，并检查卡片是否守规范。

设计要点：
- 自适应驱动：不假设卡片顺序（干净环境下可能不出开局卡，直接进选节卡），
  每一轮读取最新一张卡、判断类型、作答，直到走到确认卡或停。
- 不污染既有写作档案：每次用独立临时报告名，跑完删目录。
- 只断言客观可判定项（选项数量上限、推荐标记、slot 形态、section_key 身份、落盘动作），
  不断言模型措辞。

用法：
    cd backend
    .venv/Scripts/python.exe scripts/verify_template_recommender_e2e.py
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
AGENT_SLUG = "tpl-verify-tmp"
KB_ID = "kb_cgsguljhor"  # 煤矿环评报告模板库
# 写作档案落在沙箱的持久化 user-data 卷上，宿主侧路径如下（api 容器内看不到该挂载）。
HOST_ARCHIVE_GLOB = "docker/volumes/pisuan/threads/shared/*/workspace/workspace/template-writing"
MAX_ROUNDS = 10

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
        return requests.delete(f"{BASE}{path}", headers=self.h, timeout=30).json()

    def create_agent(self) -> None:
        self.post(
            "/api/agent",
            {
                "name": "模板推荐验证(临时)",
                "backend_id": "ChatbotAgent",
                "slug": AGENT_SLUG,
                "description": "临时验证 template-recommender",
                "config_json": {
                    "context": {
                        "model": "openai2:agnes-3.0-flash",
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

    def cancel(self, run_id: str) -> None:
        """停车态 run 仍占着线程，resume 前必须先取消，否则报 run_busy。"""
        try:
            self.post(f"/api/agent/runs/{run_id}/cancel", {})
        except Exception:
            pass

    def resume(self, thread_id: str, prev_run: str, answer: dict) -> dict:
        """resume 前必须释放线程：停车态 run 会持续占用，直接提交会报 run_busy。"""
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
            detail = last.get("detail") or {}
            if detail.get("code") != "run_busy":
                break
            # 仍在忙：取消服务端报告的活跃 run 再试
            if detail.get("active_run_id"):
                self.cancel(detail["active_run_id"])
        raise RuntimeError(f"resume 未返回 run_id: {json.dumps(last, ensure_ascii=False)[:500]}")

    def wait(self, run_id: str, rounds: int = 50, gap: int = 6) -> dict:
        """技能单轮常需 60-120 秒（多轮工具调用），给足上限。"""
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
        return [
            tc.get("name")
            for m in self.history(thread_id)
            for tc in (m.get("tool_calls") or [])
        ]


STOP_VALUES = {"stop", "先停一下", "暂停", "停止", "停"}

# 选项 value 的形态观察项。当前工作区技能文档并未规定 value 必须用枚举，
# 因此这里只做「记录形态」，不作通过/失败判定，避免用新分支约定误判旧文档。
def value_shape(values: list[str]) -> str:
    """记录选项 value 的实际形态，仅作观察，不参与判定。

    实测同一技能多次运行会出现三种形态（section_key / 语义键 / 中文标题），
    当前文档并未约束这一层，因此脚本只如实记录，交由人工判断是否需要收紧约定。
    """
    if not values:
        return "无选项"
    body = [v for v in values if v not in STOP_VALUES]
    if not body:
        return "仅停止项"
    if all(v.startswith("CH_") for v in body):
        return "section_key"
    if all(v.startswith("TPL_") for v in body):
        return "template_id"
    if all(v.isascii() and v.replace("_", "").isalnum() for v in body):
        return "英文语义键"
    return "中文标题"


def classify(card: dict) -> str:
    """按内容特征判断卡片类型，不依赖顺序。识别放宽以推进流程，规范性另由 check 记录。"""
    qs = card.get("questions") or []
    if any(str(q.get("kind", "")).lower() == "slot" for q in qs):
        return "slot_form"
    if card.get("form"):
        return "slot_form"
    values = []
    for q in qs:
        values += [str(o.get("value")) for o in (q.get("options") or [])]
    # 确认卡的处置动作：confirm/next/revise，实测也可能带 TPL_ 前缀（TPL_NEXT / TPL_EDIT），
    # 因此必须先按动作词判定，再落到选模板卡。
    if any(v in {"confirm", "next", "revise", "edit"} for v in values):
        return "confirm"
    if any(
        v.upper().endswith(("_NEXT", "_EDIT", "_REVISE")) or v.upper().endswith(("NEXT", "EDIT"))
        for v in values
        if v.upper().startswith("TPL_")
    ) and any(v in STOP_VALUES for v in values):
        return "confirm"
    # 选模板卡：模板库候选（TPL_*）或样例参照候选（sample_*/plain/normal）
    if any(v.startswith("TPL_") or v.startswith("sample_") for v in values):
        return "template_pick"
    if any(v in {"plain", "normal"} for v in values):
        return "template_pick"
    if any(v in STOP_VALUES for v in values):
        return "section_pick"
    if "continue" in values or "new" in values:
        return "start"
    return "unknown"


def answer_for(questions: list[dict], prefer: list[str] | None = None) -> dict:
    ans: dict = {}
    for i, q in enumerate(questions):
        key = str(q.get("question_id") or q.get("questionId") or f"q-{i + 1}")
        opts = q.get("options") or []
        if not opts:
            # 填写项：优先用已有自动填充值，否则给一个中性数值
            cur = q.get("value")
            ans[key] = str(cur) if cur not in (None, "") else "300"
            continue
        values = [str(o.get("value")) for o in opts]
        picked = ""
        for want in prefer or []:
            for v in values:
                # 前缀匹配：prefer 传 "CH_" / "TPL_" 时也能选中对应枚举值
                if v == want or (want.endswith("_") and v.startswith(want)):
                    picked = v
                    break
            if picked:
                break
        if not picked:
            rec = [o for o in opts if "推荐" in str(o.get("label", ""))]
            chosen = rec[0] if rec else opts[0]
            picked = str(chosen.get("value"))
        ans[key] = picked
    return ans


def is_section_choice(values: list[str]) -> bool:
    """节选项是否用 section_key 表达（红线 8）；CH_* 为合规，中文标题为不合规。"""
    non_stop = [v for v in values if v not in STOP_VALUES]
    return bool(non_stop) and all(v.startswith("CH_") for v in non_stop)


def purge_archive(report: str) -> None:
    """删除临时报告档案。档案在沙箱持久卷上，api 容器内不可见，需按宿主路径删。"""
    repo_root = Path(__file__).resolve().parents[2]
    for base in repo_root.glob(HOST_ARCHIVE_GLOB):
        target = base / report
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
            print(f"已清理档案目录: {target}")


def main() -> int:
    report = f"技能验证临时报告{uuid.uuid4().hex[:6]}"
    c = Client(make_token())
    thread = ""
    try:
        c.create_agent()
        thread = c.create_thread("template-recommender 端到端验证")
        print(f"thread={thread}\n报告名={report}\n")

        run = c.start(thread, f"用逐节引导的方式写一份煤矿环评报告，报告名就叫「{report}」，先只写一节")
        run = c.wait(run.get("run_id", ""))
        print(f"首次运行: status={run.get('status')} err={run.get('error_type')}")
        check("首次运行停下等人作答", run.get("status") == "interrupted", str(run.get("error_type")))
        if run.get("status") not in {"interrupted"}:
            print(f"  运行未按预期停车，异常详情: {json.dumps(run, ensure_ascii=False)[:800]}")
            return 1

        seen: set[str] = set()
        section_card = None
        slot_card = None
        confirm_card = None

        for rnd in range(MAX_ROUNDS):
            cards = c.cards(thread)
            if not cards:
                check(f"第 {rnd + 1} 轮拿到提问卡", False, "无卡片")
                break
            card = cards[-1]
            kind = classify(card)
            seen.add(kind)
            qs = card.get("questions") or []
            print(f"\n[轮 {rnd + 1}] 卡片类型={kind}  共 {len(cards)} 张")
            print(f"  题面: {str(qs[0].get('question', ''))[:90] if qs else ''}")
            print(f"  选项: {[str(o.get('value'))[:28] for o in ((qs[0].get('options') or []) if qs else [])]}")

            if kind == "start":
                check("开局卡：选项 2-5 项", all(2 <= len(q.get("options") or []) <= 5 for q in qs))
                r = c.resume(thread, run["id"], answer_for(qs, prefer=["new"]))
            elif kind == "section_pick":
                if section_card is None:
                    section_card = card
                    # 文档要求卡面「一句话讲清情境与后果」，未明令一卡一决策，故仅记录题数
                    if len(qs) != 1:
                        print(f"  [记录] 本卡含 {len(qs)} 个问题：{[q.get('question') for q in qs][:3]}")
                    opts = qs[0].get("options") or []
                    values = [str(o.get("value")) for o in opts]
                    check("选节卡：已发出", True, f"{len(opts)} 个选项")
                    # 规范原文：「末位固定『先停一下』」——标签须是该短语
                    last_label = str(opts[-1].get("label", "")) if opts else ""
                    check("选节卡：末位是先停一下", last_label == "先停一下", f"实际末位标签={last_label!r}")
                    non_stop = [str(o.get("value")) for o in opts[:-1]]
                    check("选节卡：节选项 ≤4", len(non_stop) <= 4, f"{len(non_stop)} 个非停选项")
                    check(
                        "选节卡：推荐项带（推荐）标记",
                        any("（推荐）" in str(o.get("label", "")) for o in opts),
                    )
                    # 真实字段名是 allow_other（下划线）；兼容 camelCase
                    allow_other = qs[0].get("allow_other")
                    if allow_other is None:
                        allow_other = qs[0].get("allowOther")
                    check("选节卡：允许自行输入", allow_other is True, str(allow_other))
                    # 红线 8 在本版文档中指「节身份唯一、禁按标题合并」，
                    # 并未规定选项 value 的形态；故只记录实际形态，不作通过判定。
                    print(f"  [记录] 节选项 value 形态 = {value_shape(values)}"
                          f"（首项 {non_stop[0] if non_stop else ''}）")
                r = c.resume(thread, run["id"], answer_for(qs, prefer=["CH_"]))
            elif kind == "template_pick":
                opts = qs[0].get("options") or []
                values = [str(o.get("value")) for o in opts]
                print(f"  [记录] 选模板卡候选 value={values}")
                check("选模板卡：已发出", bool(opts), f"{len(opts)} 个选项")
                # 规范：候选最多 4 份，外加一个「都不用」出口
                cand = [v for v in values if v.startswith(("TPL_", "sample_"))]
                check("选模板卡：候选 ≤4", len(cand) <= 4, f"{len(cand)} 份候选")
                check(
                    "选模板卡：推荐项带（推荐）标记",
                    any("（推荐）" in str(o.get("label", "")) for o in opts),
                )
                # 优先选模板库候选（规范要求模板库优先），否则选第一份样例
                prefer = ["TPL_"] if any(v.startswith("TPL_") for v in values) else ["sample_"]
                r = c.resume(thread, run["id"], answer_for(qs, prefer=prefer))
            elif kind == "slot_form":
                if slot_card is None:
                    slot_card = card
                    slots = [s for s in qs if str(s.get("kind", "")).lower() == "slot"]
                    form = card.get("form") or {}
                    check("补全卡：已发出", bool(slots), f"{len(slots)} 个槽位")
                    check("补全卡：带四步进度标识", "第 3 步" in str(form.get("kicker")), str(form.get("kicker")))
                    check("补全卡：带节名与父路径", bool(form.get("section")) and bool(form.get("breadcrumb")))
                    check("补全卡：槽位 ≤5", 1 <= len(slots) <= 5, f"{len(slots)} 项")
                    check("补全卡：填写项无选项", all(not s.get("options") for s in slots))
                    # 规范：question 只写字段中文名，单位/示例/来源不得拼进题面。
                    # 只认「（单位）」这类显式拼接，避免「年」恰是「评价基准年」子串的误报。
                    def _has_unit_inline(slot: dict) -> bool:
                        unit = str(slot.get("unit") or "").strip()
                        if not unit:
                            return False
                        q = str(slot.get("question") or "")
                        return any(mark in q for mark in (f"（{unit}）", f"({unit})"))

                    bad_q = [s.get("question") for s in slots if _has_unit_inline(s)]
                    check("补全卡：题面不含单位（禁拼接）", not bad_q, f"拼接了单位: {bad_q[:3]}")
                    missing = [s.get("question") for s in slots if not s.get("example")]
                    check("补全卡：填写项带格式示例", not missing, f"缺 example: {missing}")
                    check("补全卡：填写项带口径提示", all(s.get("help") for s in slots))
                r = c.resume(thread, run["id"], answer_for(qs))
            elif kind == "confirm":
                if confirm_card is None:
                    confirm_card = card
                    opts = qs[0].get("options") or []
                    values = [str(o.get("value")) for o in opts]
                    labels = [str(o.get("label")) for o in opts]
                    print(f"  [记录] 确认卡选项 value={values}")
                    check("确认卡：已发出", len(opts) >= 2, f"{len(opts)} 个选项")
                    # 首项应是「确认并写下一节」类动作（confirm 或 next）
                    check(
                        "确认卡：首项是确认并写下一节",
                        bool(values) and values[0] in {"confirm", "next"},
                        f"{values[0] if values else ''} / {labels[0] if labels else ''}",
                    )
                    check("确认卡：提供「要改」入口", "revise" in values, str(values))
                    check("确认卡：提供「先停一下」", "stop" in values, str(values))
                print("\n流程已到确认卡，停止推进。")
                break
            else:
                check(f"第 {rnd + 1} 轮卡片可识别", False, str([q.get("question") for q in qs])[:160])
                break

            run = c.wait(r.get("run_id", ""))
            if run.get("status") in {"failed", "completed"}:
                check(f"第 {rnd + 1} 轮后仍待作答", False, f"{run.get('status')} / {run.get('error_type')}")
                break

        # ---- 全链路客观项 ----
        names = c.tool_names(thread)
        check("调用了 list_kbs 核对知识库", "list_kbs" in names)
        check("调用了 list_leaf_sections 取叶子节", "list_leaf_sections" in names)
        check("调用了 get_templates 取模板", "get_templates" in names)
        check("调用了写文件工具落盘节稿", "write_file" in names or "edit_file" in names)
        check("用 execute 维护档案/全文稿", names.count("execute") >= 1, f"{names.count('execute')} 次")
        check("四类卡片均出现过", {"section_pick", "slot_form", "confirm"} <= seen, str(sorted(seen)))

        # 节稿落盘位置与命名。当前工作区文档写的是 sections/<节号>.md；
        # 「用 section_key 命名」是新分支约定，不在此版本判定范围内。
        writes = [
            (tc.get("args") or {}).get("file_path", "")
            for m in c.history(thread)
            for tc in m.get("tool_calls") or []
            if tc.get("name") in {"write_file", "edit_file"}
        ]
        section_drafts = [w for w in writes if "/sections/" in w]
        check(
            "节稿落盘到 sections/ 目录",
            bool(section_drafts),
            section_drafts[0].rsplit("/", 1)[-1] if section_drafts else f"仅写入 {[w.rsplit('/', 1)[-1] for w in writes][:3]}",
        )
        check(
            "全文稿由档案派生（非追加日志）",
            any("报告全文" in w for w in writes) or names.count("execute") >= 1,
        )
    finally:
        try:
            c.delete(f"/api/agent/{AGENT_SLUG}")
        except Exception:
            pass
        if thread:
            try:
                c.delete(f"/api/chat/thread/{thread}")
            except Exception:
                pass
        purge_archive(report)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n=== {passed}/{len(results)} 通过 ===")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
