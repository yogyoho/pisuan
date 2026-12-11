
## Phase4 新栈部署与改名同步配方（2026-12-07 实战）
- **改名链（已验证）**：pisuan-custom 收编 reset 到 migration-081 顶端（archive/pisuan-custom-0.7-final 保底）→ localized `git fetch origin pisuan-custom && git reset --hard`（origin=C:/workspace/pisuan）→ `uv run python scripts/apply_pisuan_rename.py --apply`（幂等；目录闭包 2 + 文件改名 7 + 内容改写 1772）→ `cd backend && uv lock`（项目名 pisuan）→ commit → `git push github feat/... --force-with-lease`。
- **改名规则表新增**：`YUXI_(?=["'])` 引号内环境前缀 token（startswith("YUXI_") 类）——旧前瞻 YUXI_(?=[A-Z0-9_]) 在引号边界失效，test_resource_boundaries.py 真实漏改一例。残余 399 处全合法（xerrors 指称、docs /Yuxi/ 基路径、YUXI-TEST 夹具、\yuxipolluted fixture）。
- **⚠️ 改名栈不能直接挂 yuxi 命名代码跑出来的库**：版本表名随代码字符串走——yuxi 代码建 `yuxi_schema_migrations`，改名代码找 `pisuan_schema_migrations`，缺表即视为未初始化并拒绝非空库（"Fresh Pisuan schema requires an empty database"）。修法：`ALTER TABLE yuxi_schema_migrations RENAME TO pisuan_schema_migrations`（同名类风险：凡运行时名字派生自代码字符串的产物，跨改名代际迁移都要盘点）。
- **新栈数据卷隔离**：localized/docker/volumes 是 0.7 旧栈数据（Phase 6 数据去向的源，勿动）；0.8 新卷在 localized/docker/volumes-081（由 pisuan-081 的卷拷贝而来，内层 yuxi/ 目录已改名 pisuan/）。跨代际迁移的库须 ALTER 版本表。
- **镜像重标签示警**：yuxi 命名镜像可直接 retag 给改名栈用——镜像内烤的是依赖与旧名代码，运行时 bind mount（backend/pisuan:/app/pisuan）才是语义来源；烤内的 /app/yuxi 是死重无害。
- **Phase4 部署配方**：.env 端口段（API 5051/frontend 5174/pg 5433/redis 6380/neo4j 7475+7688/minio 9002+9003/milvus 19531+9092）+ SANDBOX_RUNNER_TOKEN（app-init 强制 ≥16 字符）+ PISUAN_ENCRYPTION_KEY；sandbox 走 `--profile container`（app-init 校验 sandbox_provider 连通，runner 不起 api 崩溃循环）。langfuse 关闭（栈未运行 + host.docker.internal 本机不通）。
- **管理员**：admin / Pisuan@081（superadmin，首跑 /api/auth/initialize 创建，登录端点 /api/auth/token 收 form-urlencoded）。
- **OCR 正式配置**：管理端 paddleocr_vl_local base_url=http://192.168.2.38:8111/v1（DB 持久化，跨栈拷贝保留）；宿主 llama-server 用 start_llama_server.cmd（已 0.0.0.0）。真实转写冒烟脚本在容器 /tmp/ocr_smoke.py（合成 PNG 31 字符 1.18s PASS）。

## P1 品牌门面恢复配方（2026-12-07，UI 回归修复）
- **根因**：B7 批只执行了组件级定制（对话框/docx/questionUtils/审批弹窗）；页面级（HomeViewV2/LoginView）、主题级（base.css×2）、品牌元数据（info.template.yaml）从未进任何执行批。Phase 4 部署前没核对 §4.5 批次表的 🟡/⬜ 项——阶段门检查必须以批次表为准。
- **旧版代码来源**：pisuan 仓 tag `archive/pisuan-custom-0.7-final`（完整 0.7 树）+ GitHub `archive/0.7-line` 分支（83b3442d4，force-push 前的 localized 旧线，已保全）。
- **移植适配点（0.7→0.8）**：`@/stores/user`→`@/modules/identity`、`@/stores/info`→`@/modules/settings/model/info`、`@/stores/agent`→`@/modules/agents`；0.8 infoStore 无 organization/features computed → 模板经 `infoStore.infoConfig?.organization` 读；0.8 agent store 无 defaultAgent → landing goWrite 统一 push /agent；初始化表单字段 `user_id`→`uid`（0.8 后端契约）；图标包同为 @lucide/vue 零改。
- **LoginView 嫁接清单**（0.7 版基底 + 0.8 功能）：协议同意门（双表单 + ensureAgreementAccepted）、登录锁定倒计时（423/X-Lock-Remaining → startLockCountdown）、OIDC 自动起播（tryAutoStartOIDC，checkOIDCConfig 需 return config）、MIN_PASSWORD_LENGTH、onMounted sanitizeRedirect。0.8 great-wall 主题图不带入，背景走 branding.login_bg。
- **base.css 合并策略**：0.7 文件为基底（其头注释即此策略）+ 手工并入 0.8 新 token（font-family/radius-control/radius-dialog/color-on-primary/color-text-inverse/shadow-popover + dark 的 color-scheme/shadow-popover/color-on-primary）——上游组件依赖这些，缺了上游页样式坏。
- **版本号 unknown 根因**：`yuxi/__init__.py` importlib.metadata.version("pisuan") 在烤着 yuxi dist-info 的镜像里查不到。热修=容器内 cp dist-info 改 Name 后 restart；持久修=localized 树重建 api 镜像（0.8 /info 端点整份透传 YAML，华宇内容零后端改动；{{YUXI_VERSION}} 占位符经改名链两侧一致）。
- 0.7 浏览器标题原文是 `EAI-FLow`（拼写照旧恢复，系用户品牌原文）。
- **⚠️ 改名链的 uv lock 是每轮必做步**：reset --hard 每轮把 backend/uv.lock 还原成 pisuan-custom 的 yuxi 条目（改名脚本 SKIP uv.lock 是设计使然），漏跑则镜像构建 uv sync --frozen 报 "Missing workspace member pisuan"。正确链序：fetch → reset → rename --apply → **cd backend && uv lock** → commit（lock diff 并入改名提交）→ push。镜像构建失败的 rc 判定注意：compose bake 部分服务失败也可能回 0，必须看日志的 ERROR 行与镜像 CreatedSince。

## P2 领域工厂前端移植（2026-12-07，批次实录）
- **落位**：apis ×12 平移；组件树 → modules/{domain-factory,eia-data,factory-core,regulation-library}/{ui,model}；19 个路由页 → pages/；路由 /domain-factory 树接 0.8 router（AppLayout + requireAuth，admin 页 requiresAdmin meta）。
- **三个断链坑（移植后活栈实测暴露，均已修）**：① 相对导入跨目录断（RegulationEnrichPanel './regulation_api' → ui/model 分置后失效；factory-ui.less 8 处 `<style src="../factory-core/">`）——**目录搬移必须全扫 `from './'` 与 `<style src=`**；② 0.7 独有 base.js 导出 `apiPatch`（上游 0.8 移除）→ 按 B7 先例最小增量补回；③ knowledge_api 的 `databaseApi` 旧名（0.8 更名 knowledge-bases）→ 嫁接兼容别名映射到 knowledgeBaseApi 同形方法。
- **弃用裁决**：ScheduledAgentsView/scheduled-agents 组件 0.7 版不迁——上游 0.8 原生自带（modules/agents/ui/ScheduledAgents.vue，AgentManageView 已内嵌）；RegulationLibraryView 0.7 已零引用（死代码），法规 UI 以 GeneralLayout 内 EnrichPanel 为准。
- **兼容确认**：queryApi.queryTest(kbId,query,meta) 签名两侧一致；MarkdownPreview/FileTypeIcon/dashboardCharts/time 均有 0.8 等价物直映射；图标包同为 @lucide/vue。
- EIA 工作台总览的大数字是组件内置兜底演示（标注「内置兜底/只读通道」），真实数据待 Phase 6 知识重导——不是数据错乱。

## ⚠️ 工厂前端权威源拓扑（2026-12-07 澄清，用户两次指正）
- **拓扑**：用户 11-30 前后把最新代码推 gitee（https://gitee.com/yogyoho/pisuan-know.git，master 分支）；D:\pisuan-localized 是从 gitee pull 的克隆（分支名 pisuan-localized）。**gitee/master ⊂ localized 旧线 83b3442d4**（D: tip 1b36eb56c 是 83b3442d4 的祖先）——三者权威序：localized 线终态 83b3442d4 > gitee/master/D: > pisuan-custom 0.7 archive 快照。
- **教训**：迁移移植前端时我取了 pisuan-custom 的 0.7 archive 快照（旧），用户两轮指正后先换 D:/gitee 态（仍缺 11-29 后工作），终态取 83b3442d4 才齐。**工厂前端/一切 localized 独有工作的移植源 = localized 仓自己的历史（83b3442d4 = github/archive/0.7-line），不是 pisuan-custom archive，也不是 gitee/D: 中间态**。
- 后端无此缺口：B1 换源时取的就是 localized 最新版（12-04），11-29 后端工作（泛化 schema 校验/图片预览路由/水文公式分类/OCR 直连修复）已含。
- D:\pisuan-localized 目录本身只读参考用，勿在其内开发；gitee 现已有重建后的 feat/attribution-shared-and-fields 分支（与 github 同步）。

## EIA 域 11 tab 走查结论（2026-12-07）
- **11/11 全过、零修复**（对比通用域 8 处修复）：EIA 面板走 eia_*_api 标准链 + 组件内置兜底库（样本语料 33 份/样本实体 34 个/standards_index 62 条/抑制名单 7 条种子/13 章备料族/公式参数含 bug-4218 回归点/范式 md+句式 catalog），资产链在 0.8 完整。coal-eia-writer 技能包挂载→paradigms/forms 资产投影正常。
- 内置兜底数据是设计行为（标注「只读通道/内置兜底/样本」），真实数据待 Phase 6 知识重导——勿误判为 mock 污染。
- 侧栏知识工厂入口在 AppLayout.vue（导航定制不在批次清单的另一处 AppLayout 级遗漏），已按 0.7.3 原样回归（Layers 图标 + activePaths + 进厂自动收起/离厂展开）。

## 对话页 Word 编辑器（docx_live）与 WorkBuddy 研究拓扑（2026-12-08）
- **docx_live 工件现状**：后端全量接线（/api/docx-live/* 路由已挂 + 4 个 agent 工具经 extensions/tools/builtin 注册）；前端三件套（DocxLiveEditor.vue / docxLivePanel.js / docx_live_api.js）已迁入 pisuan-custom 但**尚未挂载**——SessionThreadView 只有 SlotFormDialog/TemplateRecommendDialog，编辑器组件与 docxLivePanel.js 均零引用（迁移计划「挂载点后续提交重放」只完成了两个对话框）。bug-4234（docx_live_api.js 混用 getApiAuthHeaders 违反 identity 边界）待修。
- **寻址哲学差异**：docx_live 刻意选「段落索引 + 段级乐观锁 + 结构性操作全量重置 revs」并明确弃用 WorkBuddy 的「UTF-16 字符偏移」（ops.py 头注释有论证：docx run 碎片化使偏移脆弱，报告写作单元是章节段）。对齐工具面 ≠ 照搬寻址方案。
- **WorkBuddy = EAI**：editor_sdk.exe（209MB C++64，腾讯文档内核，127.0.0.1:39099），/localapi SSE 协同流（isSelfEcho / $aiChangeHighlight / 50 版断帧 resync）+ /mcp 217 工具（doc 65 / slide 84 / sheet 60 / file 8）；主进程有租约仲裁、外改守卫、保活池。逆向研究区：C:\workspace\file-editor.zip（= D:\eai\work\eai-doc-editor-re 快照；REPORT.md 71k 字 + full_dispatch_map.md + cleanroom-docmcp 原型）。
- **平替已接入且已长大**：部署版引擎自报 `eai-doc-engine 0.1.0-t1`（health: stage=T3-sheet+delta, tools=204）——doc 72 / sheet 64 / slide 60 / file 8，doc、sheet 两族已超 WorkBuddy（65/60），slide 缺 24（批注/备注/节/图片/文本框类）。save_file 落真实 OOXML（doc→.docx / sheet→.xlsx），open_file 的 .docx 导入仍是「轻量模型」简化语义；get_pool_status 含每编辑器 version（可轮询检变更）；AI 撤销（doc_undo_last_ai_edit + doc_list_recent_ai_edits）内建。**无 SSE 推送通道、无鉴权**（LAN 裸奔，必须走后端代理加 pisuan 鉴权）。zip 里的 16 工具 cleanroom 是 12-06 快照，已过时。
- **集成前提**：引擎 open/save 的 file_path 是 192.168.2.35 宿主机路径（相对路径锚定其 DOCDATA）——pisuan 侧文档如何到达引擎（共享挂载/传输/引擎补 URL 读入）是未决前提。
- **用户目标（2026-12-08）**：office 编辑器工件与 WorkBuddy 编辑器功能对齐；路线分叉（docx_live 内扩工具面 vs agent 走 MCP 平替 vs 双轨）已列 Trade-off 交用户裁决。

## ✅ 后端单测正道定版（2026-12-07，取代旧 24 条伪影基线）
- **配方**：`docker run -d --name form-test-localized -w /src -v <backend>:/src:ro --entrypoint sleep pisuan/form-test:deps infinity` → `docker exec ... sh -c 'cd /src && PISUAN_USER_DATA_DIR=/work/user-data PISUAN_RUNTIME_DIR=/work/runtime /work/.venv/bin/python -m pytest test/unit -m "not slow" --continue-on-collection-errors -q -p no:cacheprovider'`。**关键：cwd 必须是 /src（包根）**——workdir 偏移会让子进程导入测试假失败、源码扫描测试（boundary/loguru 契约）落空假通过。
- **localized 树正道基线：4458 passed / 132 skipped / 0 failed / 3 errors**（3E=OpenCV libxcb 容器环境项，真环境问题）。旧"24 条环境失败基线"（14F+10E）整组为旧道伪影，作废。
- 正道暴露并已修的真违规：domain_factory_service % 占位符、graph_builder exc_info×2（loguru 契约）；品牌模板测试按华宇契约 [pisuan-custom] 适配。
- e2e 道（同日打通）：Windows 宿主不可跑（os.O_DIRECTORY）→ **api 容器内**：`nohup python -m test.support.openai_replay_server --port 8765 &` + `OPENAI_REPLAY_URL=http://127.0.0.1:8765/v1 TEST_BASE_URL=http://localhost:5050 E2E_USERNAME/PASSWORD pytest test/e2e`。
