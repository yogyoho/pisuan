# 标准注册表 canonical 导入

状态：implemented
类型：architecture
Owner：backend/package/pisuan/services/standard_registry_service.py

## 问题

过渡桥仍从 `references/standards_index.json` 派生标准注册，导致治理侧没有 DB 当前注册事实，也无法支撑后续来源治理、冲突裁决和显式 writer snapshot 发布。

## 决策

### 实现方案

新增 `standard_registry_batches / standard_registry_items / standard_registry_limit_tables`。`POST /api/regulation-library/governance/registry/import` 只导入 `references/standards_index.json` 投影：整文件 SHA-256 相同则跳过；内容变化创建新 batch，并在事务内按 `doc_code` / `table_key` upsert canonical 当前行。表结构保存 source batch、path、checksum 和 seed rows。`desc` 在 DB 层命名为 `description` 以避开保留字。治理快照展示 canonical 状态、batch checksum 和逐标准缺口；writer 仍继续读取 references projection。

## 替代方案

- 继续让治理页面每次读 JSON：可以显示，但无法承载后续 DB 写治理、审计和跨域标准。
- 每次 JSON 变化重建全表：可追溯性弱，且会丢失“当前行来自哪个批次”的稳定证明。
- 导入时改写 references 文件：会违反 projection 只读边界，并让治理写路径直接影响 writer。

## 后果

canonical registry 成为治理侧当前标准注册事实；writer 的门禁与标准枚举仍以 references projection 为准。相同文件幂等，内容变化有新批次与 checksum。后续需要处理 DB canonical 与 writer projection 的漂移监控、显式发布和回滚。`standard_indicators` 限值行仍由加工/专家维护，本导入不修改它们。

## 验证

- `backend/test/integration/services/test_standard_registry_import.py` 在真实 PostgreSQL 覆盖首次导入、重复 checksum 幂等、内容变化新批次与当前行更新、重复归一码导入前失败。
- `backend/test/integration/api/test_standard_governance_api.py` 用真实 HTTP 覆盖管理员导入、二次调用相同 batch、治理快照 canonical 状态和未登录 401。
- `backend/test/unit/services/test_standard_governance_service.py` 覆盖快照 canonical contract、registered/missing 状态和与 reference/indicator 行的归并。
