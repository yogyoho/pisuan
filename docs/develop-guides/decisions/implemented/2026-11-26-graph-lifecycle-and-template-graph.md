# 图谱生命周期清理、删除级联与模板图谱只读视图

状态：implemented
类型：feature
Owner：backend/package/pisuan/services/graph_builder.py

## 问题

领域工厂图谱的写入路径按步骤独立提交，重入库和删除任务只覆盖部分派生关系，导致同一文档的旧结构、旧归属和旧引用统计残留：

- 重入库只删除 `CONTAINS_CHAPTER` / `CONTRIBUTES_TO`，`HAS_SECTION`、`COMPOSED_OF`、`HAS_CHILD`、`NEXT_SECTION` 只做 `MERGE`，旧 Section 和旧模板不会消失。
- `Document.document_key` 在匹配分支只做 `COALESCE(d.document_key, ...)`，编辑后内容哈希不会更新。
- `LegalReference.frequency` 每次匹配自增，重复引用同一法规会翻倍；文档级引用来源没有显式关系。
- `delete_task` 只删除本地文件和 PostgreSQL task 行，Neo4j 文档图、知识库文件副本、`knowledge_chunks`、Milvus 向量和 RAG 图继续存在。真实库中存在已无对应 task 的 `domain_factory` 文件副本（952 个 chunk、314 个 `graph_indexed` chunk），证明旧删除路径会留下可检索孤儿。
- 换知识库或归属重入库时，旧归属的模板、章节和空 `DomainOutline` 可能残留。
- 现有前端只能逐章查看大纲，缺少一个只读视图同时呈现 `DomainOutline → ChapterTemplate → ParagraphRole → ParagraphTemplate → Slot / LegalReference`，并把 std 种子与语料归属分开。

## 决策

### 实现方案

图谱生命周期的事实 Owner 是 `GraphBuilder`；删除级联的事实 Owner 是 `DomainFactoryService`；只读投影的事实 Owner 是 `GraphQueryService`。

写入侧在 `GraphBuilder` 中建立文档级生命周期边界：

- 重入库在构建新结构前按 `Document -[:HAS_SECTION]-> Section` 收集旧 Section 及其模板、Slot、TableSchema、FormulaTemplate、ProcessFlow、ProcessStep；删除 Section 后只清理失去全部 `COMPOSED_OF` 来源的共享节点，避免误删其他文档仍在使用的模板。
- `Document.document_key` 以本次构建值为先，旧值只在本次缺省时保留。
- `LegalReference` 增加 `Document -[:CITES_REF]-> LegalReference` 文档级来源边；`frequency` 按 distinct 文档重算，不再按 `MERGE` 次数自增。旧图通过 `Document -[:HAS_SECTION]-> Section -[:COMPOSED_OF]-> ParagraphTemplate -[:CITES]-> LegalReference` 幂等回填来源边。
- `DomainOutline` / `ChapterTemplate` / `ParagraphRole` 在骨架步骤结束时按旧章节集合清理不再被任何文档包含的非 std 章节和失去实现的角色，并重算受影响 outline 的 `source_count`、`frequency`、`rigidity`；没有来源、贡献和章节的 outline 删除。

删除侧由 `DomainFactoryService.delete_task` 执行严格前置清理：

- `PARSING`、`EXTRACTING`、`GENERALIZING`、`INGESTING` 状态拒绝删除，路由把 `ValueError` 映射为 409；前端对同一组状态禁用删除按钮。
- 按当前 `knowledge_base_id` 计算首次入库的 `df_<hash(task_id|kb_id)>` 和再入库的 `df_ri_<hash(task_id|kb_id)>`，调用 `kb_manager.delete_file` 删除知识库文件元数据、PostgreSQL `knowledge_chunks`、Milvus 向量，以及存在 `graph_indexed` 时的 RAG 图。
- 随后调用 `GraphBuilder.delete_document_graph` 删除 Neo4j 文档图并重算骨架与法规频率。
- 知识库或图谱清理失败时保留 PostgreSQL task 行并抛出错误，用户可重试；两步都成功后删除 task 行，最后删除本地源文件。
- 知识库已不存在时跳过知识库清理，继续图谱和 task 删除。

读取侧新增 `GET /api/domain-factory/template-graph`：

- `GraphQueryService.get_template_graph` 按 `scope=std|corpus|all`、`attribution`、`kb_id`、`max_nodes` 返回 `nodes` / `edges` / `truncated` / `stats` / `available_scopes`。
- `scope=std` 只返回标准种子章节层级，不展开语料角色和模板；`scope=corpus` 只返回非 std 章节及其角色、模板、Slot、EntitySchema、LegalReference 和来源文档；`scope=all` 两者同时返回。
- 章节投影增加 `HAS_CHILD` 边保留层级，`DomainOutline` 增加 `is_std` 标记；节点携带 `type` 和只读 `properties`，边使用 `source_id` / `target_id`，复用 `GraphCanvas.vue`。
- 前端在「大纲模板」页增加「结构编辑 / 图谱视图」两个 Tab；图谱页只读，节点点击打开抽屉，章节节点可深链回结构编辑。编辑入口仍只有现有大纲表单，不建立第二编辑面。
- 图谱路由使用 `get_admin_user`，与 admin-only 页面一致；前端守卫只提供体验约束，后端依赖执行最终授权。

## 替代方案

- 引入 OGM 或 GDS：当前构建是批量 `UNWIND` / `MERGE` / 聚合重算，OGM 会破坏幂等、事务边界和性能；GDS 需要先修正数据口径，当前没有明确的消歧或推荐需求。
- 重入库时清空整个 domain/report_type 子图再重建：会删除其他文档的共享模板和 std 种子，代价高于按文档边界清理。
- 只在前端用现有逐章接口拼图：需要多次跨章查询且无法表达 `Document` 来源、`truncated` 和统一上限，读路径会继续分散。
- 复用 `KnowledgeGraphSection.vue`：它服务 RAG 实体图，节点语义、过滤和空态文案都不同，直接复用会混淆两类图谱。
- 删除任务先删 PostgreSQL task 行，再 best-effort 清理向量和图谱：实现更小，但清理失败后没有 task 行可供重试，会留下可检索孤儿。
- 增加 `DELETING` 状态或清理队列实现跨存储最终一致：需要新的状态、worker 和 UI 语义；当前严格前置清理已覆盖正常路径和可重试失败，先保留更小的实现。

## 后果

- 删除成功时，当前知识库的向量分片、RAG 图、知识库文件元数据、Neo4j 文档图和 PostgreSQL task 行按顺序删除；跨存储删除的组合行为由组件契约和调用顺序测试支撑，真实 Milvus / RAG 图的端到端清理尚未执行。
- 执行中守卫在读取状态后判断，不持有跨存储锁；同一任务在守卫通过后并发入库的窗口仍存在。该窗口依赖前端禁用和任务状态流转约束，后续需要跨存储删除占位时另立决策。
- 删除过程中任一步失败会保留 task 行，用户可重试；重试对已完成的步骤幂等。
- 知识库清理成功后 PostgreSQL 删除失败时，task 行保留但派生数据已删除；重试会跳过已完成步骤并收敛到删除完成。
- Neo4j 不可用会阻止删除并返回 500；这是严格一致性的代价，换取不留下无 task 可追踪的孤儿图。
- 只清理当前 `knowledge_base_id` 的副本；换库重入库留下的旧库副本不在当前 task 行中，仍需在旧库界面单独删除。MinIO 原文件和 Markdown 不在单文件删除路径中清理。存量孤儿向量需要一次性治理，不在本次自动修复。
- 图谱仍是派生投影，构建按步骤独立提交；下一次重入库会重新清理并重建，业务终态仍由 PostgreSQL 拥有。
- 清理共享模板依赖 `COMPOSED_OF` 来源计数；若其他文档的 Section 边缺失，可能误删本应共享的模板。测试覆盖跨文档共享模板。
- `LegalReference` 仍是 domain 级共享节点，`frequency` 是全局 distinct 文档数，不按 attribution 拆分；未来需要按知识库隔离法规统计时另立决策并迁移 `ref_id` 身份。
- 模板图谱默认 `max_nodes=300`，超出时返回 `truncated=true`；页面显式提示，不能用截断结果冒充完整图谱。`available_scopes` 最多返回 20 个组合，超出部分不在下拉中显示。
- 深链回结构编辑仍以 `canonical_chapter_key||level` 定位，同名 std 与语料章节可能命中 std 优先的现有读路径；首版在图谱抽屉中同时展示节点 id 和归属，后续需要精确深链时再扩展按 section_key 读取。

## 验证

| 验收主张 | 失败面 | 语义 Owner | 直接证据 / 命令 | 负向案例 | 结果 |
|---|---|---|---|---|---|
| 重入库删除旧 Section、旧层级边和失去来源的旧模板 | 旧结构残留导致模板推荐命中已删除章节 | `backend/package/pisuan/services/graph_builder.py` | 真实 Neo4j 测试：同 doc_id 两次不同结构构建后断言旧 Section/模板/`HAS_CHILD` 不存在 | 只构建一次或复用相同结构时不得误删共享模板 | 5 passed |
| 编辑后 `Document.document_key` 跟随本次内容 | 文档身份停留在首次入库内容 | `backend/package/pisuan/services/graph_builder.py` | 真实 Neo4j 测试：两次不同内容构建后断言 key 变化 | 相同内容重复构建 key 保持稳定 | 5 passed |
| 同一法规被多文档引用时 frequency 等于 distinct 文档数 | 重复入库使 frequency 翻倍 | `backend/package/pisuan/services/graph_builder.py` | 真实 Neo4j 测试：两文档同引用后重入库其一，frequency 仍为 2；删除其一后为 1 | 单文档重复引用同一法规不得增加 frequency | 6 passed + 5 passed |
| 删除任务按当前知识库副本、图谱、PostgreSQL 顺序清理 | 删除后仍能检索到已删除文档或留下孤儿图 | `backend/package/pisuan/services/domain_factory_service.py` | `test_domain_factory_delete_task.py` 断言知识库副本、图谱、PostgreSQL 的调用顺序与失败保留；各存储删除语义由对应组件测试拥有 | 知识库或图谱清理失败时不得删除 task 行；不存在的图谱文档保持 no-op | 11 passed |
| 运行中任务拒绝删除并返回 409 | 删除与解析/泛化/入库并发，派生数据在删除后继续写入 | `backend/server/routers/domain_factory_router.py` | 真实 HTTP integration `test_domain_factory_delete_task_api.py`：真实 PostgreSQL 执行中 task 删除返回 409 且行保留；unit 覆盖四个运行状态拒绝清理 | `PARSING`、`EXTRACTING`、`GENERALIZING`、`INGESTING` 均不得进入清理 | 1 integration passed + 4 unit cases passed |
| 换归属重入库清理旧 attribution/kb 节点 | 旧归属模板和空 outline 残留 | `backend/package/pisuan/services/graph_builder.py` | 真实 Neo4j 测试：同 doc_id 换 kb_id/project 后断言旧 outline 和旧章节不存在 | 其他归属文档的共享模板不得被删除 | 5 passed |
| 删除文档图时 std 章节角色不被语料角色清理误删 | 标准种子角色在删除语料文档后消失 | `backend/package/pisuan/services/graph_builder.py` | 真实 Neo4j 测试：std 章节角色无 `REALIZED_BY`，删除语料文档后角色仍存在 | std 节点必须由种子体系拥有，不参与语料清理 | 6 passed |
| 模板图谱按 std/corpus 明确分区并返回上限截断标记 | 页面把 std 种子和语料产物混成同一口径 | `backend/package/pisuan/services/graph_query_service.py` | 真实 Neo4j 测试：`scope=std` 只含 std 章节；`scope=corpus` 排除 std 且 `max_nodes` 生效；attribution 与 kb_id 同时存在时按 AND 过滤 | 未知 scope 必须显式报错，不得静默回退 | 7 passed + 22 passed |
| 模板图谱路由只允许 admin，并把非法 scope 映射为 400 | 非 admin 读取语料图谱，或 500 暴露内部错误 | `backend/server/routers/domain_factory_router.py` | 真实 HTTP integration：未认证和普通用户被拒、admin `scope=std` 返回投影、未知 scope 返回 400；unit 断言参数装配与 `current_user` 依赖为 `get_admin_user` | 非 admin 不得通过路由读取；非法 scope 不得静默回退 | 2 integration passed + 3 unit passed |
| 图谱视图只读且可深链回结构编辑 | 出现第二编辑面或前端伪造最终事实 | `web/src/components/domain-factory/TemplateGraphSection.vue` | 真实页面验证：默认 corpus、std、all、归属切换、节点抽屉、深链回结构编辑；`eslint` 与 `vite build` 通过 | 图谱页不得提供保存/删除写操作 | 页面验证通过 |

补充验证：

- 后端相关 unit 合计 61 passed：删除级联 11、删除路由 1、图谱生命周期 6、模板图谱查询 7、模板图谱路由 3、身份聚合 5、法规引用 6、图谱查询 22。真实 HTTP integration 另有 3 passed：执行中删除 409、模板图谱 admin/普通用户授权、未知 scope 400。
- `test/unit -m "not slow" --ignore=test/unit/backends/test_sandbox_provisioner_config.py` 为 3460 passed / 65 skipped / 1 failed；ignore 项因 one-off 容器未挂载 `docker/sandbox_provisioner/app.py` 无法收集，唯一 failure 是既有 parser 惰性加载断言在当前容器导入 `pisuan.knowledge.parser.rapid_ocr`，与本次改动文件无关。
- `ruff check` 在改动文件上仍报告仓库既有 E501/F841，均位于本次新增行之外；新增测试文件无告警。`ruff format --check` 对新增测试文件通过，生产文件仅对本次新增行按格式化结果调整，未重排既有代码。
- 前端 `eslint` 对 `DataSourceDashboard.vue`、`TemplateGraphSection.vue`、`OutlineTemplate.vue`、`domain_factory_api.js` 通过；`vite build` 通过。`test:unit` 为 388 passed / 8 failed，失败位于既有 `agentRuntimeConfigVisibility`、`database_create_flow`、`dropdownStyleOwnership`、`exprLatex` 和 `tasker_polling` 测试；本改动没有新增前端 unit。
- `python scripts/verify_engineering_contracts.py` 仍报告 32 个仓库既有问题（其他 decision 的 Owner/状态字段、既有文档措辞和既有 `get_user_data_dir` 约束）；本记录不在错误列表。`python -m unittest scripts.test_verify_engineering_contracts` 为 62 passed / 1 error；该 error 是 Windows 环境缺少 symlink 权限导致 guard 自身无法创建测试符号链接。
- `docs` 构建因 4 个既有 dead link 失败（`changelog.md` 与 `2026-11-25-pdf-direct-table-correction.md`）；本记录未新增死链。
- 真实页面数据：默认 corpus 为 150 章 / 37 角色 / 109 模板 / 297 节点 / 356 关系并标记 truncated；选择一个语料知识库后为 150 章 / 95 角色 / 54 模板 / 300 节点 / 379 关系；std 为 13 章 / 0 角色 / 0 模板 / 14 节点 / 13 关系；all 为 150 章 / 33 角色 / 113 模板 / 297 节点 / 436 关系。节点抽屉显示 `标准种子` / `语料产物` 标签、`kb_id` / 归属键与只读属性；std 章节抽屉可深链回结构编辑并选中对应章节。
- 未执行：真实 Milvus 向量与 RAG 图删除的跨存储 E2E；存量孤儿向量清理；旧知识库副本和 MinIO 对象清理。
