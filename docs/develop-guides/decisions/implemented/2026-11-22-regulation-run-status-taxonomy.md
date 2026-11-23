# 标准规范加工状态统一枚举

状态：implemented
类型：feature
Owner：backend/package/pisuan/extensions/regulation_library/enrichment_service.py

## 问题

页面同时展示 `process_status` 和 `run_status`，两套枚举语义重叠且都不完整：`enriched` 只能说明存在加工产物，不能表达运行结果；后端运行态包含 `pending / running / success / failed / conflict / canceled`，重试又能写入 `partial`，但 API 汇总和前端字典缺少 `partial / canceled / queued`。同一份文档因此可能被显示为“已加工”，却掩盖“部分表格失败”的事实。

## 决策

### 实现方案

`regulation_enrich_runs.status` 直接使用用户可见的规范运行枚举：`queued / running / success / partial / failed / conflict / canceled`。运行创建即为 `queued`，任务绑定后仍是 `queued`，worker 首次进度汇报转为 `running`；终态 guard 从 `queued / running` 收敛。worker 完成时由 `regulation_extract_tables` 汇总直接解析终态：存在 conflict 为 `conflict`；存在失败且有成功为 `partial`；只有失败无成功为 `failed`；`skipped` 表示非结构化表，不单独造成 `partial`。文档列表的 `run_status` 在无运行时直接返回 `empty / indexed`。`/documents` 查询参数统一为 `status`，响应汇总统一为 `status_counts`。前端删除双层状态筛选，改用集中字典渲染同一枚举。

## 替代方案

- 在前端把 `pending` 映射成 `queued`、把 `success` 映射成 `partial`：会继续保留两套口径，API 消费者仍可能读到错误状态。
- 保留 `process_status` 作为用户状态：`enriched` 无法区分全部成功、部分失败、失败和冲突。
- 不迁移旧 `pending` 数据：新旧枚举会在同一表中共存，筛选和统计无法保证一致。

## 后果

页面、API 和数据库运行状态使用同一套枚举；`partial` 不再被成功吞掉，取消运行也会进入统计。旧的 durable task 表仍使用 `pending / cancelled` 等任务状态，这是 Tasker 自身生命周期，不与规范运行状态互换。旧数据中 `pending` 的规范运行会在 schema 初始化时直接迁移为 `queued`。

## 验证

- `backend/test/integration/storage/test_regulation_run_status_lifecycle.py` 覆盖 `queued -> running -> partial` 和表格汇总解析。
- `backend/test/integration/api/test_regulation_batch_api.py::test_document_list_uses_canonical_status_and_filters` 用真实 HTTP/PostgreSQL 验证 canonical counts、`queued / indexed` 投影和 `status` 过滤。
- worker、进度、终态 guard 和取消相关 focused tests 更新后通过。
- 前端 canonical 字典、单层筛选、真实页面徽标和 API `status_counts` 通过 Chromium 验证。
