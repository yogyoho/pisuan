# 模板候选详情展开

状态：implemented
类型：feature
Owner：web/src/components/HumanApprovalModal.vue

## 问题

模板选择卡把来源、结构、插槽数和原文预览压缩成一行后，用户只能看到很短的摘要；候选之间的结构差异、关键插槽、完整模板和适用条件无法在同一张卡上比较。直接展示长文本会把整张卡撑得过高，继续写候选 Markdown 又违反候选进入选择卡的目标。

## 决策

### 实现方案

沿用 `ask_user_question` 选项现有的 `description` 字符串，不新增协议字段。`template-recommender/SKILL.md` 约定前 3 行为固定摘要（来源/插槽、结构、预览），空行后写“详情：”，其中包含完整模板、中文插槽清单、适用场景和与当前节的匹配点。

`HumanApprovalModal.vue` 默认将 `description` 限制为 3 行；内容超过摘要长度时显示“展开详情”，展开后保留换行并在限定高度内滚动。展开按钮阻止点击冒泡，避免误选单选/多选选项；按钮获得焦点时选项行不显示类似选中态的焦点边框。`AskUserQuestionTool.vue` 的历史提问卡对长说明保留换行和限高滚动。

## 替代方案

- 只增加多行摘要：改动更小，但用户仍看不到完整模板和完整插槽清单。
- 新增 `details` 字段：语义更干净，但需要同步改前后端归一化、弹窗、历史卡和恢复载荷，成本高于当前收益。
- 新建候选对比抽屉：交互更丰富，但引入新组件和移动端布局，不适合当前 2–4 个候选的规模。

## 后果

候选默认保持可扫描的三行摘要，需要比较时可在原位展开完整模板、插槽清单、适用条件和匹配原因。展开状态属于纯 UI 状态，不进入提交载荷，不改变后端恢复协议。详情过长时展开区域内部滚动，避免整张选择卡无限增高。

## 验证

- `docker compose exec -T web pnpm exec node --test test/unit/humanApprovalModal.test.js`：2 passed；覆盖展开/收起、展开不改变单选状态。
- `docker compose exec -T api uv run --no-sync --group test pytest test/unit/agents/skills/test_template_recommender_contract.py test/unit/agents/toolkits/buildin/test_ask_user_question.py -q`：6 passed。
- Playwright 1.65.1 + 系统 Chrome 实测 `web/test/browser/humanApprovalPage.html?scenario=cards`：默认摘要 3 行、4 个候选均显示展开入口、展开后出现完整模板/插槽清单/适用/匹配，点击展开或收起均不会选中模板，选项行不出现选中态焦点边框。
- 同一页面 390×844 视口下展开详情无横向溢出；补全场景 5 个插槽仍在单页表单中一次提交。
- `docker compose exec -T web pnpm run test:unit`：exit 0。
- `docker compose exec -T web pnpm run lint:check`：通过。
- `docker compose exec -T web pnpm run build`：通过（`8583 modules transformed`）。
- `docker compose restart api worker` 后 API 与 worker 均 healthy；内置技能共享源与包源 MD5 同为 `F4ED25687B02BA00BCC84A6EF96A6ED3`。

## 未验证范围

真实 Agent Run 到卡2 的页面对话仍被运行栈已有的 `Cannot generate a JsonSchema for core_schema.CallableSchema` 错误阻断；页面验收使用真实 `HumanApprovalModal` 组件和真实 Chrome。技能契约与工具载荷由单测覆盖，真实模型是否稳定生成“三段摘要 + 详情”格式仍待运行环境恢复后复验。
