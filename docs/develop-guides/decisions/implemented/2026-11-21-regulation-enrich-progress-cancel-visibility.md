# 规范加工终态、进度与取消可见性

状态：implemented
类型：feature
Owner：backend/package/pisuan/services/task_service.py

## 问题

规范加工 worker 曾只更新 durable task 的本地进度；run 终态缺少阶段和完成度，drawer 也无法把一个终态定位到完整 task ID。`Tasker.cancel_task` 对 pending 任务复用 failure hook，导致用户取消被运行层记录为 `failed`。

## 决策

### 实现方案

`TaskDefinition` 增加独立的 `cancel_function` 和 `TaskHookOutcome`。v0 任务继续经过 `get_failure_task_definition` 兼容入口解析；v1 pending、pre-claim、success-race 和 running cancellation 均优先使用 dedicated cancel hook，业务失败继续走 failure hook，取消语义不依赖错误文案。success/cancel/failure hook 只在 `finish_owned` 的 owning transaction 内执行一次，并返回受 Literal 约束的 `success/failed/cancelled` 结构化终态。每个 hook 必须自身保证原子性；hook 异常前的 DB/外部副作用由 hook 负责，`finish_owned` 继续提交 Task 的可观察终态（默认 failed）。hook 异常由 repository 记录并把 Task 收敛为 failed，外层不再重新调用 failure hook。repository 在投影前校验 outcome，非法状态显式失败。regulation hook 只在 Tasker 传入的 owning session 内执行：run pending 时收敛 `canceled / canceled / 100%`；run 已 success 时 Task/run 一致 success；run failed 或 conflict 时 durable task 对齐为 failed。Worker 通过 best-effort service 方法在富化前后写 run `5%` 和 `90%`，并传入 `expected_task_id=context.task_id`；该方法只传播 `CancelledError`，普通写库失败记录日志后继续。progress 与 finish ownership guard fail-closed：attached run 必须传入匹配 `expected_task_id`；unattached legacy run 只有 `expected_task_id=NULL` 才允许。success 终态按 `result.tables` 更新 processed/total。HTTP API 路径由 `web/src/apis/regulation-library.js` 拥有，extension 只做兼容 re-export；drawer 每行由 focused row component 承载完整 task ID、复制动作和 run `stage / progress`。

## 替代方案

- 继续把 `"任务已取消"` 传入 failure hook：实现最少，但把取消和业务失败混在同一语义入口，文案或错误变化都会导致错误终态。
- 只依赖 durable task 的 progress 字段：避免一次 run 写库，但 API 和页面无法证明 run 自身阶段，worker 崩溃后的 run 恢复信息也不完整。
- 让页面从相邻 run 或文件 ID推测 task：避免 API 变更，但违反 Run/task 绑定边界，重跑同文件时无法唯一定位任务。
- 在测试中读取 SFC 源码正则：不增加运行时结构，但无法证明点击、clipboard 和真实 DOM 渲染。

## 后果

用户取消、失败、冲突和成功在 PostgreSQL 中有不同且可观察的终态；run 进度是可恢复的观察状态，而终态一致性仍由 guarded finish 收敛。progress 写库故障不会把成功伪装成失败，也不会吞掉取消。UI 每个任务可以用完整 ID 精确复制和核对。代价是任务注册表多一类 hook，drawer 行多一个组件和剪贴板依赖路径。

## 验证

- `backend/test/unit/extensions/test_regulation_enrich_worker.py` 覆盖 run progress 前后推进、CancelledError 原样传播、终态收敛和 explicit cancel hook 注册。
- `backend/test/integration/storage/test_regulation_enrich_run_task_fields.py` 在真实 PostgreSQL 覆盖终态元数据、expected-task mismatch 与 attached-no-guard 的 progress/finish 拒绝、legacy unattached 允许，以及 success-wins-cancel 竞态。
- 同一真实 PostgreSQL oracle 另覆盖 proposed failed + run failed、proposed conflict + run conflict、success 仍优先三个竞态窗口。
- `backend/test/unit/services/test_task_hook_contract.py` 与 `backend/test/integration/storage/test_task_hook_single_execution.py` 覆盖 valid/invalid outcome、hook 异常只执行一次以及 Task 收敛 failed。
- `backend/test/integration/api/test_regulation_batch_api.py::test_batch_job_cancel_converges_task_and_run` 覆盖真实 HTTP cancel 后 task 和 run 均为 canceled。
- `web/test/unit/regulationLibraryJobsUi.test.js` 在 happy-dom 中挂载 row component，覆盖完整 ID、run progress、复制成功和复制失败提示。
- 交付前另录真实 Chrome 成功链路、PostgreSQL 查询和 `task_started_at=null` 的真实 pending cancel 结果；证据见 `docs/vibe/2026-11-20-regulation-library-processing-browser-verification.md`、同目录 `database-evidence.json`、`real-cancel-database-evidence.json` 和 `06-real-cancel-terminal.png`。
