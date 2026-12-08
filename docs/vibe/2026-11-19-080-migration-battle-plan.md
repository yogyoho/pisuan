# 0.8 迁移日作战计划

> 日期：2026-11-19 制定，**2026-12-04 修订并开始执行** ｜ 状态：Phase 0 ✅、Phase 1 ✅、Phase 2 盘点与 G4 裁决 ✅，搬迁待开始
> 前置文档：[2026-11-02-upstream-080-migration-preresearch.md](2026-11-02-upstream-080-migration-preresearch.md)（架构映射表 §2、定制资产三类清单 §3、数据选项 §4 均沿用，本文不重复）
> **迁移目标版本：`v0.8.1.beta2`**（`12e996a50`，2026-11-27；用户 12-04 确认）。上游已进入 0.8.1 beta 周期，beta2 是当前最新候选；tag → upstream/main 另有 27 提交（main 的 DB 基线已到 business 9，beta2 为 8），迁移完成后以 ff 方式跟进。

## 0. 基线快照（2026-12-04 实测）

| 项 | 值 |
|---|---|
| 迁移目标 | **`v0.8.1.beta2` = `12e996a50`**，DB 基线 business 8 / knowledge 2 |
| 上游 tip | `ba9274544`（12-03），v0.8.0 后 +125 提交（47 fix / 27 feat） |
| 本地 main | ~~`1d6640528`~~ → **已重置为 `12e996a50`**（Phase 1 完成；旧值存于 `backup/main-pre-080`） |
| pisuan-custom tip | `82f4c07b4`（含 Phase 0/1 期间的簿记提交）；语义冻结点 `archive/pre-080-migration` = `2aaef4327` |
| 待迁定制 | **910 提交**（`12e996a50..pisuan-custom` 口径下的旧历史），语义冻结于 `2aaef4327` |
| 备份 | `C:\workspace\backup-080-20261204\`（见其 README）：postgres 与 neo4j 已恢复演练验证；milvus、workspace 为运行态拷贝、未演练 |
| rerere | 已启用 |

**数据路径事实（12-04 核实 deployment.md）**：0.8.x 内部有逐级离线升级（business 2→5→…→9），但 **0.7.x → 0.8 仍只有全新部署**，无原地升级路径——D1+D2 不变。

## 1. 决策门（已拍板，2026-12-04）

| 门 | 决策 |
|---|---|
| **G1 数据去向** | D1+D2：旧栈 0.7.x 只读冻结；新栈全新部署 + 知识重导，对话历史弃 |
| **G2 Phase 2 策略** | **分类补丁重放**（见 §4.0），不做 910 全量 rebase |
| **G3 迁移窗口** | 窗口期冻结 pisuan-custom 新语义开发 |
| **G4 C 类裁决** | **已全部落定**（§4.2）：定制 UI 保留；本地 OCR 引擎保留并移植；Redis 取消信号放弃、保住 handler 侧取消检查；Docling 硬超时重做；轻量部署与 redis 定制随上游废弃 |
| **备份方式** | **不停栈**（用户决策）：接受 milvus/workspace 非一致快照 |

## 2. Phase 0：备份与冻结 ✅（2026-12-04 完成）

| 备份项 | 结果 | 可恢复性 |
|---|---|---|
| PostgreSQL | `pg_dumpall` 23.9 GB，100 表 / 280,082 行 | ✅ 已演练：灌入全新 `postgres:16`，逐表行数 100% 一致 |
| Neo4j | 只读 Bolt 导出 JSONL，2,730 节点 / 4,044 关系 | ✅ 已演练：数量/标签/关系类型全中，300+300 条属性级反查零偏差 |
| Milvus | 运行态目录拷贝 6.58 GB / 11,515 文件 | ⚠️ 未演练、非一致快照 |
| 工作区 | 运行态目录拷贝 1.54 GB / 7,234 文件 | ⚠️ 未演练 |
| 配置 | `.env` ×2、compose | — |

冻结点：tag `archive/pre-080-migration` = `2aaef4327`；分支 `backup/main-pre-080` = `1d6640528`。
Neo4j 备份方法变更的原因与坑见 buglog bug-4223~4226。

> 待办（用户决定暂不做）：旧栈停机后补 milvus 冷拷并做一次恢复演练；buglog 42 组历史重号治理。

## 3. Phase 1：main 恢复 ✅（2026-12-04 完成）

1. `git branch backup/main-pre-080 main` → `1d6640528`
2. `git branch -f main v0.8.1.beta2^{commit}`（**不切换分支**，工作树零变动）→ `12e996a50`
3. 验证：main 相对 upstream/main 为 0 独有 / 落后 27（纯祖先）；pisuan-custom 与工作树未受影响

### 3.1 独有提交等价性核查（结论）

旧 main 独有 4 提交 = 3 项改动（`1953f3b98` 与其合并提交 `ca21a30d6` 同内容）：

| 改动 | 新树中的状态 | 裁决 |
|---|---|---|
| #1093 禁用 OCR 工具后模型仍可调用（`1953f3b98`/`ca21a30d6`） | **已包含且被增强**：`_ocr_tool_enabled(request)` 逻辑在 `modules/agents/runtime/middlewares/model_input.py` 保留，`da7884c00` 又加了运行时授权 | 放弃 |
| #1108 README 图片链接迁移 R2（`ed70a2af1`） | **已包含**：README 图片链接全部为 `oss-img.xerrors.cn` | 放弃 |
| **#1100 Compose 长格式 bind 自动创建宿主目录（`1d6640528`）** | **⚠️ 丢失**。新树 17 处 `type: bind` 长格式挂载全部未设 `create_host_path`；守卫测试 `test_dev_compose_long_binds_set_create_host_path` 与决策文档均不在；`storage-init` 不是替代机制（它只 chown/chmod 已挂载的 5 个路径，且自身用短格式） | **B 类重放** |

**#1100 丢失的影响**：这正是上游自己的 Issue #1089（新克隆后 `compose up` 因宿主目录不存在失败）。新栈全新部署会直接撞上，尤其新路径 `pisuan/threads`、`pisuan/skill-sources`、`pisuan/skill-projections` 本机不存在。处理：Phase 2 工具链批次中把 `create_host_path: true` 加回全部长格式 bind 并恢复守卫测试（Phase 4 部署前必须完成）。可顺带向上游提 PR。

## 4. Phase 2：定制迁移——分类补丁重放（核心，2–4 天）

### 4.0 策略说明（G2 的理由）

预研原方案是 906 提交全量 rebase；**现改为分类补丁重放**，原因：
- 上游是目录级重构（`web/→frontend/`、`backend/package/yuxi→backend/yuxi`），逐提交 rebase 会在不存在的旧路径上反复撞墙，900+ 次冲突裁决不可行；
- rerere 对「同文件不同上游基线」的冲突复用率低；
- 以**终态语义**为单位搬运（A 类整目录、B 类逐文件 diff），冲突只在 B 类真实修改点发生一次；
- pisuan-custom `2aaef4327`（tag `archive/pre-080-migration`）冻结为 0.7 线语义档案（回滚锚+溯源库），历史不丢。

操作面：新分支 `migration-081` 自 **`main`（= `v0.8.1.beta2` = `12e996a50`）** 建出，全部工作在其上进行。不基于 upstream/main tip，以保证基线是已发布的 tag、DB 基线为 business 8。

### 4.1 分桶结果（2026-12-04 盘点，详见 [盘点文档](2026-12-04-081-migration-inventory.md)）

定制 = 旧 main `1d6640528` → 冻结点 `2aaef4327`，代码类共 **1,856 个文件**（新增 1,687 / 修改 165 / 删除重命名 4）。底稿：`.wolf/migration-081/04-classified.tsv`。

| 桶 | 文件数 | 内容 | 处置 |
|---|---:|---|---|
| A1 | 1,227 | Skills 内容包（coal-eia-writer 等；1,041 个 `.md`） | 整目录搬，核对 frontmatter 契约 |
| A2 | 46 | 报告模板资源（`backend/templates/`） | 整目录搬 |
| A3 | 11 | 法规库 regulation_library（后端 9 + 前端 2） | 搬到 `modules/extensions/` |
| **A4** | **226** | **领域工厂 / 环评业务**：路由、services、repositories、storage、前端组件页面、治理脚本、业务测试 | 按新分层归位；量最大 |
| A5 | 27 | 测试（其余，随各自被测代码走） | 随被测代码 |
| A6 | 60 | 前端品牌 / 通用界面 / 静态资源 | **保留**（G4-a） |
| A7 | 15 | 后端其余新增（中间件 `excluded_tools`、预设 `chapter_writer` 等） | 归位到对应 module |
| A8 | 19 | 零散文件（零引用的调试/验证脚本、开发日志） | **原样保留**（用户裁决） |
| **A9** | **15** | **国标表格处理链路**：本地 OCR 引擎、跨页表合并、表格原子分块、自动选预设、Milvus 字节上限保护、ETL 兼容层 + 4 个测试 | **整链移植**（上游全无） |
| B1 | 136 | 修改·上游文件已搬走 | 找新位置重放（唯一定位 83 / 多候选 26 / 无同名 27） |
| B2 | 20 | 修改·上游同路径仍在 | 直接 diff 重放 |
| B3 | 26 | 新增·上游别处有同名 | 逐个比对取舍 |
| P3 | 24 | 工具链 / 部署配置 | Phase 3 改造 |
| D | 4 | 删除 / 重命名 | 核对后执行 |
| 合计 | 1,856 | | |

### 4.2 G4 裁决结论（2026-12-04 全部落定）

取证报告：[品牌对照](2026-12-04-branding-gap-analysis.md)、[三项核实](2026-12-04-g4b-upstream-coverage-findings.md)。

| 项 | 结论 | 对迁移的影响 |
|---|---|---|
| **品牌与 UI** | **定制 UI 不能动**（用户裁决） | 27 个前端文件（样式表/图标 9 + 仅样式段 5 + 样式与交互绑定 13，约 1,858 行）+ `info.template.yaml` 全部保留，不用上游新版页面替换。`--main-*` 变量集两边一致（各 20 个），我方另增 4 个自增变量须一并带走。暗色主题上游重做了背景色阶结构，重放时**并入上游新结构、我方色值盖其上**，不整文件覆盖 |
| 本地 PaddleOCR-VL 引擎 | **保留并移植**（用户裁决） | 改 8 处（基类、`engine_id`、`output_dir` 参数、PDF 锁等）、注册 2 处（`ENGINE_SPECS`、`OCR_ENGINE_OPTIONS`）、前端零改动 |
| 任务队列 Redis 取消信号 | 上游无此通道，且有意改为协作式取消 | Redis 通道放弃；**必须**移植 3 处 `raise_if_cancelled()` 并审计全部 LLM 调用循环 |
| Docling DOCX 硬超时 | 上游未覆盖 | 在新引擎层重做；子进程须产出完整产物目录；动手前核实 docling-slim 2.132.0 |
| 轻量部署 | 上游有 `PISUAN_KNOWLEDGE_ENABLED` 原生开关 | 采纳，清理 lite 自定义 |
| storage/redis 定制 | 上游该层已重写 | 随层废弃（postgres 部分见 DDL） |

原计划的「C 类（被上游原生能力替代则放弃）」实际只剩轻量部署与 redis 定制两项——其余三项经核实均**不能**被上游替代。

### 4.3 执行批次（按依赖排序）

| 批 | 内容 | 依赖 | 验证门 |
|---|---|---|---|
| **B0 数据表定义（关键路径）** | `storage_migration.py` v10–v19 增量 DDL（环评词表、人工标注、标准限值、文件库等）→ `migrations/schema.py` 增量段 | 无 | 新栈 app-init 后表齐全，版本回读正确 |
| B1 领域工厂后端 + 法规库 | A4 后端部分 + A3：services / repositories / storage / 路由 + 注册点 | B0 | 容器内 import + 单测 |
| B2 领域工厂工具抽包 | 把 `agents/toolkits/buildin/tools.py` 里的十几个领域工厂工具（+981 行）抽成独立工具包，放 `modules/extensions/tools/`，不再改上游文件 | B1 | 工具注册冒烟 |
| B3 国标表格处理链路 | A9 整链：本地 OCR 引擎按新契约移植、`table_merge`、表格分块、自动选预设、字节上限、ETL 兼容层 | 无 | A9 的 4 个测试 + GBT14848 样本冒烟 |
| B4 Docling 硬超时 | 在新引擎层重做子进程硬超时（先核实 docling-slim 2.132.0） | 无 | 卡死 DOCX 样本被按时终止 |
| B5 后台作业 | 5 个域任务 `TaskDefinition`→`JobDefinition`；移植并扩展取消检查点 | B1 | 取消冒烟 |
| B6 Skills 内容包 + 模板 + 其余新增 | A1 / A2 / A7 / A8 | B2 | 发现机制冒烟 |
| B7 前端 | A4 前端 + A6 + B1/B2 前端部分 + 27 个 UI 定制文件重放（适配 import 路径等，不改外观） | B1、B2 | `pnpm lint` + `pnpm build` + 视觉走查 |
| B8 其余 B 类 | agents 运行时、路由注册与装配、`apis/*.js`、`CLAUDE.md` 按新结构重写 | 各批 | 分域单测 |
| B9 补回 #1100 | 全部长格式 bind 加 `create_host_path: true` + 恢复守卫测试 | 无（**Phase 4 前必须完成**） | 守卫测试通过 |

### 4.4 每批验证门

- Python：`python -c "import ast; ast.parse(...)"` 批量 + 容器内 pytest 分域
- 前端：`pnpm run lint` + `pnpm build` 全绿
- 提交纪律：**只 `git add` 明确路径**（源仓 `git add -A` 红线不变）；Conventional Commits 中文提交

### 4.5 进度（2026-12-05 更新；分支 `migration-081`，自 `main`=`12e996a50` 建出，**未推送**）

以提交记录为准（`git log main..migration-081`）：

| 批 | 状态 | 已落到分支的内容 |
|---|---|---|
| B0 数据表 | ✅ | 领域工厂 29 张表随 ORM 模型注册（`76ee7168e`）；内置种子与 app-init 接入（`18f62be86`、`25da47210`、`f989b2064`）；6 个身份类列放宽到 128（`8c3068613`） |
| B1 领域工厂后端 | ✅ | 换源至 localized 最新版（`de1647c35`）；路由注册、HTTP 层归位 `api/`（`0e91054a9`）；文件库上传改业务服务接收字节（`b17915ac0`）。原「FastAPI 无法导入」的阻塞点已随 A3 解除；13 个 ruff 错误（上游 lint 门槛）待处理，见下 |
| B1 法规库（A3） | ✅ | 本体 16 文件 + 2 个 standard 服务迁入 `modules/domain_factory/regulation_library/`（落点与早先计划的 `modules/extensions/` 不同：那是上游平台扩展机制的位置，见 §4.7）；13 张表改 ORM 注册（真实 PG 上与原 DDL 逐项对照 0 差异）；3 个作业类型接入 BackgroundJob（取消钩子并入 fail_*）；OCR 页级处理改走 `modules/documents.service`；文本辅助迁 `document_text.py`；路由 28 条；测试 17 文件 185 用例全过（`680cedf31`，45 文件 +11126 行） |
| B2 领域工厂工具 | ✅ | 14 个领域工具注册为通用内置工具（方案 T，用户裁决），任何智能体可按需选用；知识库范围改走「当前用户权限 ∩ 会话选择」，沉陷查表只在会话可见库内检索，报告文件经 Workdir 写入（`bbffb7615`，新增 6 个测试文件 84 个用例，变异 9 处全杀）。`lookup_standard_indicator` 随法规库迁入 |
| B5 后台作业 | ✅（领域工厂部分） | 5 个域任务接入上游 `JobDefinition`；任务中心改读时合并（`1422c176f`、`6d12731de`）；终态钩子可修正作业终态（`5e4a2f594`）。法规库的 3 个作业类型随 A3 |
| 问答工具 | ✅ | `ask_user_question` 以上游 Pydantic 契约为基础合并插槽表单扩展（`98d3a4d6a`）；`form` 随等待点透传（`7e15bd20a`） |
| B7 前端 | 🟡 进行中 | 定制文件搬入（`77abce064`、`720fd61b7`）；审批弹窗合并 localized 表单模式并保留关闭叉（`5bfec0ddc`、`7e68bc287`）；两个定制对话框接线——判别 + 对话页挂载 + 上游 `error`/`submitDisabled` 契约（`48764962d`，新增 4 个测试文件） |
| B6 Skills 内容包（A1） | ✅ | localized 独有的 7 个技能迁入（`ed6e92b62`，1235 文件 +881k 行）：coal-eia-writer（75MB 语料）/ chapter-writer / reviewer / compliance-checker / slot-filler / template-recommender / html-preview；依赖键删除（上游解析即报错）、19 处 0.7 路径映射到 0.8 挂载边界（已核实：workspace 根跨线程持久可写、skills 只读可执行）。上游自带 4 个用上游版（localized 版引用的平台机制在 0.8 已不存在）；`.rar`×4 不带。13 个技能过上游发现校验，`standards_index.json` 到位使法规库注册表链路闭合；技能/法规库/工具回归 320 用例全过。**存量智能体补选工具的数据步骤**仍挂在 Phase 4/6 |
| Word 编辑器 | 🟡 | 前端 3 个文件已搬入；后端 `extensions/docx_live/` 未迁；`docx_live_api.js` 违反上游「API 层不直接导入 identity」边界（bug-4234，待改用 `getApiAuthHeaders`） |
| B3 / B4 / B8 / B9 | ⬜ 未开始 | — |

本批验证（Windows 本机）：eslint `--max-warnings=0` 零报错；`vite build` 退出码 0；前端全量单测 1292 个，失败 24 个 = 纯净 beta2 上的 23 个基线环境失败（`frontendAuthBoundary` 2、`ocrSelection` 6、`officePreviewAssets` 1、`userSandboxSettings` 13、`workspaceDirectoryDialog` 1，均为测试自身的路径处理，与本机纯净基线逐条相同）+ `humanApprovalModal.test.js` 第 156 行 1 个有意差异（多题进入表单模式）。**`frontendAuthBoundary` 在 Windows 跑不起来，其两条规则需对定制文件静态核对**（用 `grep -P`）。纯净基线取自临时对照工作树 `C:\workspace-pisuan-baseline-check`（detached 于 `12e996a50`，前端依赖离线安装；后续批次的前端全量验证可复用，Phase 7 收尾时移除）；比对脚本 `.wolf/migration-081/compare_test_logs.py`。

本批新发现、需要用户知悉的事项：

1. 上游 `HumanApprovalModal` 的「跳过」与它自己的服务端契约不一致：服务端要求回答逐题覆盖，而上游弹窗提交时省略被跳过的题，会被前端预检以「请回答全部问题后再提交」挡回。合并版按 localized 界面把跳过的题以空串提交，绕开了它；未改上游测试。
2. 上游 `ask_user_question` 工具说明写着「跳过的问题不会出现在 answer 中」，在新契约下已不准确（空串 = 跳过 / 未填）。按「上游共有代码最小改动」未动，是否修订或提上游由用户决定。
3. 两个定制对话框原先在提交失败后会卡死（自锁为提交中、无错误显示），本批补了与上游弹窗一致的 `error` / `submitDisabled`。
4. ~~迁移分支上 FastAPI 应用起不来~~ **已解除**（2026-12-06）：A3 法规库迁入后应用无桩导入成功，`/api/regulation-library` 28 条路由注册。
5. 上游 lint 门槛 `ruff check yuxi` 有 13 个错误，都在 B1 迁入的 `domain_factory_service.py`（12）与 `slot_validation_service.py`（1）里，是 localized 源码原有的问题。多数是纯风格（未用导入、单字母变量 `l`、超长行）；**三处牵涉业务逻辑，未动，请裁决**：`domain_factory_service.py` 第 2508 行算了 `unit` 却没用，下一行写的是 `{dt}{dt}`（数据类型重复，疑为 `{dt}{unit}`）；第 4637 行取了 `all_reg`（法规引用）却无后续处理，旁边 `all_kp` 是处理了的；第 872 行加载了提示词模板却不使用。另 `ValidationLevel(str, Enum)` 被建议改为 `StrEnum`，可能影响序列化。
6. B1 迁入的 6 个身份类列（`created_by` / `updated_by`）长度只有 64，放不下上游的企业身份（需 ≥ 71）。已改为 128（`8c3068613`）。

**后端验证基线**（Linux 容器 `form-test`，依赖按 `uv.lock` 装齐；全量 `test/unit -m "not slow"`，收集错误不中断）：**A3 后迁移分支 4391 通过 / 14 失败 / 10 错误，失败集合与纯净 beta2 基线（4070 通过 / 14 失败 / 10 错误）逐条相同**——24 条全是基线自身的环境问题（精简镜像缺 `libxcb` 等 OpenCV 系统库），A3 前迁移分支独有的 24 条（法规库阻塞 23 + 身份类列 1）已全部解除/修复。封装：`.wolf/migration-081/run_backend_tests.sh`（单批）、`run_backend_full.sh`（全量，`migration` / `baseline` 两种模式）、`compare_pytest_logs.py`；快照镜像 `pisuan/form-test:deps`。

### 4.7 后续批次的已知范围（2026-12-05 盘点）

**A3 法规库（✅ 2026-12-06 完成，详见该批提交说明）**：本体 16 文件 + 2 个 standard 服务迁入 `modules/domain_factory/regulation_library/`；13 张表改 ORM（真实 PG 对照 0 差异）；3 个作业类型接入 BackgroundJob（取消并入 fail_*）；OCR 页级处理改走 `modules/documents.service`（页图渲染后经 `parse` 逐张处理）；文本辅助迁 `document_text.py`；路由 28 条；测试 17 文件 185 用例。

**A9 OCR 链（🟡 进行中，2026-12-07 更新）**：
- ✅ **表格分块链已重放**（`6bef329a2`）：上游 0.8 原生自带 ragflow_like 分块链（`chunk_preset_id` 预设驱动），把 0.7 线四项增强按行为重放——`parsers/table.py` 表格原子分块（经 SourceText 保留来源，适配上游入库定位）、`presets.py` table 预设、`dispatcher.py` 的 auto_select_table_preset（表格占比 ≥30% 自动切换）、semantic 保型元素 60000 字节上限（超限降级为带元素名的切分块）、book 面包屑去重（bug-4116，depth 沿用 0.7 现网值 5）；`merge_split_tables` 主函数迁 `document_text.py`（供引擎逐页产物合并复用）。迁移 3 个测试文件 + 新增 2 用例；上游 chunking 回归 52 用例全过。
- ⬜ **`paddleocr_vl_local` 本地引擎（✅ 2026-12-07 移植完成 `e714e16e7`，10 用例全过；真实冒烟被 Windows 防火墙拦截——容器到宿主 8111 入站需管理员放行，命令见 cerebrum 2026-12-07 A9-a 批）**。`deepseek_ocr` 上游已原生提供，对比后不搬。
- ✅ **ETL 解析入口替换**（同批 `e714e16e7`）：`domain_factory_service` 的 `parse_document` → `documents.service.parse`（临时目录包装保持调用形状），`docx_guard` 契约不变，`markdown_to_html` 改接 document_text；domain_factory 回归 185 用例全过。
- ⬜ `docx_docling_worker.py` / `unified.py` 的 docling 子进程硬超时：属 B4（新版 parse 契约是产出完整 output_dir，子进程 worker 须重做非搬运）。

**A1 技能内容包**：
- 上游 0.8 的普通 Skill 不能带依赖键，localized 的 7 个内置技能全部带 `tool_dependencies`（部分带 `skill_dependencies`），搬入时删掉；工具改由智能体配置选用（B2 已完成）。
- 技能里有 19 处 0.7 的运行时路径（`/home/gem/skills` 10 处、`/home/gem/user-data` 9 处），分布在 `template-recommender`、`coal-eia-writer`、`coal-eia-chapter-writer` 的 `SKILL.md` 与两个 `scripts/_paths.py`；上游 0.8 对应 `/home/user/skills`、`/home/user/workspace`。
- **待核实**：这些技能把跨线程共享的状态目录放在用户级数据区（`/home/gem/user-data/workspace/eia-report/`、`template-writing/`）；上游 0.8 的技能约定是写在当前 Project Workdir 内（绝对路径由系统提示给出），文件工具能否写 Workdir 之外尚未验证。若不能，这些状态目录需要重新安置（涉及技能提示词与脚本）。
- 4 个 2–4 KB 的 `.rar`（`slot-filler` 等，2026-04-30 随「领域知识库工厂模块」提交加入）是打包副本，默认不带。
- **存量智能体配置**：工具不再随技能自动拉起，新栈切换前要为选了这些技能的智能体补选工具（Phase 4 / 6 的数据步骤）。

### 4.6 领域工具与技能在 0.8 的承载方式（2026-12-05 发现，同日裁决：方案 T）

**发现**（影响 B2「领域工厂工具抽包」与 B6/A1「Skills 内容包」的做法，原计划的前提已不成立）：

- 上游 0.8 的技能解析 `skills/package.py::parse_skill_markdown` 明确拒绝依赖声明：frontmatter 里只要出现 `tool_dependencies` / `mcp_dependencies` / `skill_dependencies` 就报错「普通 Skill 不再支持运行依赖，请将能力声明迁移到部署插件」。localized 的 7 个内置技能**全部**带依赖声明（`template-recommender`、`slot-filler`、`coal-eia-writer`、`coal-eia-chapter-writer`、`coal-eia-reviewer`、`compliance-checker`、以及已被上游插件化的 `knowledge-base`），原样搬入会被直接拒绝。
- 上游 0.8 的替代机制是**部署插件**（`modules/extensions/plugins/base.py::PisuanPlugin`）：一个插件声明 `entry_skill`（入口技能）+ `skills`（捆绑的私有技能）+ `tools`（插件专属工具）+ `mcps`（专属或共享的 MCP）。运行时是渐进披露：智能体启用了插件后，模型看到「可加载插件」目录，调用 `load_plugin` 读到入口技能正文并激活，插件的工具与 MCP 从下一轮起可用。上游自己的 `knowledge-base` 技能就是这样迁成 `KnowledgePlugin` 的。
- 插件的**入口技能不能被单独选择**（`agents/runtime/context.py`：「插件入口 Skill 不能独立选择，请启用对应插件」）。上游为历史智能体配置写了离线转换脚本 `migrations/agent_plugins.py`（`skills` 选择 → `plugins` 选择）。
- 注册表是硬编码元组 `plugins/registry.py::REGISTERED_PLUGINS = (KnowledgePlugin, AbridgePlugin)`（「部署插件的唯一注册目录」）。加插件必须改这一行；另有一条只支持声明式（不能带代码工具）的 `deployed/*.json` 通道。
- 规模：localized 的领域工厂工具共 18 个 `@tool`（`agents/toolkits/buildin/tools.py`，均为 `category="buildin"`）；技能体积 `coal-eia-writer` 1164 个文件约 72 MB、`coal-eia-chapter-writer` 63 个文件约 0.8 MB，其余都在 20 KB 以内（上游 0.8 自带的技能与插件也都在 20 KB 以内）。另有 4 个 2–4 KB 的 `.rar`（`slot-filler` 等，2026-04-30 随「领域知识库工厂模块」提交加入）。

**方案 P：插件（建议）**

把「技能 + 它依赖的领域工具」做成 pisuan 自己的部署插件，放在 `modules/extensions/plugins/pisuan-<名称>/`。
- 上游文件只改 `plugins/registry.py` 里 `REGISTERED_PLUGINS` 一行；工具、技能、插件类全在我方目录。
- 保留 0.7 的使用体验：启用一项能力，技能和工具一起到位，不会出现「勾了技能没勾工具、运行时才失败」。
- 享受上游的校验与授权（工具重名检查、激活状态、权限复核）。
- 代价：① 18 个领域工具改为插件的专属工具（`BaseTool`），不再是全局注册表里的普通工具；② 技能 frontmatter 去掉依赖键；③ 上游要求插件的私有技能放在入口技能包内（`skills/<入口技能>/<私有技能>/`）；④ **存量智能体配置需要数据迁移**（选了这些技能的智能体要改成选对应插件），要为 pisuan 的插件补一份类似 `migrations/agent_plugins.py` 的转换；⑤ `load_plugin` 多一轮模型往返才拿到工具。

**方案 T：普通工具 + 普通技能**

18 个工具注册到全局工具注册表（独立分类，如 `domain_factory`），在 bootstrap 组合根 import 一次；技能去掉依赖键，作为普通内置技能。
- 不碰上游注册表，改动最小，没有数据迁移。
- 但失去依赖自动拉起：用户必须在智能体配置里**分别**勾选工具和技能；只勾技能的智能体在运行时才发现工具不存在。0.7 线上 7 个技能都依赖自动拉起，这是行为回退。

**裁决（2026-12-05，用户）：采用方案 T**——理由：这些专属工具应具备通用性，任何智能体都可以按需选用，不与特定技能捆绑。

按方案 T 执行时的要点：
- 18 个领域工具注册进全局工具注册表，放在我方目录（领域工厂模块的工具适配层），由 bootstrap 组合根 import 一次，不改上游的 `tools/builtin/__init__.py`。上游运行时 `resolve_configured_runtime_tools` 只从 `category="builtin"` 的工具里解析智能体配置的工具名，所以这些工具的 category 必须是 `builtin`，用 tags / display_name 体现领域归属。
- 技能去掉依赖键，作为普通内置技能放在 `modules/extensions/skills/builtin/<slug>/`；技能正文中已写明所用工具的名称。
- **行为差异**：工具不再随技能自动拉起。存量智能体若只选了技能、没选工具，运行时会缺工具——新栈切换前需要为这些智能体补选工具（Phase 4 / Phase 6 的数据步骤，待办）。

## 5. Phase 3：工具链改造（约 1 天）

1. `scripts/apply_pisuan_rename.py`：STRUCTURAL_RULES 重 derive——`backend/package/pisuan→backend/pisuan`、`web/→frontend/`（views→pages）、compose 服务键（`web→frontend`、`neo4j→graph`、新增 app-init/storage-init/sandbox-image/sandbox-runner/mineru-api、paddlex 无）；**dry-run 残余报告零意外后**再 apply
2. `scripts/sync-dev.ps1`：syncPaths/copyFiles/compose 服务名按新布局改写
3. `scripts/sync-upstream.*`：保留 ff 快路 + 新增重写恢复路（本次流程固化）
4. `uv lock` ×2 路径确认（`backend/`、`packages/pisuan-cli/`——上游 packages/pisuan-cli 仍为仓库源码，链路存活）
5. 不可覆盖清单重立（依 G4 品牌裁决结果）
6. **验证门**：对 migration-081 全树 dry-run，残余清单人工过目

> **Phase 3 新增的数据文件落点**（B1 执行中确定，改名规则需覆盖）：`modules/domain_factory/static/prompt_templates.yaml`、`modules/domain_factory/templates/`（A2）、`modules/domain_factory/services/coal_eia_entity_types.json`、`api/routers/domain_factory/`（HTTP 适配层按上游惯例放 `api/`，不放 `modules/`）。

## 6. Phase 4：全新栈部署（半天–1 天）

1. 镜像：按 [[docker-build-mirror-map]] 补丁全集（daocloud 拉取+retag、aliyun pypi/apt/alpine、ghfast `MINIO_DL_PREFIX`、cgr.dev 直连）；**COPY --from 隐式拉取单独盘点**
2. 新栈独立 compose project（不共享旧卷）；长构建前宿主余_mem ≥3GB
3. `docker compose up -d` → app-init/storage-init 完成态 → 全容器 healthy
4. **验证门**：就绪检查端点 + 登录冒烟
5. **对 `C:\workspace\pisuan-localized\` 做一次 pisuan→pisuan 改名同步**（用户 2026-12-04 要求，升级后验证时执行）。走既有链路：停 web 容器 → `sync-dev.ps1 -Revert` → 官方 rebuild（reset 到迁移后的 pisuan-custom → `apply_pisuan_rename.py --apply` → `uv lock`×2 → 提交 → 推 github）→ 起容器。前置条件：Phase 3 第 1 项的改名规则已按新目录结构重 derive，否则 `backend/pisuan`、`frontend/`、`api/routers/domain_factory` 等新路径不会被改名。
   - ⚠️ 该目录当前是**运行中的旧栈（0.7）的代码源**。改名同步会改动其内容，必须在旧栈停用、新栈接管时进行，不可提前执行。
5. 回滚：新栈整体 down -v（新卷），旧栈原样未动

> **✅ Phase 4 完成（2026-12-07 实录）**
> - 部署载体：临时 compose 项目 `pisuan-081`（pisuan-migration 工作树）完成镜像构建与验证门；随后执行改名同步，正式栈改为 **localized 树的改名版 compose**（容器名沿用 pisuan-localized-*，端口段 API 5051 / frontend 5174 / pg 5433 / redis 6380 / neo4j 7475+7688 / minio 9002+9003 / milvus 19531+9092）。
> - 验证门：`/api/system/ready` degraded=false；admin 初始化（`/api/auth/initialize`）+ `/api/auth/token` 登录冒烟（正负用例）；`backfill_agent_tools.py` dry-run/--apply 干净跑完（新库 0 待补）；OCR 真实转写冒烟 PASS（healthy + 31 字符 1.18s，`http://192.168.2.38:8111/v1` 已入管理端配置）。
> - 收编：`pisuan-custom` reset 到 migration-081 顶端（`162ef8426`+改名规则修复 `a932b8a85`），旧 tip 存 `archive/pisuan-custom-0.7-final`。改名层重建 `aad1dfda7` 已推 github（dry-run 残余 399 处逐条过目；改名规则补 `YUXI_(?=["'])` 引号边界）。
> - 数据卷：0.8 新卷 `docker/volumes-081`（由 pisuan-081 验证卷拷贝 + `pisuan_schema_migrations`→`pisuan_schema_migrations` ALTER；跨改名代际迁移库必须盘点代码派生的运行时命名）；**0.7 旧数据完整保留在 `docker/volumes`**，待 Phase 6 数据去向执行。
> - 旧栈：12 容器 compose down（卷未动），`pisuan-081` 项目同日 down 退役；镜像与 pisuan-migration 工作树保留作回滚载体。
> - 遗留：admin 密码 `Pisuan@081` 待用户自改；LANGFUSE_ENABLED 暂关（栈未运行）；0.7 残留未跟踪目录（backend/package、web/public 4 文件）待 Phase 7 清理；`promo=YUXI` 定制链接未随 B7 重放，是否恢复待裁决。

## 7. Phase 5：验收（半天）

1. 后端单测容器内跑（图谱 4 用例依赖种子，预期失败口径见 memory）
2. e2e（E2E 凭据 env + 种子账号；12 skipped ≠ 通过）
3. **领域工厂全链路冒烟**：登录→工厂→标准库分页→语料引用→表格渲染→formulas 参数参考值（bug-4218 修复回归点）
4. `make format` + lint + 更新 `docs/develop-guides/changelog.md`
5. **历史收编**：验证全绿后，`pisuan-custom` 快进指针策略二选一——(a) `pisuan-custom` reset 到 migration-081 顶端（旧 tip 已由 archive tag 保底）；(b) migration-081 改名接班。倾向 (a)，保持分支名不变、下游脚本零改动
6. localized 官方链重建 + push github（新基线全自动收编）

## 8. Phase 6：数据去向执行（G1 = D1+D2）

- 旧栈：0.7.x pinned **只读冻结**（生产数据留存）；镜像与卷不动
- 新栈：知识文件重导（原件 MinIO/工作区 → 解析管线重跑）；对话历史弃
- 红线：**严禁 seed_initial_users 触碰存量库**；迁移全程旧栈零写入
- 验证：重导后混合检索抽测（国标编号精确查询 + 语义问各一轮）

## 9. Phase 7：收尾

- changelog.md、预研与本文归档收尾
- memory/cerebrum/buglog 更新（迁移配方、冲突裁决记录）
- 上游跟踪：发版后 47 提交 + 0.8.1 补丁版观察（ff 即可收，无需再走恢复流程）

## 10. 风险登记

| 风险 | 缓解 |
|---|---|
| 定制面在迁移窗口继续膨胀 | G3 冻结窗口（唯一硬冻结窗口） |
| rename 规则重 derive 出错 | dry-run 双比对 + 残余清单人工过目 |
| 镜像构建网络（有六连败前科） | 镜像源地图前置 + COPY --from 盘点 |
| 900+ 提交语义漂移（补丁重放丢失细粒度意图） | A 类按域整搬保终态；B 类逐文件 diff 重放；存疑处回 pisuan-custom 档案溯源 |
| 时间失控 | Phase 2 卡死即停：migration-081 可弃，冻结点零损失，旧栈不受影响 |

## 11. 执行顺序总览

```
G1–G4 拍板 → P0 备份(半天) → P1 main恢复(10min) → P2 分类重放(2–4天,每批验证门)
→ P3 工具链(1天) → P4 新栈部署(半天) → P5 验收(半天) → P6 数据去向 → P7 收尾
```
