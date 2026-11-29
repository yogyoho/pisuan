# 逐节写作候选卡与插槽表单

状态：implemented
类型：feature
Owner：backend/package/pisuan/agents/skills/buildin/template-recommender/SKILL.md

## 问题

环评报告以文字段落为主，逐节引导写作需要用户先选段落模板，再补齐模板插槽。旧流程把多个候选全文写入工作区 Markdown 并逐份呈现文件卡，用户要在文件与问题卡之间来回对照；补全卡虽一次携带最多 5 个插槽问题，交互弹窗仍按“上一题/下一题”分页，用户必须逐项翻页填写。两条路径都增加了选择与录入成本，且候选文件不是写作档案的当前事实 Owner。

## 决策

### 实现方案

`template-recommender/SKILL.md` 拥有候选呈现与补全节奏：卡2 不为候选模板或样例切片写文件，也不再调用 `present_artifacts`；候选直接进入 `ask_user_question` 选项。选项标题只放脱敏短标题，说明行放来源、结构特点、插槽数或约段落数以及脱敏原文预览。候选正文在用户选中后作为本节 `template_summary` 与成稿依据使用。

`HumanApprovalModal.vue` 拥有多问题交互形态：一次 `ask_user_question` 携带多个问题时，弹窗在单页可滚动表单中纵向渲染全部问题，选项、自由文本和逐项跳过共用同一次提交；单项问题保持现有问答形态。提交仍生成原有 `{question_id: answer}` 载荷，不改变后端恢复协议。

`ask_user_question` 的工具说明同步声明多问题单页表单和一次提交语义。技能版本升级为 `2026.11.15`，运行投影由内置技能同步产生。

## 替代方案

- 继续写候选 Markdown：保留全文对照，但增加文件审批、目录噪音和“文件卡 + 选择卡”双入口，用户仍要把卡面选择映射回文件。
- 在选项标题塞入全文：前端把标题作为短标签渲染，长文本破坏扫描和推荐高亮。
- 为补全卡新增表单协议字段：需要同时改工具 schema、前后端归一化和恢复载荷，只服务单一展示形态；多个问题直接单页渲染即可满足当前需求。

## 后果

用户在同一张选择卡里比较候选摘要，不再为候选文件付出写盘和审批成本；待补插槽在一张单页表单里一次填完，仍可逐项跳过。多问题弹窗高度受表单区域滚动约束，不遮挡对话输入区。

平台仍限制单卡最多 5 个问题；超过 5 个待补插槽仍拆成多张表单卡，这是现有协议边界。旧能力不存在：template-recommender 不再为候选模板或样例切片生成候选 Markdown 文件卡。重新引入条件：选项说明行无法承载选择所需信息，且有新的用户可见预览 Owner。

## 验证

- `docker compose exec -T web pnpm exec node --test test/unit/humanApprovalModal.test.js`：2 passed；覆盖两个自由文本问题同页显示、一次提交两项、逐项跳过只省略该项，以及单题推荐高亮和自行填写格式。
- `docker compose exec -T api uv run --no-sync --group test pytest test/unit/agents/skills/test_template_recommender_contract.py test/unit/agents/toolkits/buildin/test_ask_user_question.py test/unit/agents/test_builtin_discovery.py -q`：19 passed；技能契约守卫锁定候选不落盘、不恢复文件卡、同批插槽一次成表，工具说明包含单页表单语义。
- `docker compose exec -T api uv run --no-sync --group test pytest test/unit -m "not slow" -q`：exit 0。
- `docker compose exec -T web pnpm run test:unit`：exit 0。
- `docker compose exec -T web pnpm exec eslint src/components/HumanApprovalModal.vue test/unit/humanApprovalModal.test.js --max-warnings=0`：通过。
- `docker compose exec -T web pnpm run lint:check`：通过。
- `docker compose exec -T web pnpm run build`：通过（`8582 modules transformed`）。
- `docker compose restart api worker` 后 API 与 worker 均 healthy；内置技能共享源 `skill-sources/shared/template-recommender/SKILL.md` 与包源 MD5 同为 `6CDD7438B3C5D53FC3099B8D353F97DF`。用户投影在下次 Agent 运行前由 `sync_agent_context_skills` 刷新。
- `docker run --rm -v "${PWD}:/repo" -w /repo pisuan-localized-api:0.7.3 python -m unittest scripts.test_verify_engineering_contracts`：63 tests OK。
- Playwright 1.65.1 + 系统 Chrome 实测 `web/test/browser/humanApprovalPage.html`：桌面 1440×1000 下卡2 显示 4 个候选、3 条候选说明、推荐项高亮；补全场景显示 5 个插槽输入框并为单一可滚动表单，一次提交返回 5 个插槽值；390×844 下弹窗、表单均无横向溢出；admin 登录后 `/agent` 可达且控制台无错误。

## 未验证范围

真实 Agent Run 到卡2 的页面联调被当前运行栈已有的 `Cannot generate a JsonSchema for core_schema.CallableSchema` 运行清单错误阻断；本次页面验收使用真实 `HumanApprovalModal` 组件和真实 Chrome，未用 mock 替代 DOM 或交互。
