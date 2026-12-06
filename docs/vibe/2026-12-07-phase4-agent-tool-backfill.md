# Phase 4/6 数据步骤：存量智能体补选工具（方案 T 配套）

背景：迁移采用方案 T（用户裁决 2026-12-05）后，技能不再通过 frontmatter
`tool_dependencies` 自动拉起工具——0.7 线选了技能的存量智能体，在新栈需要把对应的
工具显式加入智能体配置的 `tools`。本文是 Phase 4（新栈部署）/ Phase 6（数据去向）
执行时的操作指南。

## 技能 → 需要补选的注册表工具

| 技能 | 需要补选 | 说明 |
|---|---|---|
| coal-eia-writer | `present_artifacts` | `ask_user_question` 在 BASE 默认可用；`list_kbs`/`query_kb` 走知识库（见下） |
| coal-eia-chapter-writer | `present_artifacts` + 补选技能 `coal-eia-writer` | 同上 |
| coal-eia-reviewer | `present_artifacts` | |
| compliance-checker | `get_chapter_outline`、`list_report_types`、`list_chapter_keys`、`present_artifacts` | `read_file` 是文件中间件工具默认可用 |
| slot-filler | `get_templates`、`list_report_types` | 补选技能 `template-recommender` |
| template-recommender | `get_templates`、`list_report_types`、`list_leaf_sections` | `get_mindmap`/`list_kbs`/`query_kb` 走知识库；`read_file`/`write_file`/`edit_file`/`execute` 是文件中间件工具默认可用 |
| deep-research（上游版） | 视需要 `web_search` | 上游版无依赖键，但联网检索需注册表工具 `web_search` |
| image-gen（上游版） | 无 | 生成脚本内置，展示走 chat-widgets |
| html-preview | 无 | 纯输出约定 |
| knowledge-base | 不适用 | 上游 0.8 已插件化，启用 `knowledge-base` 插件即可 |

补充说明：
- `ask_user_question`/`mark_for_improvement` 在 `BASE_TOOL_NAMES`，所有智能体默认可用。
- `read_file`/`write_file`/`edit_file`/`execute`/`glob`/`grep`/`ls` 是文件系统中间件
  工具（deepagents allowlist），所有智能体默认可用。
- `list_kbs`/`query_kb`/`get_mindmap` 等知识库工具由 knowledge MCP 提供：智能体需
  启用 `knowledge-base` 插件并在「知识库」里选择库（`knowledges`）。
- `present_artifacts`/`web_search`/领域工具（`get_templates` 等 15 个）在注册表中，
  **必须**显式进入智能体配置的 `tools`。

## 扫描与补选操作

迁移分支自带脚本 `backend/scripts/backfill_agent_tools.py`（Phase 4 部署后、在
backend 目录对新栈库执行）：

```bash
# dry-run：列出选了迁移技能的智能体与建议补选的工具（不写库）
python scripts/backfill_agent_tools.py --url "$DATABASE_URL"

# 确认无误后写回（合并去重，已有工具不动）
python scripts/backfill_agent_tools.py --url "$DATABASE_URL" --apply
```

映射逻辑内置于脚本（`SKILL_TOOL_DEPENDENCIES`，即 A1 迁入时删除的依赖键），
排除项与上表一致；`--apply` 用 `jsonb_set` 合并写回，幂等（已有工具不重复）。

## 知识库前提

compliance-checker / slot-filler / template-recommender / coal-eia-* 依赖知识库侧工具。
0.8 的知识库能力经 knowledge MCP（`knowledge-base` 插件）提供：智能体需启用该插件
并在 `knowledges` 选择库，否则知识库工具不可用（与 0.7 的 `list_kbs` 依赖等价）。

## 验证

| 验收主张 | 证据 |
|---|---|
| 映射逻辑正确（已有工具不重复、未知名字报人工核对） | 容器内单元验证（2026-12-07） |
| dry-run / --apply 全流程 | 一次性 PG 种子两行智能体实跑：缺 3 工具的智能体补齐、已齐的保持不变 |
