# 标准限值治理过渡桥

状态：implemented
类型：architecture
Owner：backend/package/pisuan/services/standard_governance_service.py

## 问题

环评域 `references/standards_index.json` 与通用域规范加工写入的 PostgreSQL `standard_indicators` 使用不同物理 Owner。写作工具已经可以直接查 DB 限值行，但治理者没有领域无关视图确认：一个标准在哪里注册、有哪些 DB 行、来源是什么、处于 candidate/reviewed/authority 哪一层。

## 决策

### 实现方案

新增 governance service 和 `/api/regulation-library/governance/standards`。`standards_index.json` 继续拥有标准注册、tier、写作锚点与 seed 限值表；`standard_indicators` 继续拥有 enrich / expert / verified 运营行。服务按去空白大写后的 `doc_code` 归并两个来源，输出统一 `domain`、`registry_status`、`layer` 和 provenance：registry-linked 标记 `eia/registered`，DB-only 标记 `general/unregistered`；`expert -> authority`，verified enrich -> `reviewed`，未核验 enrich -> `candidate`。API 在服务器内过滤 domain、source、layer 和关键词，过滤 source/layer 时同时裁剪返回的行，保证 summary 与 rows 一致。通用域新增管理员页 `/domain-factory/general/standard-governance`，采用主从治理台布局，展示来源 Owner、summary，并按条款/表号组织指标行；单元核验复用既有 regulation-library API。

## 替代方案

- 立即将 references 全量迁入 DB 并删除文件：会先破坏 writer 门禁和离线技能契约。
- 前端分别调用 EIA 与通用域 API 后拼数据：把 join 规则扩散到浏览器，且无法在服务器统一做权限、过滤和 summary。
- 让 writer 直读治理页面或治理 DB 表：违反模块边界；写作侧只消费工具/API 契约或显式发布快照。

## 后果

治理者可以先看见两条通道的重叠与缺口，后续 canonical registry、导入批次、写入治理和 writer snapshot 发布可基于同一契约演进。代价是 Phase 0 仍有两个物理 Owner；UI 必须持续展示 reference_file 与 postgres 来源，避免误读为已完成物理合并。DB-only 标准在 Phase 0 属于治理缺口信号，不是可自动发布的注册标准。

## 验证

- `backend/test/unit/services/test_standard_governance_service.py` 覆盖 registry/DB join、code 归一化、domain 推导、layer 派生与排序、数值归一化以及 domain/source/layer/keyword 过滤。
- `backend/test/integration/api/test_standard_governance_api.py` 用真实 HTTP 和 PostgreSQL 验证 contracts/summary、layer 行级过滤和未登录 401。
- `web/test/unit/standardGovernanceApi.test.js` 验证 API Owner 与查询参数编码。
- 目标 ESLint 与 Vite build 通过。
- 真实 Chrome 验证登录后的 `/domain-factory/general/standard-governance`：registry 62 条、PostgreSQL 667 行、展开指标、authority/candidate 过滤和暗色模式；console/page errors 为 0，证据见 `.tmp/standard-governance-browser-verification/verification.json` 与同目录截图。
