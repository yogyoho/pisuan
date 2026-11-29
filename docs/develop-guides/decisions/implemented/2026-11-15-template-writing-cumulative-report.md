# 逐节草稿派生连续全文稿

状态：implemented
类型：feature
Owner：backend/package/pisuan/agents/skills/buildin/template-recommender/SKILL.md

## 问题

逐节引导写作已经把填槽后的草稿持久化到 `sections/<节号>.md`，但写作档案没有一册连续 Markdown。用户逐节写作时只能在单节文件与对话消息之间确认内容，无法在报告章节顺序中查看不断累积的全文。

## 决策

### 实现方案

写作档案保留三类职责：`progress.json` 继续拥有状态、模板来源、插槽值和草稿引用；`sections/<节号>.md` 继续拥有单节内容；新增 `报告全文.md` 承载连续阅读与交付视图。技能在生成、修订或确认节稿后，依据进度档案按目标章节顺序重建全文稿；只纳入有草稿的 pending 或 confirmed 节。全文稿是派生结果，不作为追加日志保存历史版本。开局恢复时发现全文稿缺失或过期，先重建再继续。

## 替代方案

- 只维护 `sections/`：单节回溯清晰，但不满足连续全文查看需求。
- 只维护 `报告全文.md`：档案更少，但单节修订需要在长文中定位替换，状态与内容边界也更容易混在一起。
- 按实际写作顺序追加全文：实现更直接，但用户跳节或返工时章节顺序错乱，修订还会留下重复段落。

## 后果

用户在每个节稿生成后都能得到按报告章节组织的累积 Markdown。单节内容仍可独立修订，确认状态仍由进度档案裁决；代价是每次节稿变化增加一次全文重建，待确认草稿会出现在全文稿中并在界面上保持 pending 语义。

## 验证

- `docker compose exec -T api uv run --no-sync --group test pytest test/unit/agents/skills/test_template_recommender_contract.py -q`：新增全文稿契约先在旧技能文本上失败，实现后 3 passed。
- `docker compose exec -T api uv run --no-sync --group test pytest test/unit/agents/skills/test_template_recommender_contract.py test/unit/agents/skills/test_skill_runtime.py test/unit/agents/skills/test_chapter_skill_assets_sync.py test/unit/agents/toolkits/buildin/test_ask_user_question.py -q`：29 passed，1 skipped。
- `docker run --rm --mount "type=bind,src=C:\workspace\pisuan-localized,dst=/repo" -w /repo pisuan-localized-api:0.7.3 python -m unittest scripts.test_verify_engineering_contracts`：63 tests OK。
- `corepack pnpm run build`（`docs/`）：build complete；该命令验证文档与链接构建，不证明 Agent 真实执行。
- 重启 `api` 与 `worker` 后，`/api/system/health` 返回 ok，`/api/system/ready` 返回 ready 且内置技能检查 ok；包源与运行投影 `SKILL.md` 的 MD5 均为 `F5AFB292B2AFB02447F698237B77B0FA`。
- 后端 `test/unit -m "not slow"` 当前存在 5 个与本改动无关的既有失败；本改动不以其作为通过证据。
