# Unified Standard Limit Governance Design

状态：implemented  
类型：architecture  
Owner：backend/package/pisuan/services/standard_governance_service.py

## 问题

环评域的 `references/standards_index.json` 与通用域加工写入的 PostgreSQL `standard_indicators` 使用不同物理 Owner。当前 `lookup_standard_indicator` 已经读取 DB 限值行，但标准注册、分级和核验锚点仍来自 references；页面层也分别处理两个来源。用户无法在一个领域无关契约里回答：这个标准在哪里注册、有哪些限值行、来源是什么、处于哪个人工核验层。

## 决策

第一阶段采用过渡桥：

1. `references/standards_index.json` 继续拥有标准注册、tier、写作门禁锚点和 seed 限值表。
2. PostgreSQL `standard_indicators` 继续拥有 enrich / expert / verified 状态的运营限值行。
3. 新增 governance service 按 `doc_code` 做规范化 join，输出统一快照：
   - `domain`：registry-linked 标记为 `eia`；DB-only 标记为 `general`。
   - `layer`：`expert -> authority`；discarded 优先；unresolved conflict 次之；`enrich + verified_at -> reviewed`；其余 enrich -> candidate。
   - `registry_status`：`registered` / `unregistered`。
   - `sources`：保留 reference file、PostgreSQL 表、expert/enrich provenance。
4. 新增 `GET /api/regulation-library/governance/standards` 查询端点；限值行的单元核验继续复用既有 regulation-library API。
5. 通用域新增 `/domain-factory/general/standard-governance` 管理员页面，用统一契约展示 summary、过滤器和可展开指标行。

Phase 0 不迁移 references 数据、不改变 writer 工具或 SKILL 消费契约。Phase 1A 新增 DB canonical registry：`standard_registry_batches / standard_registry_items / standard_registry_limit_tables`。`POST /api/regulation-library/governance/registry/import` 按 source checksum 幂等导入 references 投影；相同内容跳过，内容变化创建新批次并 upsert 当前行。canonical registry 是治理侧当前注册事实，writer 仍继续消费 references projection。Phase 2A 新增 `regulation_extract_tables` 和 worker 表格级 execution 持久化；加工详情展示每张表的成功/失败/跳过/冲突状态，`partial_summary` 汇总四类数量，failed/skipped 表格支持管理员重试。Phase 3 新增候选行级治理：确认、修改后核验、丢弃和冲突裁决写回 `standard_indicators`，审计进 `standard_indicator_reviews`；治理快照投影 discarded/conflict 层，动作受当前状态矩阵约束；幂等重跑保护 confirmed/modified/discarded/unresolved 行，丢弃保留原始行和审计；unresolved conflict 不进入 writer 查询，expert 行保持 authority 保护。

## 替代方案

- 立即把 references 全量迁入 DB 并删除文件：会破坏 writer 门禁和离线技能契约，风险大于第一阶段收益。
- 只在前端分别调用 EIA 与通用域 API 再拼数据：会把 join 规则扩散到浏览器，无法保证同一领域契约和权限边界。
- 让 writer 直读治理页面或 DB 表：违反模块边界；写作侧只应消费工具/API 契约或显式发布快照。

## 后果

用户能先在一个治理视图中看见两条通道的重叠与缺口。canonical registry、表格重试和候选行级治理已落地，标准限值行仍由 PostgreSQL 拥有；页面支持单元核验、候选确认/修改/丢弃与冲突裁决。writer snapshot 显式发布仍在后续阶段。代价是 references registry 与 DB canonical registry 仍是两个物理 Owner；页面必须明确展示来源和批次，避免误读为已完成物理合并。

## 验证

| 验收主张 | 失败面 | 语义 Owner | 直接证据 / 命令 | 负向案例 | 当前结果 |
|---|---|---|---|---|---|
| Registry 与 DB 行按 doc_code join | 服务 join | `standard_governance_service.get_standard_governance_snapshot` | focused unit test | 错码/未注册 DB 行不得挂到 registry 标准 | Passed |
| canonical registry checksum 幂等导入 | canonical import | `standard_registry_service.import_reference_registry` | real PostgreSQL integration | 同 checksum 不得新建 batch；重复归一码导入前失败 | Passed |
| layer 派生遵循五值契约 | 服务派生 | `standard_governance_service._layer_of` | focused unit test | expert、discarded、unresolved conflict、已核验和裸候选不得互相伪装 | Passed |
| 治理快照只读且管理员受限 | HTTP router | `backend/package/pisuan/extensions/regulation_library/router.py` | real HTTP integration | 未登录请求必须 401 | Passed |
| 候选行级治理可审计且 expert 受保护 | review service | `enrichment_service.review_standard_indicator` | real PostgreSQL/HTTP integration + focused DOM tests | expert、discarded、已核验和非法冲突迁移必须拒绝；discard 必须保留审计 | Passed |
| 重跑不抹掉人工裁决 | enrichment/retry replacement | `enrichment_service._load_protected_enrich_rows` | real PostgreSQL retry integration | 同一抽取行重跑后 discarded/audited 行不得删除或复活 | Passed |
| unresolved conflict 不进入消费查询 | `query_indicators` | `enrichment_service.query_indicators` | focused unit/integration | unresolved conflict 必须被排除 | Passed |
| 通用域页面可展示两源数据 | Vue route/view | `web/src/views/StandardGovernanceView.vue` | focused API test + real Chrome | API 错误不得伪装空态 | Passed |

后续真实用户验收仍需由标准治理专家确认：registry/DB 标记、层级文案和过滤结果是否符合治理操作习惯。
