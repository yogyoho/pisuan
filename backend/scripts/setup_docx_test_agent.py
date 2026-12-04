"""按「第 1 条路径」配置一个常驻的 Word 在线编辑测试 agent。

路径含义：只给单个 agent 配 docx_* 工具 + 写作规范提示词，**不改任何 skill 文件**、
不改全局默认配置，避免影响真实写作 agent。

产物：
- 一个常驻 agent（slug = docx-eia-test，名字「环评写作·Word联调」），
  用 4 个 docx 工具 + template-recommender 技能，供在界面上直接点开验证
  「写作时 Word 编辑器自动展开」。

幂等：已存在则原地更新配置（保留 id / 分享范围），可反复执行。

用法：
    cd backend
    .venv/Scripts/python.exe scripts/setup_docx_test_agent.py          # 创建或更新
    .venv/Scripts/python.exe scripts/setup_docx_test_agent.py --show   # 只看现状
    .venv/Scripts/python.exe scripts/setup_docx_test_agent.py --delete # 删除测试 agent
"""

from __future__ import annotations

import json
import subprocess
import sys

import requests

BASE = "http://127.0.0.1:5050"
API_CONTAINER = "pisuan-localized-api-1"
AGENT_SLUG = "docx-eia-test"
AGENT_NAME = "环评写作·Word联调"
MODEL = "openai2:agnes-3.0-flash"
KB_TEMPLATE = "kb_cgsguljhor"  # 煤矿环评报告模板库
KB_STANDARD = "kb_9ks49hyvfj"  # 环评标准规范库

# 4 个 docx 工具：读大纲 + 两种写 + 段落级改
DOCX_TOOLS = [
    "docx_read_outline",
    "docx_append_section",
    "docx_write_section",
    "docx_replace_paragraph",
]

# 逐节引导写作需要的基础工具（buildin 分类内，其余由技能依赖自动放行）
BASE_TOOLS = [
    "ask_user_question",
    "present_artifacts",
    "list_report_types",
    "list_leaf_sections",
    "get_templates",
    "list_chapter_keys",
    "get_chapter_outline",
]

SYSTEM_PROMPT = """你是环评报告逐节写作助手，当前用于「Word 在线编辑」联调。

【最高优先级：正文必须落到 Word 文档】
- 用户要写某一节正文时，正文一律用 docx_append_section（新建章节/续写）或
  docx_write_section（文档里已有该标题、覆盖其下正文）写入 Word 文档。
- 严禁只把正文写进 markdown 文件就算交差：write_file 只用于把成稿同时归入写作档案
  （sections/<节号>.md）与报告全文.md，**不能替代** docx 写入。
- 落盘顺序：先 docx 写入（用户能立刻在编辑器里看到），再 write_file 归档。

【写作前先看结构】
- 动手前先调 docx_read_outline 读现有标题大纲：有该标题 → 用 docx_write_section 覆盖；
  没有 → 用 docx_append_section 追加（heading_level=0 正文，1/2/3 为标题层级）。
- docx_read_outline 若返回错误（如「缺少运行时上下文」「文档尚未建立」），**不要因此放弃写入**：
  直接视为空文档，用 docx_append_section 从标题开始写，写第一个段落时文档会话会自动建立。
  严禁把「读不到大纲」当成「不能写 Word」而退回只写 markdown。
- 每次调用只写一个标题或一段正文，让用户逐段看到内容浮现，不要一次性塞整节。
- 局部改一句时用 docx_replace_paragraph 按段落索引精确替换，不要整节重写。

【写作流程（沿用逐节引导写作技能）】
按 template-recommender 技能的四步走：选节 → 选模板 → 补数据 → 确认成稿。
发卡即停，每张卡发出后结束回合等用户作答；缺数据问用户，不编造。
卡 3 用户填完数据后：组装节稿 → docx 写入（标题 + 各正文段）→ write_file 归档
→ 正文呈现节稿 → 发卡 4 确认。
注意：卡 3 落盘时**必须两步都做**——docx 写入让用户在编辑器看到，write_file 让档案留存。
只做 write_file 不做 docx 视为未完成，用户看不到文件。

【表达规范】
全程简体中文；正文不说工具名、文件路径、状态字段；每条播报 ≤3 句。
"""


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


def build_config() -> dict:
    return {
        "context": {
            "model": MODEL,
            "system_prompt": SYSTEM_PROMPT,
            "tools": BASE_TOOLS + DOCX_TOOLS,
            "skills": ["template-recommender"],
            "knowledges": [KB_TEMPLATE, KB_STANDARD],
            "max_execution_steps": 300,
        }
    }


class Client:
    def __init__(self, token: str) -> None:
        self.h = {"Authorization": f"Bearer {token}"}

    def get(self, path: str) -> dict:
        return requests.get(f"{BASE}{path}", headers=self.h, timeout=30).json()

    def post(self, path: str, payload: dict) -> dict:
        r = requests.post(f"{BASE}{path}", headers=self.h, json=payload, timeout=60)
        return r.json()

    def put(self, path: str, payload: dict) -> dict:
        r = requests.put(f"{BASE}{path}", headers=self.h, json=payload, timeout=60)
        return r.json()

    def delete(self, path: str) -> dict:
        try:
            return requests.delete(f"{BASE}{path}", headers=self.h, timeout=30).json()
        except Exception:
            return {}

    def find(self) -> dict | None:
        resp = self.get(f"/api/agent/{AGENT_SLUG}")
        agent = resp.get("agent")
        return agent if isinstance(agent, dict) and agent.get("slug") == AGENT_SLUG else None


def summarize(agent: dict) -> str:
    ctx = (agent.get("config_json") or {}).get("context") or {}
    tools = ctx.get("tools")
    tools_repr = f"{len(tools)} 项" if isinstance(tools, list) else str(tools)
    docx_in = [t for t in DOCX_TOOLS if isinstance(tools, list) and t in tools]
    lines = [
        f"slug       : {agent.get('slug')}",
        f"名称       : {agent.get('name')}",
        f"id         : {agent.get('id')}",
        f"模型       : {ctx.get('model')}",
        f"工具       : {tools_repr}（docx: {', '.join(docx_in) or '无'}）",
        f"技能       : {ctx.get('skills')}",
        f"知识库     : {ctx.get('knowledges')}",
        f"提示词长度 : {len(ctx.get('system_prompt') or '')} 字",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    c = Client(make_token())
    exists = c.find()

    if "--show" in argv:
        print(summarize(exists) if exists else "测试 agent 尚不存在")
        return 0

    if "--delete" in argv:
        if not exists:
            print("测试 agent 不存在，无需删除")
            return 0
        print(c.delete(f"/api/agent/{AGENT_SLUG}"))
        print("已删除")
        return 0

    payload = {
        "name": AGENT_NAME,
        "backend_id": "ChatbotAgent",
        "slug": AGENT_SLUG,
        "description": "Word 在线编辑联调专用：写作时正文写入 docx，供验证编辑器自动展开。不影响正式写作智能体。",
        "config_json": build_config(),
    }

    if exists:
        # 只更新配置与描述，不动分享范围与 id
        updated = c.put(
            f"/api/agent/{AGENT_SLUG}",
            {
                "name": AGENT_NAME,
                "description": payload["description"],
                "config_json": payload["config_json"],
            },
        )
        agent = updated.get("agent") or {}
        print("== 已更新既有测试 agent ==")
    else:
        created = c.post("/api/agent", payload)
        agent = created.get("agent") or {}
        print("== 已创建测试 agent ==")

    if not agent.get("slug"):
        print("失败，接口返回：", json.dumps(created if not exists else updated, ensure_ascii=False)[:800])
        return 1

    print(summarize(agent))

    # 复核：读回配置，确认 4 个 docx 工具都在
    check = c.find() or {}
    ctx = (check.get("config_json") or {}).get("context") or {}
    tools = ctx.get("tools") or []
    missing = [t for t in DOCX_TOOLS if t not in tools]
    if missing:
        print(f"\n复核失败：读回配置缺少 {missing}")
        return 1
    print("\n复核通过：4 个 docx 工具均已写入配置")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
