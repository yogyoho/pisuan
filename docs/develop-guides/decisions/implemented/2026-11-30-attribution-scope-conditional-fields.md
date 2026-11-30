# 归属层级与区域/项目条件字段

状态：implemented
类型：feature
Owner：backend/package/pisuan/services/domain_factory_service.py

## 问题

改判弹窗把 `region`、`scope`、`project` 呈现成三个并列归属选项，后端 `confirm-region` 又无条件要求 `region_label`。这组契约无法表达三种真实状态：

- 区域级需要区域，但项目名称没有编辑入口，项目级无法落项目。
- 通用级被强制绑定一个具体区域，来源区域与复用范围混为一谈。
- 项目级需要项目，但接口没有 `project_name`，任务表与事实无法承载项目归属。
- 30 份不同地区样例需要进入同一共享模板库；库级归属不能跟随每条样例的区域或项目拆成多套。

## 决策

`scope` 是唯一层级维度，`region` / `project` 是该层级下的条件字段或来源字段。

| scope | 区域 | 项目 | 层级语义 |
|---|---|---|---|
| `regional` | 必填 | 可选来源 | 按区域归集 |
| `project` | 可选来源 | 必填 | 按项目归集 |
| `universal` | 可选来源 | 可选来源 | 跨区域归集 |

上表的“层级语义”是任务归属目标。当前 `bound` 模式下，`region_key` / `project_name` 仍参与知识库绑定、facts、模板、大纲和图谱的归属键；填写来源字段会缩小复用范围。跨区域/跨项目共享由同一分支实现的库级共享模式在归属源头收敛为空归属；`bound` 模式本身不改变归属键生成规则。

`confirm-region` 接收 `project_name`，按当前 `scope` 校验：区域级缺区域、项目级缺项目直接返回 400；通用级允许区域和项目同时为空。`scope` 是唯一层级维度；请求可以省略 `scope`，此时沿用任务已有层级；任务也没有层级时只保留区域（名称或标识）的兼容路径，项目名称或空归属都会被拒绝，避免把未归属任务确认成无层级事实。`project_name` 未传时保留任务原值，显式空字符串会清空；`region_label` 为空且提供已登记 `region_key` 时按词表回填名称，二者都为空时清空区域，由 `scope` 决定是否合法。service 是该契约的第一 Owner；弹窗与路由分别负责输入和透传，不改变校验语义。

### 实现方案

- 弹窗先选 `scope`，再展示区域名称、区域标识和项目名称；必填标记与提示文案随 `scope` 变化。
- 弹窗提示来源区域/项目在 `bound` 库中仍参与归属键；跨区域/跨项目共享需库级共享模式，避免把来源字段误解为已解除隔离。
- `confirmRegion` payload 增加 `project_name`；路由不再无条件拒绝空 `region_label`，由 service 按 `scope` 判定。
- service 落任务列的顺序不变：更新任务 → 确认 facts → 重算归因集模板 scope。facts 的 attribution 使用更新后的任务三元组。库级归属模式是独立维度，不由任务 `scope` 决定；但 `bound` 模式下任务级 `scope` / `region` / `project` 仍参与归属键。
- service 在 `scope` 缺失且任务无层级时 fail-closed：仅提供区域（名称或标识）的兼容调用继续可用，项目名称必须显式带 `scope=project`，区域和项目都为空返回 400。
- 任务表 toast 按 `scope` 选择摘要：项目级显示项目名称、区域级显示区域标识、通用级显示「通用」，来源区域不会覆盖项目级主文案。
- 模板 attribution 的既有边界保持不变：`confirm-region` 只重算模板 `scope`，不迁移已持久化模板的 `attribution`。

## 替代方案

- 保持三个并列选项：区域级、项目级、通用级会与区域/项目字段互相冲突，无法说明“通用但来自某区域”。
- 只改前端必填：API 仍可绕过校验，项目级仍无法持久化项目。
- 按每条样例的区域或项目拆共享库：30 份样例会被拆成多套库级归属，违背共享模板库的复用语义。
- 通用级强制保留区域：在 `bound` 模式下来源区域会进入归属键并缩小复用范围；只有库级共享模式能解除该隔离。

## 后果

- 通用级或项目级可以没有区域；区域事实和看板可能出现未归属区域，需通过 `scope` / `project_name` 识别来源。
- 既有区域级调用行为不变；未传 `project_name` 的调用保留任务原值，显式空字符串会清空。未传 `scope` 时沿用任务已有层级；任务也没有层级时只能提交区域，不能借空归属确认 facts。
- 项目级改判会更新任务与 facts 的归属；已持久化模板的 attribution 不随本接口迁移，跨归属重判仍需按既有知识库绑定与模板治理流程处理。
- 共享模板库的库级身份由知识库归属模式拥有。在 `bound` 模式下，任务级 `scope` / `region` / `project` 仍参与知识库绑定、facts、模板、大纲和图谱的归属键；只有把库显式设为 `shared` 才把它们收敛为来源信息。该库级模式与本字段模型在同一分支实现，库级归属不下推为每条样例的归属键。

## 验证

- quick-engine：`backend\.venv\Scripts\python.exe -m pytest backend/test/unit/test_w3_facts_flow.py -q`，27 passed；与 `backend/test/unit/services/test_domain_factory_region_attribution.py` 合并 32 passed。
- localized：`docker compose exec -T api python -m pytest test/unit -m "not slow" -q`，3587 passed、65 skipped；`prettier --check`、`eslint --max-warnings=0`、`pnpm run build` 通过。库级共享模式与字段模型在同一分支交付。
- quick-engine：`prettier --check`、`eslint --max-warnings=0`、`pnpm run build` 通过（复用同一 web 镜像的一次性容器）。
- 正向单测覆盖：区域级写入区域、项目级写入项目且允许无区域、通用级空区域清空来源、任务已有 `scope` 时省略请求 `scope` 的 regional/project/universal 继承、仅有区域名称或标识的兼容调用。
- 负向单测覆盖：区域级缺区域、项目级缺项目、任务层级为 project 但未提供项目、`scope` 与区域/项目同时缺失、项目名称缺少显式 `scope`、未登记区域标识且未提供名称、任务已有非法层级（含空字符串）。
- 共享模板库隔离集成测试（`test/integration/storage/test_domain_factory_attribution_isolation.py`）10 passed；覆盖跨矿区入库、begin_ingest/confirm-region 的 facts 空归属、0/1 任务切回 bound、保留绑定不被幂等切换删除，以及切换 shared 的存量拒绝。
- schema 迁移集成测试 `test/integration/services/test_schema_migration_version.py::test_v072_business_converges_current_schema_idempotently` 1 passed，断言 business schema v25 与 `attribution_mode` 默认 `bound`。
- 真实页面（`http://localhost:5173` 归属管理，admin 登录）：区域级、项目级、通用三态弹窗均正确渲染；区域级显示区域必填，项目级显示项目必填且区域可选，通用级区域/项目均为可选；项目名称输入框和当前归属摘要可见。
- 真实页面 + 临时任务 `qa_attr_toast_20261130`：项目级保留来源区域 `hengcheng` 并填写项目 `伊泰煤矿`，提交后 toast 显示 `已归属 伊泰煤矿`，来源区域未覆盖主文案；任务表项目名称列显示 `伊泰煤矿`。临时任务已删除并确认 0 行。
- 真实 HTTP：区域级空区域返回 400 `区域级归属必须填写 region_label`；项目级空项目返回 400 `项目级归属必须填写 project_name`。
- 真实 HTTP + PostgreSQL：临时任务 `qa_attr_field_model` 以通用级空区域提交返回 200，库内为 `scope=universal`、区域/项目为空；同任务项目级写入 `QA项目` 返回 200，库内 `scope=project`、`project_name=QA项目`。临时任务已删除并确认 0 行。
- 真实 HTTP + PostgreSQL：临时任务 `qa_attr_scope_20261130` 未传 `scope` 且区域/项目为空返回 400 `缺少归属层级 scope，且未提供区域`；未传 `scope` 但带项目返回 400 `项目级归属必须显式指定 scope=project`；两次请求后库内 `scope`、区域、项目仍为空。随后仅传 `region_key=hengcheng` 的兼容调用返回 200，库内补全 `region_label=横城矿区`、`region_key=hengcheng`、`scope`/项目为空。临时任务已删除并确认 0 行。
- 前端校验：项目级空项目点击确认只提示「项目级归属需要填写项目名称」，不发起请求。
- 运行栈验证在 `pisuan-localized` 工作树执行，其 5173/5050 挂载同一份前端与后端改动；quick-engine 自身未单独启动运行栈。
