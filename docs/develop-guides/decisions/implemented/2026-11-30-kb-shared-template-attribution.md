# 知识库归属模式：共享模板库

状态：implemented
类型：architecture
Owner：backend/package/pisuan/repositories/domain_factory_repository.py
归属归一化实现：backend/package/pisuan/services/domain_factory_region.py

归属三元组的持久事实 Owner 仍是 `domain_factory_kb_attributions` 与 `DomainFactoryRepository`；
本记录只补充「知识库级归属模式」这一维度，不替代 `2026-11-12-knowledge-factory-attribution-isolation`。

## 问题

`2026-11-12-knowledge-factory-attribution-isolation` 确立「一个知识库只承载一种入库归属」，
归属由 `(region_key, scope, project_name)` 三元组构成。但该模型缺少「知识库本身是什么」的判断，
导致「煤矿环评报告模板库」这类**跨矿区共用一套章节/段落模板**的库无法工作：

- L1 判定（`domain_factory_region.py:145`）只要文件名命中矿区词表就写死 `scope=regional`，
  实测全库 8 条任务**无一例外都是 regional，0 条 universal**。
- 于是第二个不同矿区的样例入同一库必然触发 fail-closed。生产库 `kb_cgsguljhor` 已有
  伊宁北区与横城两条不同归属，纳林希里样例提交时被拒（HTTP 500，文案「目标知识库已被其他归属占用」）。
- `scope` 的第三个取值 `universal` 是死值：L1 一命中就锁 regional，前端无 scope 选择器
  （`EtlWorkbench.vue` 提交只传 `knowledge_base_id`），校验对 universal 无豁免，
  且 `attribution_scope_key` 对 universal 会生成非空哈希，反而与存量 211 条空归属模板对不上。

结论：问题不在用户操作，而在归属模型把「矿区」当成了知识库的边界，而模板库的语义恰恰是跨矿区共享。

## 决策

给知识库增加归属模式 `attribution_mode`（`domain_factory_kb_attributions`，business schema v25）：

- `bound`（存量默认）：维持原语义，一库一归属，跨归属入库仍 fail-closed。
- `shared`：库级声明为**共享模板库**。接纳任意矿区的样例，归属在源头收敛为空三元组，
  新写入的模板/大纲/图谱/区域事实统一落 `attribution=''`，与存量空归属模板、大纲兼容。
  若本库仍有带非空归属键的存量模板/大纲/事实，切换直接拒绝，避免存量与新写入分裂。

关键实现点：

1. 收敛发生在归属源头而非查询端。新增 `effective_attribution()`：`shared` 模式一律返回
   `(None, None, None)`，下游 `attribution_scope_key` 自然得到空串。这样模板、大纲、图谱、
   区域事实四条写入路径共用同一规则，不会各写各的。
2. 任务的 `region_key / region_label / scope` **原样保留**，只收敛归属键。共享库是「模板不按区域隔离」，
   不是「忘掉样例来自哪个矿区」——抹掉会永久丢失溯源能力。
3. 校验与诊断对共享库豁免：`_assert_kb_attribution_compatible_in_session` 直接放行且不写绑定行；
   `get_kb_attribution` 返回 `shared=True, mixed=False`；`list_kb_attributions` 输出 `status=shared`，
   不再把多矿区共存误报为 `mixed`。
4. 切回 `bound` 前校验库内归属唯一：0 个归属删除共享占位绑定，1 个归属恢复全部绑定字段与
   attribution，多于 1 个直接拒绝，避免静默制造混合归属库。
5. 切到 `shared` 前统计本库任务对应归属键下的非空模板/大纲/事实；有存量即拒绝（路由 409），
   要求先显式迁移或清理。图谱是派生数据，不参与该事务切换；旧节点不会命中空归属，必要时重建。
6. 路由层把模式冲突映射为 409，非法 `mode`/空 `kb_id` 仍是 400，前端能看到真实拒绝原因。

## 替代方案

- **只按 `kb_id` 隔离（删掉 region 维度）**：改动最小，但不同矿区的图谱模板节点会串用，
  正是 `2026-11-12` 决策明确反对的路径。
- **把运算逻辑塞进 `universal`**：`universal` 当前是死值，且通用模板落非空哈希会与存量空归属断链，
  需要额外迁移存量 632 条大纲，风险高于新增一个库级模式。
- **每个矿区各建一个模板库**：这正是用户实际被逼到的做法，但「模板库」本意是跨矿区复用一套模板，
  分库会让模板在不同库间重复学习、互相不可见。
- **治标：给该库补一条绑定行或清掉 legacy 任务**：本次能过，下一个矿区再撞同一堵墙。

## 后果

- 模板库这类跨矿区库必须显式标记 `shared`，DEFAULT 仍是 `bound`（不改变存量语义）。
- 共享库内所有样例共用一套空归属模板/大纲；区域事实也同样落空归属，
  因此共享库**不应**承载需要按矿区严格隔离的事实性内容。
- 从 `shared` 切回 `bound` 需要先清理多余归属的入库记录；0/1 个归属可自动恢复绑定。
  0 个归属时只删除共享占位绑定；库内既有空归属模板/大纲/事实不会迁移，新绑定不会命中它们，
  切换前应先备份或清理（UI 确认文案已提示）。
- 从 `bound` 切到 `shared` 前必须先处理本库带非空归属键的模板/大纲/事实；否则接口返回 409，
  不会偷偷改写存量。存量 `kb_cgsguljhor` 需先确认无此类存量，再人工执行一次
  `PUT /api/domain-factory/kb-attributions/{kb_id}/mode` 标记为 `shared`。

## 验证

- `test/unit/services/test_domain_factory_region_attribution.py`：`effective_attribution` 在
  `bound` 下保留三元组、在 `shared` 下对任意矿区都收敛为空、共享库归属键等于存量空串。
- `test/integration/storage/test_domain_factory_attribution_isolation.py`：10 passed。真实 PostgreSQL 中
  `shared` 库接受两个不同矿区入库、任务溯源保留、诊断状态为 `shared`、归属键为空串；
  begin_ingest 与 confirm-region 写入的区域事实 attribution 均为空；0 个任务切回 `bound`
  删除共享占位绑定、1 个任务恢复绑定字段、bound 保留绑定不被幂等切换删除、多归属拒绝；
  有非空归属模板时切到 `shared` 被拒绝。
- `test/integration/services/test_schema_migration_version.py::test_v072_business_converges_current_schema_idempotently`：
  1 passed，business schema 25 与 `attribution_mode` 默认 `bound` 在重复升级后保持幂等。
- `test/unit`：3587 passed、65 skipped；前端 `prettier --check`、`eslint --max-warnings=0`、
  `pnpm run build` 通过。
- 端到端（隔离库复现生产场景）：库内先有伊宁北区+横城，纳林希里在 `bound` 下被拒；
  标为 `shared` 后入库成功，三条不同矿区样例共存，归属键为 `''`。
- 生产库 `kb_cgsguljhor` 未在本分支切换为 `shared`；当前仍为 `bound`，需先确认无非空归属存量
  再由管理员显式切换。
