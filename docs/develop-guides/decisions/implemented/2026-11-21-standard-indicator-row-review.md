# 标准限值候选行级治理

状态：implemented
类型：feature
Owner：backend/package/pisuan/extensions/regulation_library/enrichment_service.py

## 问题

规范加工产生的 enrich 候选此前只能整单元核验或由机器结果直接进入查询；治理者无法确认单行、修正抽取值、丢弃误抽取行，也无法在多个抽取结果冲突时留下可追溯裁决。这会导致错误限值被写作链路消费，或者正确数据因为无法治理而停留在候选层。

## 决策

### 实现方案

`standard_indicators` 拥有行级运营状态：`review_state`、审计说明、丢弃者/时间、`conflict_state` 和冲突值投影。`enrichment_service.review_standard_indicator` 是唯一行级治理入口，动作白名单为 `confirm / modify / discard / resolve_conflict`；修改字段白名单覆盖污染物、口径、限值、单位、条件、类别和周期，文本规范 trim，限值必须是有限非负数。成功确认/修改会把行置为 reviewed 并写核验时间和操作者；discard 不物理删除行，只标记 discarded 并保留 `standard_indicator_reviews` 的 before/after 审计；conflict resolution 更新冲突状态并可同时修正值，discard open conflict 时同步关闭冲突。服务用当前状态矩阵拒绝 discarded/已核验重治理、open conflict confirm/modify 和非 conflict resolve；expert 行已在服务层整体挡出候选治理入口，前端也不会展示对应动作。治理快照投影 review/discarded 审计字段并派生 conflict/discarded 层。幂等重跑和单表重试只替换无人工裁决的普通候选；confirmed/modified/discarded/unresolved 行按抽取内容键保留，因此审计仍指向原始行。`query_indicators` 排除 discarded 与 unresolved conflict，避免写作消费；HTTP 路由保持管理员限制，前端 API 调用统一在 `regulationLibraryApi.reviewIndicator`，治理台弹窗只提交变更字段和审计说明，动作与结果文案来自集中字典。

## 替代方案

- 物理删除 discarded 行：会销毁证据，无法回答“为什么少了一行”以及谁在何时裁决。
- 重跑时直接删除全部 enrich 行：会把人工确认、修改和丢弃变成孤儿审计，也让同一抽取结果复活。
- 只写 chunk tags 或任务结果：状态与指标行分离，writer 查询和治理台会各自推导，产生口径漂移。
- 允许 expert 行走同一候选治理：expert 是 authority，不应被机器抽取治理动作降级或覆盖。

## 后果

治理动作可审计，错误候选不会自动进入 writer，冲突必须显式裁决后才能被消费。审计表会随治理历史增长，当前不提供自动归档；discard 是可查询的软删除，后续如需恢复必须引入显式恢复动作而不是复用普通候选确认。

## 验证

- `backend/test/integration/storage/test_standard_indicator_row_review.py` 用真实 PostgreSQL 覆盖 confirm、modify、discard 审计、冲突裁决和 expert 负向保护。
- `backend/test/integration/api/test_standard_governance_api.py` 红绿锁定 unresolved conflict/discarded 投影，并覆盖 review HTTP 正路径、expert 400 和未登录 401。
- `backend/test/integration/storage/test_regulation_extract_tables.py` 验证单表重试保留 discarded 行，不因同一抽取内容复活新候选。
- `web/test/unit/standardGovernanceWorkbench.test.js` 覆盖候选按钮、expert 保护、confirm payload、仅提交修改字段、discard 必填说明、API 错误保留弹窗且不 reload。
- 目标 ESLint、治理 focused tests、Web build 和后端 focused 66 tests 通过。
- 真实 Chrome 使用临时 `UI-ROW-REVIEW-SMOKE` 两行数据执行 confirm 与 conflict resolution；API 回读 confirmed/modified/resolved，治理页控制台/page errors 为 0。截图和 JSON 位于 gitignored `.tmp/standard-row-review-browser/`，属本地证据；决策保留上述可复查命令与最终数据库清零结论。
