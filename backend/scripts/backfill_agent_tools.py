"""Phase 4/6 数据步骤：为选了技能的存量智能体补选工具（方案 T 的配套迁移）。

背景：0.7 线的技能用 frontmatter tool_dependencies 自动拉起工具；迁移采用方案 T（用户裁决）
后工具不再随技能拉起，选了技能但没选工具的存量智能体会缺工具。本脚本扫描智能体配置，
按「技能 → 补选工具」映射给出补集建议；`--apply` 时把缺的工具写回 config_json.tools。

只读扫描：不带 --apply 时仅 SELECT 与打印，不写库。
连接串从 --url 或环境变量 DATABASE_URL 读取（与部署配置同源）。

用法（新栈部署后在 backend 目录）：
    python scripts/backfill_agent_tools.py --url "$DATABASE_URL"            # dry-run
    python scripts/backfill_agent_tools.py --url "$DATABASE_URL" --apply    # 写回
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse, unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from pisuan.modules.extensions.tools.builtin import BASE_TOOL_NAMES  # noqa: E402
from pisuan.modules.extensions.tools.registry import get_all_tool_instances  # noqa: E402

# 技能 → 0.7 线 tool_dependencies（A1 迁入时删除的依赖键，是补选映射的原始依据）。
# 知识库读取类（list_kbs/query_kb/get_mindmap）与文件中间件（read_file/write_file/edit_file/
# execute）不在注册表/不在必选之列，见 _BACKFILL_EXCLUDE。
SKILL_TOOL_DEPENDENCIES: dict[str, dict[str, list[str]]] = {
    "coal-eia-writer": {"tools": ["ask_user_question", "present_artifacts", "list_kbs", "query_kb"], "skills": []},
    "coal-eia-chapter-writer": {"tools": ["ask_user_question", "present_artifacts", "list_kbs", "query_kb"], "skills": ["coal-eia-writer"]},
    "coal-eia-reviewer": {"tools": ["present_artifacts"], "skills": []},
    "compliance-checker": {"tools": ["list_kbs", "query_kb", "read_file", "get_chapter_outline", "list_report_types", "list_chapter_keys"], "skills": []},
    "slot-filler": {"tools": ["query_kb", "ask_user_question", "get_templates", "list_report_types"], "skills": ["template-recommender"]},
    "template-recommender": {
        "tools": ["list_kbs", "get_mindmap", "query_kb", "get_templates", "list_report_types", "list_leaf_sections", "ask_user_question", "read_file", "write_file", "edit_file", "execute"],
        "skills": [],
    },
    "deep-research": {"tools": ["web_search", "present_artifacts"], "skills": []},
    "image-gen": {"tools": ["present_artifacts"], "skills": []},
}

# 不需要补选的依赖键：
# - BASE_TOOL_NAMES：所有智能体默认可用
# - read_file/write_file/edit_file/execute/glob/grep/ls：文件系统中间件工具，默认可用
# - list_kbs/query_kb/get_mindmap/find_kb_document/open_kb_document/search_file：
#   0.8 由知识库侧提供（knowledge MCP / 插件），不是注册表工具——前提是智能体启用
#   knowledge-base 插件并选择知识库（见文档的「知识库前提」节）。
_BACKFILL_EXCLUDE = (
    set(BASE_TOOL_NAMES)
    | {
        "read_file",
        "write_file",
        "edit_file",
        "execute",
        "glob",
        "grep",
        "ls",
        "list_kbs",
        "query_kb",
        "get_mindmap",
        "find_kb_document",
        "open_kb_document",
        "search_file",
    }
)

REGISTERED_TOOL_NAMES = {tool.name for tool in get_all_tool_instances()}


def backfill_tools(current_tools: list[str], skills: list[str]) -> tuple[list[str], list[str]]:
    """返回 (建议补选的工具, 映射表里不存在于注册表的未知名字)。"""
    wanted: set[str] = set()
    unknown: set[str] = set()
    for skill in skills:
        for name in SKILL_TOOL_DEPENDENCIES.get(skill, {}).get("tools", []):
            if name in _BACKFILL_EXCLUDE:
                continue
            if name not in REGISTERED_TOOL_NAMES:
                unknown.add(name)
                continue
            wanted.add(name)
    missing = sorted(wanted - set(current_tools or []))
    return missing, sorted(unknown)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=os.getenv("DATABASE_URL"), help="PostgreSQL async 连接串")
    parser.add_argument("--apply", action="store_true", help="把缺失工具写回 config_json.tools（默认仅打印）")
    args = parser.parse_args()
    if not args.url:
        sys.exit("需要 --url 或 DATABASE_URL")

    engine = create_async_engine(args.url)
    async with engine.connect() as connection:
        rows = (
            await connection.execute(
                text(
                    "SELECT id, slug, name, config_json FROM agents ORDER BY id"
                )
            )
        ).mappings().all()

        pending = 0
        for row in rows:
            config = row["config_json"] or {}
            skills = [str(s).strip() for s in (config.get("skills") or []) if str(s).strip()]
            hit_skills = sorted(set(skills) & set(SKILL_TOOL_DEPENDENCIES))
            if not hit_skills:
                continue
            current_tools = [str(t).strip() for t in (config.get("tools") or []) if str(t).strip()]
            missing, unknown = backfill_tools(current_tools, hit_skills)
            status = "ok" if not missing else f"补选 {missing}"
            if unknown:
                status += f"（映射表未知工具 {unknown}，请人工核对）"
            print(f"[{row['slug']}] {row['name']}  技能={hit_skills}  → {status}")

            if missing and args.apply:
                merged = list(dict.fromkeys([*current_tools, *missing]))
                await connection.execute(
                    text("UPDATE agents SET config_json = jsonb_set(config_json, '{tools}', :tools) WHERE id = :id"),
                    {"tools": json.dumps(merged), "id": row["id"]},
                )
                pending += 1

        if args.apply:
            await connection.commit()
            print(f"已写回 {pending} 个智能体")
        else:
            print("dry-run 完成；确认无误后加 --apply 写回")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
