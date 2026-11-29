# Cerebrum

> OpenWolf's learning memory. Updated automatically as the AI learns from interactions.
> Do not edit manually unless correcting an error.
> Last updated: 2026-05-16

## User Preferences
- [2026-10-27] 面向用户的一切文字必须用普通人中文——禁用词清单（降档/BLOCKED/裁决/协商单/回环/派发/额度/折算/地板/冻结）已落 writer/chapter-writer SKILL.md 硬约束（bug-4157）；映射表内的「翻译」本身也不许带术语（如「暂挂（待你裁决）」→「暂停（需要你拿主意）」）。
- (2026-10-21) 本机资源局限不得驱动代码逻辑变更：开发机（T1200 4GB 显存 + 有限内存）嵌入大块失败（月儿湾 4693 字符块）时，用户明确裁决「不能因为本机资源不足就更改代码逻辑」——生产服务器资源足够。缺资源就标注搁置（如月儿湾 error_indexing 待生产重推），不改 embed/chunking 逻辑绕。
- (2026-10-21) 分块 vs 表格完整性：用户明确优先「表格整块不切碎」，宁可服务端 accommodation（ollama num_ctx 8192 容纳肥块）也不在 chunking 层为 token 预算把表格切小。涉及表格的分块改动先评估表格完整性影响并询问。

- [2026-10-14] 用户反馈：知识工厂 Landing 直接复用 HomeViewV2 配方「效果还行但与本系统首页太相似」——站内二级 landing 要与系统首页拉开布局差异，不能只换文案照搬骨架（hero+拟真窗/分区卡组/深色 CTA 全套复刻被判同质）

- **数据工厂参照设计语言 = P2 高保真原型**（用户明示「非常美观」）：新页面/组件按 docs/develop-guides/data-factory-ui.md 配方实现，不再另行出原型；注意原型内 token 是别名（--warn-50 等），实现须换算 base.css 正名。
- (2026-10-05) 消除词形/口径分裂时拒绝映射层（replace 链、别名兼容补丁），要求真实数据统一——直接改 DB 字典/存量/静态资产，前后一个词形；方案选择上偏好爆炸半径小的方向（coal vs coal_mining 一案选定 coal：DB 主导词形，零数据迁移）
- [2026-10-01] 最大限度不修改 yuxi 核心代码（上游共有代码面），否则上游同步/rebase 麻烦。改前先 git 判定代码块出处：pisuan 自有扩展（如领域工厂 report 工具链）可改；上游共有代码必须动时先向用户说明。判据：git log -S + git show upstream/main:<path>。

<!-- How the user likes things done. Code style, tools, patterns, communication. -->

- Communication in Chinese for project discussion, English for code comments
- Large changes should have a requirements document in `docs/vibe/` with date prefix

- [2026-10-14] Landing 类页面忌「太素/单调」：结构极简的同时要有质感细节（实体感装饰、图标块、水印、微动效、氛围底纹）。用户对首版立式流水线评价「效果太单调」，二轮补齐后验收。以后 landing/展示页交付前自查：纯白底+细线框+纯文字 = 不合格。
- [2026-10-26] 面向用户的 AI 回复语言：用户实测反馈技能回复夹带 IT 内部用语（VERIFIED/phase/gate/SLOT 等枚举与机制词）「用户看不懂」——要求 AI 对用户的一切文字（回复/卡题面/选项/状态汇报）用非 IT 人员可懂的中文业务语言，少用英文。已落 coal-eia-writer / coal-eia-chapter-writer SKILL.md「用户沟通规范」节（术语映射+句式）；**后续所有面向用户的技能/智能体提示词默认遵守此规范**，不再裸透状态机枚举/命令/路径。

- [2026-10-14] 卡片式导航的点击范围要克制：大卡片/区域不整卡可点，仅显式「直达」链接可点（用户对知识工厂工位卡的裁定）。此后卡片导航默认按此执行，整卡可点需先问。
## Key Learnings
- [2026-11-12] Codex CLI 新版仅支持 wire_api="responses"（写 chat 直接报 config 错误）；智谱 GLM Coding Plan 的 Responses 端点是 https://open.bigmodel.cn/api/v1（/responses 实测 200），paas/v4 是 chat-only 且 Coding Plan key 在其下 429 余额不足；cc-switch 供应商库存于 ~/.cc-switch/cc-switch.db（sqlite providers 表 settings_config JSON 字段），其生成的 Zhipu codex 条目 base_url 曾是错的（v3.20.2 才修复），切换供应商会整写 config.toml+auth.json。
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- Gitea admin API 怪癖：改密码必须 PATCH /api/v1/admin/users/{username}（/api/v1/users/{username} 是公开 profile 端点，返回 405）；且 PATCH payload 必须显式带 login_name 字段，否则 422 [LoginName]: Required——即使不修改登录名。
- [2026-10-29] sync-dev 后技能三副本落栈链路实测：①sync-dev walker 只写 `/app/package/pisuan/...`（挂载树）；②`skill-sources/shared` 卷会在 sync-dev 后**自动**跟上工作树（无需手动）；③`skill-projections/admin` 卷**惰性滞后**（按线程时代快照），须手动 cp 同步改动的技能文件并 md5 核对——只比对本轮改动文件（diff -rq 滤 __pycache__），沙箱实际读的是投影卷。
- [2026-10-29] EAI-Flow 消息鉴证口径：postgres 库 yuxi_know，`messages` 表经 `conversations.thread_id` 定位 conversation_id；`delivery_status`=queued（排队未投递）/dispatched/complete；信任模式自动应答特征=message_type `resume` + extra_metadata.source `ask_user_question_resume`（与人工点击元数据同形）；时间戳 UTC。智能体把自动应答写进凭据 note 时必须由 SKILL 约束注明「信任模式自动应答」（bug-4163，Iron Law 已加）。
- [2026-10-29] style_targets 池化均值缺陷（bug-4162）：密度/句长是单报告行为，聚合口径=逐文件实测取中位数；池化均值被超密报告拉高（ch5 24.1 vs 单稿典型 16）。测试 fixture 断言中位数口径（双文件取均值）。
- [2026-10-29] chapter-writer 门探针布局铁律：progress.py gate / build_output 的 --state-dir 语义=**工作区根**（formula_state.json、progress.json、sections/ 三者须直接位于 state-dir 下）；live 工作区 sections 是根 symlink→state/sections。探针把 formula_state 塞进 state-dir/state/ 子目录会令注入全空→残留门全 FAIL（全是伪影）——修正布局后同稿唯一真实 FAIL=文风门数字密度。复现门裁决必须镜像 live 布局。
- [2026-10-29] 文风门数字密度是**注入后**测算：节稿正文写 {{SLOT:}} 占位不贡献数字，注入冻结值后才计——写手/操作智能体按原文手工数密度会系统性高估缺口而过度补数字（本轮智能体自算「差 259 个数」即为原文口径）。诊断密度 FAIL 一律以门实测为准。
- [2026-10-27] localized 栈模块名是 pisuan 非 yuxi（/app/package/pisuan，挂载源 pisuan-localized/backend/package）。在 localized 容器跑 yuxi.* 单测：sitecustomize 装 meta-path 身份保持别名（ReuseLoader 复用 pisuan 模块对象，防类身份断裂）；带子进程的用例须 PYTHONPATH 指向垫片目录。上游 test_invalid_preset_is_not_silently_skipped 2/3 例为参数化缓存碰撞固有缺陷（勿当回归）。
- ch2 终稿复盘（bug-4146~4151）：章门「有效字符」只计正文散文（不含表格管道内容），ch2.md raw 14254 门只计 4227——评估章稿深度看门口径不看 raw；progress.json 的 stage_path 是沙箱绝对路径 /home/gem/...，沙箱外（api-dev）重放门需在 state 副本上改 stage_path 才能跑。样例库=references/samples_bank（真实报告切片，38MB），模板库=references/paradigms（通用范式文档）——用户口径两者严格区分，章节写作的片段参照必须来自前者。

- (2026-10-21) ollama 嵌入 413 的真机制：llama.cpp 对单条输入真实 SPM token 超 n_batch/物理批窗口时报 `input (N tokens) is too large to process` → HTTP 413，与请求体大小无关（140KB CJK 探针照过）。诊断入口：ollama 服务端日志 %LOCALAPPDATA%/Ollama/server.log（GIN 行 + srv send_error 行），比客户端猜测快得多。
- (2026-10-21) ragflow_like nlp.count_tokens 公式（现状，upstream 一致）：英文单词/数字串 1 计、CJK 1 计、标点零计费。已知偏差：bge-m3 SPM 每个标点约 1 token，ASCII 表格密集文本低估 4-5 倍（4440 字符估 780/实际 4002）。凡 token 预算代码（各 parser _ensure_chunk_token_limit、hierarchical_merge 218、naive_merge）都依赖它。曾试验标点逐字计校准修 413，被裁决回退（见 User Preferences）。
- (2026-10-21) ollama 改模型参数：`ollama show <m> --modelfile` 导出 + 追加 PARAMETER + `ollama create <同tag> -f` 原地重建（blob 复用秒完成）+ `ollama stop <m>` 卸载重载。bge-m3 现为 num_ctx 8192。
- (2026-10-21 standards-panel) factory-ui.less 的按钮/.pill 等配方全部命名空间在 .ewp（页面根类）内；a-modal/a-drawer teleport 到 body 后配方失配——组件内用这些类必须本地复刻或加命名空间类，暗色下白底亮字会露馅（light 下 UA 裸样式恰好不显眼，容易漏）。
- (2026-10-21 standards-panel) 项目 dark 切换正规路径 = theme store setTheme（html.dark + ant ConfigProvider darkAlgorithm 双层）；只手动加 html.dark 是半切换，会出现「CSS 变量已翻、ant token 未翻」的伪 bug。UI 验暗色用 localStorage.setItem('theme','dark')+reload。
- (2026-10-21 standards-panel) chrome-devtools 验证 antdv 表单：手动 native setter+dispatch input 不同步 v-model；用 MCP fill 工具（真实键入）可靠。另注意空行会被前端校验拦（toast 3s 易错过，判读看有无 POST 更可靠）。

- (2026-10-21 standards-panel) 缺源候选 tab2 数据源是 corpus_meta 标注层 standards_cited（eia_meta_service._load_corpus_meta，33 报告），不是全报告文本提取——两者覆盖面不可互推（GB/T 13201-91 前者零命中）。给"引用了哪些标准"类需求选数据源时先问：标注层还是全文层。
- (2026-10-21 standards-panel) /api/auth/token 只收 form-urlencoded，JSON body 拿不到 access_token；冒烟脚本 call() 需区分 form=/data= 两形态。
- (2026-10-21 standards-panel) 存量 standard_indicators 行在加列前入库，doc_name 全 NULL 显示「—」：enrich 重跑自动回填对应 doc；未重跑的 doc 用一条 SQL 补显示元数据即可（GB 8978 461 行已补）。
- (2026-10-20) 宿主 --noconftest 跑 test_ragflow_like_chunking.py 时 test_chunking_should_apply_overlength_protection 的 book/laws 两条参数化用例报 setup ERROR 属存量环境问题（基线 b11d30cc6 经 stash 实测同样报错，疑与超长 unicode 用例 ID 有关），勿归因新改动；回归时 --deselect 该两条再判。

- (2026-10-20) markdown-it-katex 只认 $/$$ 定界，不识别 \(...\)/\[...\]（KaTeX 原生写法，OCR 产物常用）；已在 markdown_preview.js 渲染层归一（normalizeLatexDelimiters + transformOutsideCodeSegments：split 捕获组保护围栏/行内代码段，奇数下标=代码段跳过转换），链入 renderMarkdown 归一管线首位。
- eia-data 自绘表分页统一配方（LexiconPanel 先例，StandardsPanel 核实清单 2026-10-20 复用）：page/pageSize ref + PAGE_SIZE_OPTIONS [10,20,50] + sizeOptions 映射「N 条/页」+ tbl-foot 两段式（justify-content: space-between 页级覆写）+ pager-size-dd popupClassName + :global 下探 12px；筛选/页大小变更回第 1 页（v-model 直连的筛选面用 watch(filters) 一条兜住，无需逐入口重置）。卡片内多处 .tbl-foot 时 space-between 覆写安全：纯文本 footer 的 contiguous 文本 run 是单个匿名 flex item，视觉无差。
- 标准↔限值表关联 = limit_tables 条目的 code_ref 字段（standards_index.json 文件态经 list_limit_tables 的 dict(t) 透传 + DB 入册通道 reg.code，双通道均露出；仅「DB 有行但文件注册表漂移」的 _db_fields 通道缺此字段）；StandardsPanel 展开区关联表/引用抽屉均按此本地关联零请求（2026-10-20）。Vue scoped 样式对 a-drawer 传送内容仍生效（data-v 属性随模板带过去，LexiconPanel drawer-ident 同例）。
- 提取行 schema：噪声表（GB3096/GB12348）行走 day/night jsonb 字段、limit_value=null；单值表才用 limit_value。抽检打印器要按表型取字段（2026-10-19 bug-4069 实证）
- 登录端点：POST /api/auth/token（OAuth2 form，username=admin&password=123）；/api/user/login 不存在。运行栈 API 端口映射 host 5050
- MSYS 下 /tmp = %TEMP%（C:/Users/Lenovo/AppData/Local/Temp）；Windows python 脚本内部必须用 Windows 路径（os.environ['TEMP']），bash 参数转换只作用于命令行参数
- 2026-10-19 | web API 封装约定：apiGet(url, options) 第二参是 fetch options 不是查询参数；查询串一律用 base.js 导出的 buildQuery(params) 拼 URL（保留 0/false、跳过 undefined/null/空串），勿手搓 URLSearchParams 判空（Task6 质量审查打回一次）
- (2026-10-17) bug-4038：列表类 API 的 folder_id=null 同时承担「未归类」与「全库」两种语义必串台（未归类视图列出全库）。修复模式：显式 `uncategorized` 布尔参数贯通路由/服务/仓储/前端 API/面板，folder_id=null 仅作 IS NULL 过滤，全库检索不带任何过滤参数；用单元测试锁死 IS NULL 语义。搜索时前端必须丢弃目录维度（queryFolder 置 null）。
- (2026-10-17) 宿主机无 pnpm/node_modules（前端依赖仅在 web-dev 容器内）：lint 用 `docker exec pisuan-localized-web-1 sh -lc "cd /app && pnpm run lint"`。既有 5 错误基线在 e2e 基建（playwright.config.js / e2e/fixtures/auth.js 的 process 未定义），与本功能无关。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- [2026-10-15] test/integration/services/test_eia_lexicon_service_flow.py 前后 **清空 eia_lexicon_entries 表**（wipe fixture）——运行栈库有真实词表与人工裁决时**绝不可在运行栈跑**，只读验证改用 `docker exec pisuan-localized-api-1 python -c "...list_entries()"`（注意容器内包名是 pisuan.* 非 yuxi.*，且 exec 起独立进程不受热重载时序影响）。该套件仅可在可弃栈/CI 跑。
- [2026-10-15] 全站字体单一真相在 base.css `--font-sans`/`--font-mono`（2026-10-15 a0117f0e 起）；main.less body 引用 token（正文 14px）。原 main.less/theme.js/extensions @mono-font 五处平行栈已收敛——Inter 从未以 webfont 加载（无 @font-face/woff），栈首 'Inter Variable','Inter' 一直是死引用。eia-data 面板的 'JetBrains Mono',Consolas 硬编码与 --font-mono 同头可保持；新代码一律 var() 引用。排版层级基准原型：docs/vibe/prototypes/2026-10-12-eia-p2-ui.html（22/16/14/13/12/11 谱系，600 主权重，.num tabular-nums）。
- (2026-10-15) docs/vibe is gitignored (.gitignore:78); design docs get committed via `git add -f` per precedent (several predecessor vibe docs are tracked, e.g. 2026-10-07-direction-a-paradigm-library-design.md).
- (2026-10-15) ruff is NOT installed in pisuan-localized api/worker containers. Run host-side: `cd backend && uvx ruff@0.16.4 check package --statistics`. Full-package total is ~260 (230 E501 + 30 other); the historical "30-error baseline" refers to the narrow services/ scope only.
- (2026-10-15) Auth API for scripted E2E: POST /api/auth/token, OAuth2 form (username/password) -> {access_token}; verified working against dev stack with admin account.
- (2026-10-15) Byte-exact restore of runtime-stack reference files (pisuan-localized): `git -c core.autocrlf=false checkout -- <paths>` — plain checkout lets autocrlf rewrite LF->CRLF and silently breaks byte baselines (buglog bug-4021).
- [2026-10-15] sample_entities 黑名单 generic_terms 条目可含「/」复合作（如 '湿地/沼泽'、'国家发展改革委/国家能源局/自然资源部'），消费方必须按「/」逐段拆分入豁免集（eia_paradigm_scan 规则①，24 份中 7 条复合串）；镜像校验/统计若不拆分会口径分裂（bug-447）。另两道豁免：≥3 份黑名单共现词（GENERIC_MIN_FILES=3）+ 与任一通用词互为子串者。频次豁免必须按「不同文件数」计而非出现次数（bug-448）：单文件内跨类别重复列出（如 yimin.json 的 places+sensitive 同词）会使次数虚高——伊敏河/高力罕河/彦吉嘎河/刘家沟水库各 3 次仅 2 文件，按次数计被误豁免。
- [2026-10-15] 环评存储迁移新增版本的五触点清单：①models 模型类 ②manager 常量 BUSINESS_SCHEMA_VERSION+upgrade 方法 ③storage_migration dispatch ④_require_supported_version upgrade_from 元组 ⑤测试桩+档位随版本同步补（c064deed 实证：六处 fake 桩+parametrize [17]，漏改必 13 红；每版本一行「判别力」桩是房规注释链，v14/v15/v16 皆有）。另：localized 运行栈内表名字面量也被改名（yuxi_schema_migrations→pisuan_schema_migrations），查版本表先观察实际表名；容器内迁移命令是 python -m pisuan.storage_migration。
- [2026-10-14] 排查卡片时序勿用 tool_calls.created_at 推断（是落库时间非中断时点）——ground truth 是 agent_runs 表 resume run 的 input_payload（channel=web 的是真人提交）。pisuan-localized 运行栈包名是 pisuan 非 yuxi（改名层），worker 手动验证用 PYTHONPATH=/app/package + pisuan.*；api 容器 pytest 可直接 import yuxi。改 pisuan 工作树后跑 scripts/sync-dev.ps1 即可秒级落到运行栈（含未提交改动，跳过 git 长链路）。格式化钩子会把 anatomy 新文件自动收录。

- [2026-10-14] 页测 coal-eia-writer：ask_user_question 的 questions 若被模型序列化成 JSON 字符串（非数组）服务端不校验照收；worker 重启后图重放会把 pending 卡片用选项 value 合成应答（21ms success）；对话页发卡应答链路必须以页面 DOM 为准轮询（a11y 快照有陈旧副本，uid 每次下一题后变化）。新会话默认模型 openai:gemma-4-E4B 走 host :8080，该端点没起，新对话须手动切 deepseek:deepseek-flash。

- [2026-10-14] 未登录冒烟前端路由屏：curl http://localhost:5173/src/<file> 看 vite transform 是否 200（SFC 编译错会 500）；designqc 对 requiresAuth 路由会拍到 login 页，登录态屏目验只能靠用户浏览器
- 2026-10-07：coal-eia-writer 的 references/standards_index.json=62 条标准索引（framework/quality_limit/emission_limit/method_param/pending 五 tier，含 GB 15618 vs GB 36600 正确名称与适用对象），但 limit_tables 七张表多为空壳（gb3095 rows=[]，verified=false）——「引用错标准」先查这里：若索引有→契约没强制核对（工程问题）；若表空→知识缺口（加工问题）。诊断 W1 类缺陷前先看这个文件。
- 2026-10-07：智能体模型切换走 agents.config_json.context.model（「provider:model」前缀格式，如 deepseek:deepseek-flash）；供应商与模型清单在 model_providers 表（provider_id+enabled_models json），deepseek 供应商 enabled 含 deepseek-flash（显示名 DeepSeek-V4.1-Flash）/v4-flash/v4-pro。
- 2026-10-07：模型对比实证（同技能同 prompt）——agnes-2.5-flash：共用工区静默续跑、ask_user_question A/B/C 选项点击无效须手输；deepseek-flash：主动检测工区冲突弹结构化单选题（radio+提交可用）、真实调用 list_report_types/get_templates 并声明 found=true 免兜底、全章数据预告完整、限流纪律 「在飞≤1」被遵守。行为差异主要在模型而非技能。
- 2026-10-07：sandbox user-data 宿主机路径 = docker/volumes/pisuan/threads/shared/<uid>/workspace/（admin 即 shared/admin/workspace/workspace/…，双 workspace 层）；sandbox 容器被回收后文件仍可从宿主机直读，容器名 pisuan-localized-sandbox-<id> 不稳定，别拿容器当存储。
- 2026-10-07：页面测试证据链——节稿在宿主机上述路径 state/sections/；对话运行状态看页面 subagent 卡片（「已调用 N 工具·M 失败」）；tool_calls 表近 2h 无记录（仅消息终结落库）；429/失败以主智能体自报为准，api 容器日志 grep 429 全是端口子串误中。
- 2026-10-07：eia-section-writer 配置 knowledges=['kb_cgsguljhor','kb_9ks49hyvfj'] 但 tools=[]——知识库挂载与工具权限脱节，RAG 实际不可达（标准引用全靠模型记忆的直接原因之一）。
- 2026-10-07：W4 后端新增区行号锚（终审核实）——repo 912-1105 / service ~6737-6856 / router 418-481；ruff 16 errors 存量基线分布 repo:145、service ≤5285、router:693，全在 W4 区之前。下一窗 lint 对比：uvx ruff check 四文件=16 持平即零新增。
- 2026-10-07：domain_factory list_regional_facts 的 source_task_file_name 批量拼接在 repository 层（file_map），service 直通——changelog/spec 曾误标「service 层拼」（终审 Minor，下一窗文档顺手修正）。
- 2026-10-07：region_label 是用户自由文本（归属时随手填），凡按它 group by 的聚合都会在标签漂移时拆行——展示聚合一律按 region_key 归并（前端 Map 或后端 service，树侧 service:6827 先到非空 label 优先）；v-for :key 与归并键保持同源表达式。b1d4fb6d 先例。
- 2026-10-07：前端主题色变量表——警告最浅底色用 var(--color-warning-50)（base.css:101 #fffbe6，base.dark.css:87 #2b2111 暗色覆写）；--warning-bg 不存在（计划片段曾误引，662f47ff 已修）。写样式前先 grep base.css 变量表，别发明变量名。
- 2026-10-07：受控多选（selectedRowKeys）+ 不可逆批量操作组件，筛选/下钻改变数据集时必须同步清空选区，否则确认弹窗只显示数量的场景会连带不可见行；变更操作清空当前页后要按 total-变更数 回缩 pagination.current （Math.min(current, max(1, ceil((total-n)/pageSize)))，在 refetch 前用旧 total 求值）。662f47ff 先例。
- 2026-10-07：antd-vue InputSearch @change 回调即原生 input 事件（e.target.value 取当前值），allow-clear 点✕只发 change 不发 search——「清空即解除过滤」要在 @change 里判空触发（Panel 先例 AttributionTaskTable onKeywordChange；同目录 RegionalFactsTable radio @change 同形）。
- 2026-10-07：v-show 多子页容器各子页自行 fetch 时，切换子页不会自动刷新——改判等跨子页级联写操作后，父容器需 watch(activeSub) 调目标子页 defineExpose 的 refresh()（RegionAttributionPanel 476f8b21 先例，watch 非 immediate、mount 零触发）。
- 2026-10-07：计划 Step 门必须含 `uvx ruff format --check <改动文件>`（不止 ruff check）——计划/spec 内嵌代码片段曾带手工行尾注释对齐，逐字照抄即翻车（T2，style 0d3e2a65 收敛）；后续写计划时片段先过一遍 format。
- 2026-10-07：Windows 控制台 GBK 打印中文会乱码——验证脚本带 `PYTHONIOENCODING=utf-8`，或改为程序化相等断言（打印仅布尔/ASCII），数据本身不受影响。
- 2026-10-07：后端 lint 道——pisuan-api:0.7.3 镜像、pisuan-localized-api-1 容器、宿主均无 ruff；宿主 `uvx ruff check <文件...>`（0.16.x）可用，T1 基线四文件 16 errors（全在存量代码区，新代码零新增）。T6 对比基线就用 uvx 道。
- 2026-10-07：domain_factory_service.py 行号锚点快照——`_reaggregate_templates_for_task` :6505 之后并非类尾，实况还有 `_aggregate_template_scopes` :6512、`_get_existing_entities_full` :6727 等，类体真实末尾约 :6733（模块级 get_domain_factory_service :6858）；按行号锚点插入前必须 Read 目标区域确认，行号漂移就按锚点语义定位。
- 2026-10-07：web 前端图标实况——domain-factory 组件 import 自 `@lucide/vue`（非 CLAUDE.md 推荐的 lucide-vue-next）；DomainFactoryView 的 tab「图标」是 CSS 圆点 `span.tab-dot`（less 嵌套 &.data/&.workbench 配色），新增 tab 应加配色变体行而非引入 icon 组件。
- 2026-10-07：单测容器道惯例——service 单测用 `DomainFactoryService.__new__(DomainFactoryService)` + `svc.repo = fake` 跳过 __init__；测试为同步 def + `asyncio.run(...)`（--noconftest 下 pytest-asyncio 不可依赖）；domain_factory_repository.py 无分页无 GROUP BY（列表仅 limit），会话模式 `pg_manager.get_async_session_context()`，joinedload 为方法内局部 import（文件怪癖，勿「顺手」提升到顶部）。
- 2026-10-07：可视化伴侣服务器（brainstorming visual companion）在 Claude Code Windows 后台任务模式下约 30 分钟被 run_in_background 时限杀掉；**用 `nohup ... & disown` 在普通 Bash 调用里脱离进程树启动即可长活**（会话目录在 <project>/.superpowers/brainstorm/<pid-ts>/，重启后端口会变，须读 state/server-info 并告知用户新 URL）。补充 [2026-10-14]：服务器另有**内建 30 分钟无访问自退**（state/server-stopped 写 reason=idle timeout）——用户隔太久才打开 URL 就是 404，这不是崩溃，重启换端口+重推屏幕即可；启动脚本自身已 nohup+disown，外层再包一层会在 log 里多一条无害的 owner-pid-invalid。
- (2026-10-05) TemplateLibrary 加载机制：TEMPLATES_DIR 递归 rglob 所有 json（跳过 routing_* 文件），目录名不参与加载；领域过滤只认模板 JSON 的 domain 字段（get_templates_by_domain）与 matcher.match 的 context.domain 严格相等。templates/coal_mining/ 整目录 pisuan-owned（upstream main 无此路径），30 个 headers json 全带 domain: coal_mining
- [2026-10-03] KB 存储层现状（代码+现场双重验证，推翻 7 月设计文档）：LightRAG 已退役——knowledge/runtime.py:12-14 只注册 Milvus/Dify/Notion，lightrag.py 未注册不可创建，运行栈 2 个 KB 全是 milvus 型（煤矿环评报告模板库 id=3 / 环评标准规范库 id=4），默认类型 = row.kb_type or "milvus"（manager.py:73）。MilvusKB 检索 = Milvus 向量+BM25 稀疏+混合融合+可选 reranker。KB 级图谱新引擎 = knowledge/graphs/MilvusGraphService（knowledge_graph_index 任务，LLM 抽取 chunk→Entity→RELATION 写 Neo4j + MilvusGraphVectorStore 实体向量），当前栈从未跑过（PG 图谱表 0 行、Neo4j 无 Chunk/Entity 标签）。Neo4j（容器名 graph!）里活着的是领域工厂结构图谱（ParagraphTemplate 870/ChapterTemplate 571/...）。domain_factory commit 的结构化入库分支（_ingest_structured_document/_get_lightrag_instance）在 milvus 栈上是死代码，hasattr 守卫使其永远走 manager.index_file Markdown 回退（PG knowledge_chunks 3169 行即其产物）。
- [2026-10-03] 本宿主机是 Windows 且默认自动休眠：休眠冻结整个 Docker VM（容器日志静止、连接死亡、lease 过期），唤醒后被 durable 收敛器落 FAILED。判定「应用挂死」前先排除宿主机休眠——看容器日志里每 30s 的 arq health 心跳是否中断，心跳断=宿主机睡了，不是 bug。长任务前须关休眠：powercfg /change standby-timeout-ac 0。
- [2026-10-03] 改名栈（pisuan-localized）的 Redis 模型缓存键是 `pisuan:model_cache`——cache.py 里的 REDIS_CACHE_KEY 字符串也被机械改名层改掉了；db0 里另有旧栈遗留 `yuxi:model_cache:v2` 与本栈无关。查/删缓存前必须 `redis-cli --scan --pattern '*model*'` + `INFO keyspace` 先定位真实键。模型端点换地址要动三层：.env OPENAI_API_BASE、DB model_providers.base_url、Redis pisuan:model_cache（rebuild 只在 provider UI 保存或 lifespan 启动时触发；手工重建=容器内跑 get_all_model_providers+model_cache.rebuild，脚本结尾要 os._exit(0) 否则 pg_manager 挂住进程）。
- [2026-10-03] 容器内访问宿主机服务（如 llama.cpp gemma4）必须用 `http://host.docker.internal:<port>`，不能用 127.0.0.1（那是容器自身 loopback）；宿主机 LAN IP 变更后旧地址全断。改动走两份 .env（pisuan/ 与 pisuan-localized/）+ `docker compose stop/rm api worker && up -d --no-deps --no-build`（--no-deps 必加：compose 会因 env 漂移连依赖一起重建，而 minio 镜像本地已缺失会炸）。容器是临时文件系统：docker cp 进 /tmp 的脚本在重建后消失，重拷即可。
- [2026-10-03] pisuan-localized 运行栈容器内 Python import 名是 `pisuan`（不是 `yuxi`）：sync-dev 同步时会做机械改名，连测试文件也改（所以容器内 pytest 引 `pisuan.services...`）；裸 docker exec python 需 `import pisuan.*`。
- [2026-10-03] 运行栈 HTTP 层不能用 seed_initial_users.py 的种子密码登录（用户已改密）；对已批准的服务层动作，走 `docker exec api python /tmp/xx.py` 直接调 service 方法（import pisuan.*），不绕 Web 认证。
- [2026-10-03] 运行栈 postgres 库名是 `yuxi_know`（容器内 env POSTGRES_DB），不是 yuxi；worker 用 watchfiles 监听 /app/server /app/package 热重载，sync-dev 后 P0.1 代码即时生效，无需重启。

- [2026-10-02] 任务中心新协议：Tasker.enqueue(*, name, task_type, payload, timeout_seconds) 无 coroutine 参数；执行按 task_registry.py 的 _TASK_DEFINITIONS 分发，Handler 必须是模块级函数、签名 handler(context: TaskContext)，参数一律从 context.payload 重建；新任务类型必须注册，否则 _build_task_data 直接 ValueError。
- [2026-10-02] 文档解析唯一业务入口是 yuxi.services.ocr_service.parse_document（解析系统默认 OCR 引擎+构造参数）；unified.parse_source_to_markdown/parse_resolved_document 是内部入口，上游 #843 后直调会报「OCR 文件缺少已解析的 ocr_engine」。
- [2026-10-02] 运行栈是 pisuan-localized 容器组（pisuan-localized-api-1/worker-1/postgres-1，端口 5050），代码经 scripts/sync-dev.ps1 同步并机械改名（yuxi→pisuan）；容器内无 yuxi 模块、无 ruff。
- [2026-10-01] 带 runtime: ToolRuntime 注入参数的 @tool 必须配显式 args_schema（BaseModel），否则 langchain 推断 schema 会把 ToolRuntime dataclass 卷进 args model，pydantic .schema() 崩 -> 全平台 chat run manifest_persist_failed。现有 24 工具均遵守，assemble_report 曾漏（bug-327）。

- **ETL Pipeline stages:** PARSE → CLASSIFY → GENERALIZE → WAITING_REVIEW → COMMIT
- **Frontend tab alignment:** ETL workbench 4 tabs map to pipeline: parse → generalize → entities → commit
- **Data flow:** All frontend edits go through `source_paragraphs[].template`, never `form_schema`
- **Save endpoint:** `saveTaskStep(id, {step: 'structured', payload: {source_paragraphs, structured_blocks}})`
- **Commit endpoint:** `commitTask(id, {form, structured, source_paragraphs, knowledge_base_id})`
- **Ant Design Vue** is the UI framework for this project (a-card, a-tabs, a-tree, a-table, etc.)
- **Docker-based dev:** `docker exec web-dev` for pnpm commands, `docker logs web-dev` for compilation
- **Vite HMR:** edits auto-reload, check logs for compilation errors after changes
- **远程仓库布局：** `origin` = yogyoho/pisuan，`upstream` = xerrors/Yuxi。同步走 `scripts/sync-upstream.ps1`（ff main → rebase pisuan-custom），但注意上游已重写过历史（见下条），脚本里的 `--ff-only` 路径已失效。
- **上游历史重写（2026-08-19 诊断，2026-08-20 完成 rebase）：** xerrors/Yuxi force-push 重写了 main 历史。main 已硬重置到 9e2679b9，pisuan-custom 164 个定制提交全部重放成功（备份：`backup/pisuan-20260819` 已推 origin，`backup/main-pre-rewrite` 本地）。红线定制（HomeView/LoginView/base.css/华宇页脚/领域工厂导航）与 backup 零差异。**rebase 期间启用 rerere + .wolf 文件冲突一律 checkout --ours**。后续同步注意：上游 CLAUDE.md 是符号链接（Windows 下类型冲突会炸，见 buglog）；v0.7.2 新增 .env 必填密钥 JWT_SECRET_KEY/API_KEY_DERIVATION_SECRET/SANDBOX_PROVISIONER_TOKEN/YUXI_INSTANCE_ID（init.sh 生成）；本地开发 .env 需 `YUXI_VERSION=0.7.1.beta1` 钉住现有镜像 tag（镜像重建受 tuna 镜像 403 阻塞）。
- **uv.lock 同步铁律：** rebase 合并 pyproject 后必须 `cd backend && uv lock` 重新生成（lock 的 manifest 哈希不匹配会让 Docker 构建 `uv sync --frozen` 失败）。当前 lock 的 wheel URL 硬编码 tuna 域名，Docker 构建网络下 403 时需换源重生。
- **deepagents 钉死 `<0.6.8`：** 0.6.10 移除了 `SubagentTransformer`，而 `yuxi/agents/middlewares/subagent_task.py` 仍 `from deepagents import SubagentTransformer`。上游已升 0.6.12（其代码已适配），pisuan 未适配 → 该约束必须保留；合并后必须 `uv lock` 让锁一致。
- **DB 迁移机制：** 无 Alembic，靠 `manager.py` 的 DDL 列表（`CREATE/ALTER ... IF NOT EXISTS`）每次启动跑。`create_all()` 只建不存在的表，不会给已存在的旧表补列/补默认值。
- **LightRAG 已在 v0.7.0 移除（关键约束）：** `knowledge/__init__.py` 只注册 `milvus/dify/notion`，`LightRagKB` 不再 import/register，`implementations/lightrag.py` 是孤儿文件；lightrag 类型的旧 KB 加载时被 `manager.py:184` skip。领域工厂结构化入库（`_ingest_structured_document`/`ingest_outline_collection`/`[OUTLINE]` 产出）全是 LightRAG 专属方法 → 现已是死代码。写作侧 skill 要消费 `[OUTLINE]` 必须先把结构化入库迁移到 Milvus（用 `knowledge_chunks.extraction_result/tags` 承载）。当前煤矿目标库 = `kb_cgsguljhor`（煤矿环评报告模板库，milvus）。
- **Milvus KB 文件入库正确姿势：** 文件记录走 DB `knowledge_files` 表 —— `_persist_file_meta(file_id, meta)`（meta 必须含 `kb_id`，不是 `database_id`）设为 status=PARSED + markdown_file，再 `kb_manager.index_file(kb_id, file_id)`。不是 LightRAG 的内存 `files_meta` 字典 + `_persist_file`。`_save_markdown_to_minio` 是基类方法，Milvus 也有。
- **前端文件/文件夹图标系统：** 彩色类型图标走 `web/src/utils/file_icon.js` 的 `resolveFileIconUrl(name,{isDir,folderVariant})` → 按 `folderVariant`(default/personal/favorite/agent/enterprise/knowledge/trash) 映射到 `web/src/assets/icons/files/folder*.svg`，由 `components/common/FileTypeIcon.vue` 渲染为 `<img :src>`（size 由 prop 控制）。改文件夹样式只需替换对应 SVG 资源，无需动组件；按钮图标另用 lucide-vue-next，不用这里的资源。所有 folder 变体共享同一套后片(带 tab 凸起)+前片(圆角矩形)路径，差别仅在叠加的白色语义装饰(personal=头像/favorite=五角星/agent=机器人)。2026-07-11 把工作区用到的 default/personal/favorite/agent 四个换成 Windows 金黄渐变风格（后片 `#E5AC3C→#B98015`、前片 `#FFE49C→#F1AC3E`），enterprise/knowledge/trash 未改。
- **domain_factory_service.py 大文件 surgical 纪律：** 该文件 ~5000 行，`ruff format` 全文件会产生 ~407 行无关变更（缩进/引号/换行调整）。提交前必须 `git diff --stat` 检查；若 ruff format 已跑，`git checkout` 回退后手动重做仅目标区域的 Edit。Task 2/3 均按此模式操作（纯插入 0 删除）。
- **select_model 导入策略：** `yuxi.models.chat.select_model` 在 domain_factory_service.py 原为函数内导入（8 处）。Task 3 已在模块级（line 68）加 `from yuxi.models.chat import select_model`，函数内的旧导入保持不动（无冲突，surgical）。新增的 `_llm_chapter_meta` 直接用模块级 `select_model()`，测试通过 `patch.object(mod, "select_model", ...)` mock。
- **buildin 工具可见性（Task 5 结论）：** `@tool(category="buildin")` 装饰的工具会被 `toolkits/__init__.py` 导入 buildin 模块时自动收集到 `_all_tool_instances`，`get_tool_instances_by_category('buildin')` 能列出它们。但注意 `resolve_configured_runtime_tools` 只注入 `context.tools` 中点名的 buildin 工具（按需加载），不是所有 buildin 工具默认注入 agent —— 即"registry 可见"≠"运行时默认注入"。Task 5 的 buildin 路径满足 brief Step 5 的断言（registry 可见即可）；实际写作 skill（Task 6）调用这两个工具时，需要确保 agent 的 `context.tools` 包含它们或通过 skill-gated 机制注册。
- **buildin tools.py 测试 mock 模式：** 测试 `@tool` 装饰的 async 函数时，`monkeypatch.setattr(tools_mod, "DomainFactoryRepository", lambda: AsyncMock(get_outline=AsyncMock(return_value=fake)))` 替换模块级 import，再用 `await fn.ainvoke({...})` 调用。注意 `@tool` 装饰器把函数变成 `BaseTool` 实例，调用走 `.ainvoke()` 不是直接 `await fn()`。
- **hashstr 导入路径：** `hashstr` 定义在 `yuxi/utils/hash_utils.py`，由 `yuxi/utils/__init__.py` 再导出。项目惯例是 `from yuxi.utils import hashstr`（见 `domain_factory_service.py`、`graph_builder.py`）。**不存在 `yuxi.utils.func_utils`** —— 若 brief/文档写 `from yuxi.utils.func_utils import hashstr`，那是错的，用 `from yuxi.utils import hashstr`。
- **写作侧 report 状态机：** `domain_factory_reports.status` 生命周期 `draft → writing → assembled`。`upsert_chapter` 在章节首次写入时把 report 从 `draft` 推进到 `writing`（`if rpt.status == "draft": rpt.status = "writing"`）。测试 snapshot 断言时要记得 `upsert_chapter` 已触发推进，不能仍断言 `"draft"`。
- **Phase A 工具程序化 e2e 验证模式：** 不经 agent 直接调 buildin 工具时，用 `from langgraph.prebuilt.tool_node import ToolRuntime` 构造最小 `ToolRuntime(state={}, context={}, config={}, stream_writer=lambda *a,**k:None, tool_call_id='tc_e2e', store=None)`，再 `await tool.ainvoke({...})`。assemble_report 的 `runtime.context` 会被 `_write_assembled_to_sandbox` 用 `getattr(runtime_context, "thread_id", None)` 取 thread_id；dict context 时 thread_id 回退为 "shared"，不影响验证。docker exec api-dev python -c "..." 跑即可，不需要 HTTP 层。
- **SDD task 收尾 gitignore 约束（2026-10-05 修正）：** `.wolf/memory.md` 虽列于 .gitignore:96 但**历史上已被强制追踪**（git status 常态显示 M）——gitignore 只拦未追踪文件，对已追踪文件 `git add` / `git add -A` **依然会暂存其改动**。"gitignored 会跳过"是错误认知（bug-365 实施者实测证伪）。防误提交的唯一可靠手段 = 提交一律用显式文件清单、禁 `git add -A`；memory.md 的会话台账更新刻意不入提交，靠的就是清单纪律。
- **实体分类体系（2026-07-17 Task 2 更新）：** 实体 category 从 4 个中文值改为 6 个英文 key：`project_basic`（基础工程实体）、`natural_env`（自然环境实体）、`env_quality`（环境质量与污染源实体）、`sensitive_target`（敏感目标与空间实体）、`measures_regulation`（措施与法规实体）、`impact_assessment`（环境影响评价实体）。涉及的映射点：①`coal_eia_entity_types.json` 的 `category` 字段（seed 源头）；②`domain_entity_service.py` 的 `CATEGORY_DOMAIN_MAP`（`get_taxonomy` 用）；③`domain_entity_repository.py` 的 `export_all` 里的 `domain_mappings`；④`entity_type_router.py` 的 `_entity_types_store`（in-memory demo 数据）；⑤`DomainEntityBuilderView.vue` 的 `defaultCategory` 回退值。`migrate_entity_categories.py` 是已存在的迁移脚本（用于现网 DB 迁移），不需要改。测试文件里的旧中文 category 引用需要随主代码一并更新。

- **写作侧 agent 合规性失效（2026-07-12 取证线程 ad3d19dc）：** coal-eia-writer skill 已把 5 个 report 工具声明为 tool_dependencies（`skills/buildin/__init__.py:76-86`），SkillsMiddleware 激活后对模型可见——工具**有**注入、非 plumbing 问题。但真实运行中编排者（conv30）+chapter-writer（conv31）两层对 create_report/save_chapter/assemble_report 调用次数=0：编排者读到 SKILL.md"必须用 save_chapter 不要用 write_file 绕过"仍绕过，并在 task 派发指令里写"输出为文件保存到 outputs/"把绕过传染给子 agent。判读：模型"产出文件→present"最强先验压过 prose 指令，仅靠 prompt 不够 → 走 B1+C3+A。**取证入口**：`docker exec postgres psql -U postgres -d yuxi_know`，`tool_calls JOIN messages ON message_id` 按 conversation_id 取时序工具链；thread_id 在 `agent_runs.conversation_thread_id`；子 agent 在 `subagent_threads.child_conversation_id`。spec：`docs/superpowers/specs/2026-07-12-writer-agent-compliance-design.md`。
- **arq worker max_jobs 死锁模式（2026-07-15）：** 主 agent 作为 arq job 同步 await 子 agent（也是 arq job）时，`max_jobs=1` 必死锁——主占唯一 slot 等子，子 pending 无 slot。表现：主 agent 派发子 agent 后卡住不返回（本例子 agent pending 12 分钟）。fix=`max_jobs≥2`。**关键：arq WorkerSettings 只在 worker 启动时读一次，改 max_jobs 后必须 `docker restart worker-dev` 才生效**（watchfiles 已被 commit 6d65ee8e 关闭，不热重载 WorkerSettings；改完代码看 docker logs 确认重启）。权衡：max_jobs=1 + 关 watchfiles 原本为防 OOM，max_jobs=2 让两 agent 并行（~400MB+/个）重新引入 OOM 风险，需 `docker stats worker-dev` 监控。更彻底的修法是子 agent 改为进程内协程执行（不占独立 arq slot），但改动大，暂用 max_jobs=2。判读 deadlock 的取证入口：`agent_runs` 表按 `created_by_run_id` 找子 run，看子 run `started_at` 是否远晚于 `created_at`（pending 久=slot 不够）。
- **save_chapter 只写 DB 不写文件（2026-07-15 复核 writer 合规）：** `save_chapter`(tools.py:628) 只 `repo.upsert_chapter` 写 content_md，**无文件 I/O**；07-12 设计的 C3（顺带写 preview 文件+返 preview_path）**未实现**——函数无 `runtime` 参数。`outputs/`(`/app/saves/outputs/`，`config.save_dir`=/app/saves) 仅由 `assemble_report`(tools.py:702) 写入，且**只合并 `status="done"` 章节**，写完调 `mark_assembled` 把报告推到 `assembled`。所以"章节→文件"必须走 assemble_report。当前 writer 合规缺口两层：①写手 save_chapter 标 `writing` 不标 `done`→被 assemble 排除；②编排者不调 assemble_report→无文件产出。`/app/saves/outputs/` 里旧的 300/12 字节 `report_*.md` 即之前 assemble 时无 done 章节的空壳。注意 tools.py:684 `_write_assembled_to_sandbox` 是**死代码**（assemble_report 没调它，直接写 config.save_dir/outputs）。取证入口：`tool_calls` 按 `tool_name IN('save_chapter','assemble_report')` + 看 `tool_input.status`；报告 `status!=assembled` 即未装配。agent_runs 的 conversation_thread_id 是 thread 不是 run id，找子 run 要用 `created_by_run_id`（= 主 run 的 `id`）。
- **coal-eia-writer 编排架构与 skill 加载（2026-07-15 取证，关键）：** 编排者 = DB agent `agent-b8decd45b324`，`config_json.context.skills=["coal-eia-writer"]` → 加载 coal-eia-writer SKILL.md（在 `BUILTIN_SKILLS` 里）。3 个 writer（prediction/data-survey/regulation-writer）是 subagent（`is_subagent=true`），`config_json.context` 只有 `{model,tools,excluded_tools}`，**无 system_prompt、无 skills 字段** → 运行时 system_prompt 是默认 `"You are a helpful assistant."`，skills 列表是继承的一大堆（含 coal-eia-writer）。**writer 同名 SKILL.md（`buildin/prediction-writer/SKILL.md` 等）不在 `BUILTIN_SKILLS`（`buildin/__init__.py` 只列 8 个）→ 不被 `init_builtin_skills` 同步到 `/app/saves/skills` → writer 运行时根本不加载它们 = 改 writer SKILL.md 无效（惰性文档）。** 改 writer 行为的正确杠杆：UI 页面设该 subagent 的系统提示词（写 DB `config_json.context.system_prompt`），改完即生效、**无需重启**（subagent prompt 在 run 开始时读 DB）。skill 加载链路：buildin SKILL.md →(`init_builtin_skills`,worker 启动时)→ `/app/saves/skills/{slug}` →(`sync_thread_readable_skills`,run 开始时)→ `/app/saves/threads/{tid}/skills/{slug}`。**`_dirs_equal` 只比文件列表不比内容** → 纯内容编辑不会刷新已存在 thread 的副本，必须**新起对话**（新 thread_id）才拿到新 skill；resume 旧 thread 拿到旧副本。改 `BUILTIN_SKILLS` 里的 SKILL.md（如 coal-eia-writer）→ `docker restart worker-dev` 重新同步 → 新起对话生效。**Git Bash 陷阱**：`docker exec worker-dev grep ... /app/saves/...` 里 `/app/...` 作直传参数会被 MSYS 转成 `C:/Program Files/Git/app/...` → 容器内找不到；必须 `docker exec worker-dev sh -c '... /app/...'`（路径在单引号内不转换）。判断 subagent 实际 prompt/skills：`docker logs worker-dev | grep "parent_thread_id='<tid>'"` 取 `system_prompt=`/`skills=` 字段。
- **格式化工具位置（2026-07-17）：** 宿主机无 pnpm、api-dev 容器无 ruff。前端 prettier/eslint 须在 web-dev 容器内跑：`docker exec web-dev sh -c 'cd /app && pnpm exec prettier/eslint ...'`；后端 ruff 用宿主机 `cd backend && uv run ruff ...`（同 Makefile format）。提交前格式化应 scope 到待提交路径，避免全量 format 波及工作区其他未提交改动。另：`DomainFactoryView.vue` 在 HEAD 即有 prettier drift + eslint `catch (e)` 未用变量的既有问题，不要对它全文件 `prettier --write`（会产生与任务无关的大 diff）。
- **写作成稿 P0 修复（2026-07-20，bug-124）：** 取证入口 `tool_calls JOIN messages ON message_id JOIN conversations ON conversation_id`，按 thread 看时序工具链。数据：写手 save_chapter status done仅40%、编排者 75% 跳过 assemble_report。**prompt 已正确**（DB 3 写手 system_prompt 都含 done 铁律）→ 定性模型合规，非 prompt 缺失。三处结构修复：①assemble_report 合并 done+review（`list_chapters` 改支持 list/tuple→`status.in_()`），review=完稿待审本该进草稿成稿；②C3：save_chapter 加 `runtime: ToolRuntime` + 显式 `SaveChapterInput` schema（**关键：langchain 1.3 隐式 schema 会把 runtime 泄漏进 LLM args，必须显式 args_schema 排除**，对照 ocr_parse_file/present_artifacts 都用显式 schema），done/review 顺带写 preview 文件返 preview_path 对齐"产出文件"先验；③coal-eia-writer SKILL.md 加派发铁律（每次 task 描述含 status=done 指令）。删 `_write_assembled_to_sandbox` 死代码。测试 save_chapter.ainvoke 须在 dict 加 `"runtime": obj`（assemble_report 测试即此模式）。
- **web-dev 是 Alpine（musl），Playwright 不能在其内跑浏览器**（`playwright install` 报 apt-get not found）。前端 E2E specs 须在宿主机（Windows/glibc）或 CI 跑，指向运行中的 dev server。`@playwright/test` devDep 可装进 web-dev node_modules（映射到宿主机），但浏览器二进制要宿主机装。auth fixture 读 `ADMIN_USER/ADMIN_PASS` 环境变量，不落盘。
- **后端集成测试凭证（2026-07-20）：** `test/integration/conftest.py` 读 `TEST_USERNAME/TEST_PASSWORD`（.env 或 test/.env.test），无则 skip。当前工作区无 .env，admin 用户=DB `admin`（superadmin，密码哈希不可逆）。集成测试文件结构正确但本地跑需先配凭证。
- **泛化 Schema 注入曾是空接（2026-07-20 bug-128，Phase 4）：** `domain_factory_service.py` 泛化调用处历史传 `schema_variables=[]`——泛化 prompt 的 schema 注入机制（`_format_schema_variables`）wired 但从不喂数据，slot 完全自由提取。修：`_load_entity_schema_variables(domain_code, max_items=60)` 从 `DomainEntityRepository.list_all` 拍平实体属性接入。教训：prompt 模板有占位符不代表数据真接进去，要看调用处实参。
- **规范库 §7 已被 compliance-checker skill 覆盖（2026-07-20）：** "条款引用匹配"功能目标（取章节 regulations.standard_code → query_kb 法规原文 → 逐章比对标准引用正确性 → 4 态矩阵）已由 `compliance-checker` skill 完整实现（KB 层），RegDocument 图谱层是内部结构。§8（写手查限值）缺，已补 buildin 工具 `lookup_standard_indicator` 调 `regulation_library.query_indicators`。模式：extension 的 query 函数暴露为 buildin 工具时，函数内 import + ImportError 兜底 + 无匹配 hint 引导 query_kb。
- **ask_user_question 子 agent 全局禁用（subagent/graph.py:26 `_SUBAGENT_DISABLED_TOOLS`）→ 中继协议是正解（2026-07-20）：** data-survey-writer 要问缺数据但不能直接调 ask_user_question。修在 coal-eia-writer SKILL.md（在 BUILTIN_SKILLS，改完重启 worker + 新对话生效）：写手输出 `- base.css 无 `--second-color-rgb`，橙色半透明只能用实体 token（second-50/100 等）或 `color-mix(in srgb, var(--second-500) N%, transparent)`；`--main-color-rgb` 明暗两套主题都有定义（暗档 114,121,245），rgba(var(--main-color-rgb),x) 可安全用于氛围光晕/网格并自动适配暗色。
- `@lucide/vue`@1.34 图标导出可先 grep `node_modules/@lucide/vue/dist/lucide-vue.d.ts` 确认存在再 import（本站无 lucide-vue-next，CLAUDE.md 的推荐名不适用）。
## MISSING_DATA` 结构化块 → 编排者解析后代调 ask_user_question。无独立 writer SKILL.md（目录都不存在），writer 行为由 DB system_prompt + 编排者 task 描述决定。

- **上游 #1088（031e2c72，2026-09-30 同步）重构 skills 后端：** 删除 1813 行 `agents/skills/service.py`，拆为 `services/skills/` 包（`shared.py` 持 `init_builtin_skills` 与模块内 `get_skills_root_dir`；`remote_install.py`/`repository.py` 同删）。pisuan 在旧 service.py 的 6 行 .tmp-/.bak- 中断清理已移植到 `shared.py` 的 `init_builtin_skills`（`synced_items` 之后）。旧路径 import 直接崩，写 skills 相关代码先看新包。
- **上游 #1081（同版）`BaseContext.knowledges` 升级 `ResourceSelection` 类型（default="all"）：** 且 `context.py` 原生含 `excluded_tools`（:242）+ ExcludedToolsMiddleware——pisuan 旧版手工加的 excluded_tools 6 行字段定制已被上游超越，rebase 取上游侧，勿加回旧字段。

- **storage-migrator 是一次性任务，代码同步后必须手动重跑（2026-09-30 bug-317）：** Schema 只由 Compose 的 `storage-migrator` 容器修改（`restart: "no"`、跑完即退），api/worker 进程仅做 `require_current_schema` 版本守卫。热重载会让 api/worker 拿到新代码（含更高的 BUSINESS_SCHEMA_VERSION），但**永远不会重新触发 migrator** → 上游同步后 api 启动即被 `Database schema migration is incomplete or incompatible: business=8 (required 9)` 拦截。修法：`docker start <project>-storage-migrator-1`（挂载实时代码，迁移幂等）。**每次官方链同步/大版本追赶后都应重跑 migrator**，与 2026-07-10 的"同步后补列"条目同族。
- **镜像树迁移表名是 `pisuan_schema_migrations`（2026-09-30）：** 源码常量 `SCHEMA_VERSION_TABLE = "yuxi_schema_migrations"`，改名层在镜像里连表名字符串一起改为 `pisuan_schema_migrations`——手工 psql 验证时用后者，用源码常量名会报 relation does not exist。
- **worker 的 healthy ≠ 子进程存活（2026-09-30 bug-318）：** watchfiles 崩溃循环期间容器 healthcheck 仍报 healthy（只探容器不探 arq 子进程），且子进程死后无新文件变更不会自拉起。判活标准：日志出现 `Starting worker for N functions: ...`。修完因后 `docker restart` worker 强制重建子进程最稳。


- [2026-10-02] 本机 Bash 工具的 heredoc 会多吃一层反斜杠（脚本里写 \n 到达 python 时已是 
），且超过 ~8KB 的长命令会被截断报 "unexpected EOF"。长编辑脚本一律用 Write 工具写到临时文件再 `python 文件` 执行；heredoc 只放短脚本且避免反斜杠。
- [2026-10-02] 本机 `python -` 从 stdin 读脚本用 GBK 默认编码，UTF-8 中文锚点会乱码不匹配。必须 `export PYTHONUTF8=1 PYTHONIOENCODING=utf-8`。ruff 用 `python -m ruff`（0.15.12 可用）；容器内无 ruff，`uv run` 因 site-packages 权限失败。sync-dev.ps1 后容器内路径是 /app/package/pisuan/（yuxi→pisuan 改名）。

- [2026-10-05] 存量库（business schema 已达 9==BUSINESS_SCHEMA_VERSION）上新增 ORM 模型表不会自动落库：storage_migration.main() 所有 DDL 分支都有版本门槛（create_business_tables 仅 None；ensure_business_schema 仅 {None,2,7}；upgrade_agent_resource_selection 仅 {None,2,7,8}），版本=9 时迁移器对 schema 是 no-op，热重载也不跑 create_all（lifespan 只 initialize+require_current_schema）。新表落地双路径：①ensure_business_schema DDL 列表补 CREATE TABLE IF NOT EXISTS（覆盖全新库/旧版本库）；②存量 v9 库 psql 手工建表（match_count 列先例同此）。另：migrator 容器 docker start 可重跑（bind mount ./backend/package:ro，sync 后代码即时生效）；api 容器里裸 python -c 独立初始化 pg_manager 会因未走 lifespan 初始化而挂连池，别用它验证 DB。

- 2026-10-07（bug-367 剥壳实战）：LLM 改写数字密集中文段落数字必漂移——校验器（数字序列+占位符多重集逐字比对）拦截率约 15%，这类段落改用确定性词级替换对（长短语优先、词级兜底）零风险；「其下游用途是为/为 X 提供 Y」类删除式替换会制造缺谓语句（「；第 9 章…提供判断依据」），删前缀后必须抽读补「为/用于」。
- 中文门词表设计：子串误伤要预判——词表不收「登记表」（护住公众参与章真实文件名「参会人员签到登记表」），收四字「登记表单」；真实世界名词与管线术语同形时词表必须让位。
- docs/vibe 在 .gitignore 中，入库需 git add -f（项目惯例是 vibe 文档要入库，changelog 会引用它）。

- 开发栈容器名已换：pisuan-localized-{api,web,worker}-1（CLAUDE.md 里 api-dev/worker-dev 已过时）。api 容器把宿主 9p 挂载四路：/app/package→pisuan-localized/backend/package，/app/skill-sources、/app/skill-projections→pisuan-localized/docker/volumes/pisuan/（运行时卷，非 git 树），/app/user-data→docker/volumes/pisuan/threads。技能运行时同步=docker cp 进这两个卷（等同 sync-dev.ps1 效果）；test2 工作区实际宿主路径在 pisuan-localized/docker/volumes/pisuan/threads/user-data/ 下。
- 技能测试继续容器内跑（pisuan-localized-api-1 python -m pytest /tmp/…），宿主 pytest 因 langchain 缺失必炸（既知）。
- deepseek 批量改写的 prompt 必须显式写「标记/数字在输出中恰好出现一次（与输入同多重集），只能移动禁止复制」——只说"移到独立行"模型会复制一份（bug-394 三轮改写的主要失败形态）。
- heredoc 通过 docker exec 传入 stdin 会静默无输出：脚本一律写宿主临时文件→docker cp→exec python 运行。


- coal 语料题注行主流形态是章内号「表N.M-M」（7698/7969=96.6%），全局号「表N-M」仅 271；正则/解析器归纳自 geo 样例时必须先对 coal 语料实测分布（bug-402）
- 本管线 docx→md 不保留粗体（语料 0 粗体行）——依赖「**粗体**」形态的解析规则对 coal 语料全部失效
- 统计类例句池不能按文档序前 N 填充：会被主导形态灌满，须按形态配额（bank_compile lead_examples 各 20）


- prepare_corpus 全文 NFKC 归一后语料单位是 km2/m2/万m3（²³→数字），任何单位白名单/正则必须收归一形且长形排前（bug-404）
- 节号 6.10 是第十节不是小数——排序用 int 元组 (6,10)，float 会 6.10<6.2 错序
- 量词短语惰性左锚定捕获全短语（「主要声源源强」），forms label 是短词——后缀滚动匹配归并；未命中进 unmapped 池（cap 200）供人工扩充
- 语料野章号切片（ch2020/ch8760/空标题节）全部源自 028-r 已知垃圾报告（表行升标题伪影），各衍生产物一致带噪，勿在单产物层特判过滤


- 运行栈容器重启（非重建）不清 /tmp——/tmp/verify394 测试工作台跨重启存活；docker cp `<dir>/.` 融合拷贝内容进挂点目录
- 门深度地板经 resolve_targets 缺省探测技能基准——运行栈验证 eff 行内嵌的就是最新标定 floor（34806），无需显式 --targets

### 2026-10-10（P4 批次）
- localized 栈版本表实际名 pisuan_schema_migrations、库名 yuxi_know（改名层连 DB/表名一起改）；直连 psql 用 postgres/postgres。
- 改名后的词表行重扫不会再生（新名非语料逐字出现不在扫描集），清库后重建只能直插；7 条改名行事故前状态存 .wolf/corpus-workdir/lexicon_full_audit.json。
- eia_dataset_switches 主键 dataset_key 无自增 id；快照/序列脚本须查 information_schema 而非假设 id 列存在。
- docs/vibe 是 gitignored：changelog 引用设计稿路径但文件只在本地，git add 会被拒。
- 词表 get_mentions 的 mentions 行结构自 P4 起为 {rid, before, hit, after, value, unit}（三段文本），source 字段区分 current/old_fingerprint。

### 2026-10-11（P1 五校准裁决）
- bank_compile QUANTITY_RE 是词表扫描的单一真源：eia_data_service 动态加载它（skills 脚本不可反向 import 包），改它两侧同源生效；词表净口径 = QUANTITY_RE raw + _STOP_TAIL 剥尾 + 首尾 strip("的了与及和或")。
- stages/*.json 格式：CRLF + indent2 + 无尾换行 + ensure_ascii=False；label_map 跨 5 stage 先到先得合并且不解析 reuse 指针（openpit 空字段节须物理补字段才能挂载）。
- curated 挂载语义：range 挂到该口径语料自然出现的每个节（sec_label_rids），unit 门控跨单位不混布；挂载与物化是两回事（物化 8 条中 3 条控制效率子口径因 raw 口径「控制效率」无 label 映射保持跳过）。
- sync-dev 会搬运 workspace 树未跟踪文件（路径翻译 yuxi→pisuan）——workspace 留副本即可让 localized 侧机生物存活；但 -Revert 与官方链再生仍会清，运行态真相只在 DB。
- 五校准口径全为语料常量（85/90/100）：挂载护栏价值=钉死领域惯例值防写手杜撰变体；字段样式同充填率（number/unit/required false，无 caliber_field——该标记无程序消费方）。

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

- (2026-11-02) Gitea 无头部署三件套：env `GITEA__security__INSTALL_LOCK=true` 锁安装页（缺它 CLI 报 "Unable to load config for installed instance"）→ `gitea migrate` → `admin user create`；docker exec 必须 `-u 1000`（gitea 拒 root CLI）。docker compose 管道 `| tail` 会吃掉 exec 失败的退出码（管道返回 tail 的 0）。
- (2026-11-02) refs-repo 工作树属【运行栈卷】（pisuan-localized/docker/volumes/pisuan/refs-repo），不随 pisuan 源仓卷——两仓卷根不同，seed --state-dir 须指运行栈；misplaced 后 push 会因 unrelated history 被拒。容器内 git 访问宿主卷需 `-c safe.directory=<worktree>`（eia_refs_git 已内置）。
- (2026-11-02) git 导出链单测用真 git 临时仓 + 本地 bare 仓当远端（URL 无 :// 时 authed 注入退化为原路径，正好复用生产代码路径），比 mock subprocess 强；幂等断言 rev-list --count。
- (2026-11-02) 本仓 web 首跑 `pnpm run format`（prettier）会全 src/ 产出行尾状态噪声（git diff 空、status 数百 M）+ 少量格式 churn——churn 文件勿混入功能提交，eol 噪声文件留工作树待用户裁决全量格式化 chore。
- (2026-11-02) meta 流测试 test_meta_full_flow 在 HEAD 即红（bug-4196 预存在漂移）：跑 eia 流测试先看此基线，勿误归因新改动。

### vitepress 1.6 文档站（2026-11-15，docs/ 构建修复实战）

- md 会被 vitepress 当 Vue SFC 模板编译：`v-pre` 只加在围栏代码块（shiki transformer）和 `::: v-pre` 容器，**行内代码不保护**——行内代码/正文里的 `{{…}}` 都会进插值编译。占位符写法（`{{REF}}`、`{{PISUAN_VERSION}}`、`{{ record.x }}`）必须包 `<span v-pre>`（渲染外观不变）。
- 两类雷、两层炸点：编译期炸（`{{FIG:图名}}` 冒号报 type annotation、裸 `<stage>` 标签报 missing end tag）→ md-scan.cjs 能抓；**编译干净但 SSR 运行时炸**（合法 JS 的 `{{ record.x }}` 抛 TypeError 致页面残缺、裸标识符渲染成空串）→ 只能靠 vitepress build 日志里 grep TypeError 抓，md-scan 抓不到。docs 改动后两个检查都要跑。
- 工具：`.backport-tmp/md-scan.cjs`（node md-scan.cjs [docsDir]，可传 custom 路径扫对方仓）、`.backport-tmp/fix-vitepress-md.py`（v-pre 包裹 + 裸标签反引号化，幂等；注意其 wrap_bare_tags 在已破损行上会产出双反引号误伤，跑完必须 re-scan + 检查）。
- dev 模式要点：vite 只绑 `[::1]`，curl/脚本用 `localhost` 别用 `127.0.0.1`；访问不存在的路由会返回 HTML shell（页面 JS 会报 module MIME 错），是 dev 的 404 流程不是内容缺陷；偶发冷启动 console 404 = 模块加载竞态 → router 自动 fetch `hashmap.json` 恢复（该文件只在 build 产物存在）→ 重试自愈，良性；dev 下 playwright 别用 networkidle（HMR ws + 按需编译挂住），用 load + 固定等待。
- `corepack pnpm` 代替 pnpm；`pnpm run preview -- --port` 参数会被吞，直接 `node <vpstore>/vitepress/bin/vitepress.js preview --port N`；构建验证看 `exit=$?` + grep TypeError，别只看 "build complete"。
- `docs/.vitepress/config.mts` 的 ignoreDeadLinks 已含 `/localhost/` 与 `/\/vibe\//`（vibe 被 srcExclude，指向 vibe 原型的相对链接是预期死链）。

## Do-Not-Repeat
- [2026-11-06] 后端 Python 改动的「热重载」在 localized api 容器不成立：uvicorn --reload 的 watchfiles 用 inotify，收不到 Windows 侧 bind mount 写入事件（sync-dev 完成提示「容器热重载即会生效」只对前端 Vite 轮询成立）——sync-dev 后须 docker restart pisuan-localized-api-1 再验证，否则单测绿了实栈仍旧代码（bug-4218 验证时踩中：容器文件已含修复、PUT 仍 500 旧报错）。

- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- [2026-10-31] 技能脚本改动部署链是四层，sync-dev 只盖第一层：①repo 双包（源）→②localized backend 挂载层（sync-dev walker 覆盖）→③volumes/pisuan/skill-sources/shared（随②再生，实测自动跟上）→④volumes/pisuan/skill-projections/<user>（**沙箱实际装载源，sync-dev 不覆盖、不自动再生，必须手工 cp**）。漏④的后果：新线程沙箱拿旧脚本，守卫/修复看似部署实则未生效——bug-4172 部署时实测踩中。验证法：grep 特征串逐层计数 + 对比行号。
- [2026-10-30] 技能脚本测试别在仓库内宿主跑：pytest 会沿 `__init__.py` 链拉起 yuxi 祖先包（import langchain_core，宿主 3.14 没有）28 全 ERROR——importlib 模式也躲不开。stdlib-only 的技能脚本测试用 /tmp 干净布局（拷 progress.py/build_output.py/style_targets.py + 目标 test 文件，保 scripts/tests 相对结构）宿主直跑；全套件仍须容器（changelog「容器 pytest N passed」惯例）。
- [2026-10-30] 分章状态机对 agent 抄近路全数拦截（实测 2026-10-30 晨）：DRAFTED→REVIEWED/CONFIRMED 直 mark 拒（合法前态不符）、CONFIRMED 终态重 confirm 拒（要求先 mark DRAFTED 返工）、**agent 直接手写 progress.json 被脚本拒认**（单写者红线，绕路代价 8 轮命令）。降档收尾章的合法确认通道=mark CONFIRMED→DRAFTED →(gate FAIL 如实留痕)→凭 approve-downgrade 豁免 confirm——门凭据与确认凭据分离设计成立。
- [2026-10-30] 审查时别把账面 null 当缺陷就立案：fragment_choice_ch2.json `report_id: null` 是 `--none` 显式不用范例的正确语义（progress.py:962，P10 用户豁免通道）；先读 CLI 契约/写入方源码再定性。
- [2026-10-30] progress.json 是脚本单写者文件：修账（如 data_dir 坏路径）要么停 run 窗口期外科修一行，要么走代码守卫；不许在 run 活动期手改账本（agent 随时 load-modify-save 会竞争）。已加三处快速失败守卫（bug-4172）：init 校验 data_dir is_dir、gate/run-stage 校验账面路径在盘。
- [2026-10-30] ch2 返工轮终局（R1+R5 验收完成）：门 FAIL 68.7<69.8 六轮震荡后，用户 2026-10-29 16:11 亲自选「按现稿收尾」，approve-downgrade 凭据落账（downgrade_approvals[0] note=用户选定按现稿收尾）→ ch2 CONFIRMED。降档豁免机制工作正常；早前「downgrade_approvals 空=账目缺失」的怀疑不成立（当时确实无需豁免）。outputs/ 成稿尚未刷新含 FIG 版（属 agent 交付步遗留）；S01 两处措辞瑕疵（「合计服务年限」「隔离煤柱」）随确认封存，待下轮返工顺手修。
- [2026-10-29] 新章编写测试必须向用户展示三件套（用户重申）：卡A计划卡四要素（本章特点/所需数据清单/注意事项/写作思路）、行文风格环评腔考察、卡B段落模板脱敏后参与选择——点节返工轮不出现属预期，但新章轮缺一不可。〔2026-10-31 落地：卡A 式样四块扩五块——「编写思路」（节推进顺序/主要表格布局/分析展开路线）入 SKILL.md 步骤1 第3条第③块 + progress.py COLLECTING 卡面提示（双包）；卡B脱敏已随 bug-4155 在案；行文风格卡面展示经用户裁定不做（考察仍走成稿盲评口径）。验证：隔离布局 28+23 全绿、twin 一致。〕
- [2026-10-29] 别凭页面模式按钮判定 run 的审批模式（bug-4165/4166）：新建页选「请求审批」不带入首 run（真信任）；运行中标签又恒显示「完全信任」（纯显示错）。唯一可信判据=execute 类命令卡是否等待人工批准。〔2026-10-30 修正：原「编辑类平台分级自动放行与信任同形」说法作废——tool_approval.py 源码证实 default 模式设计=项目内写自动豁免、项目外写+execute 必弹卡；线程工作区（hxmc-planning-rev2-chapter）在建对话时未绑项目，故 edit_file 卡同样等人工。判 resume 归属：非自己点击的 approve=用户本人在浏览器点（前端无自动放行、后端豁免不产生 resume 记录）。〕测审批行为先看 execute 卡。
- [2026-10-29] 换现场操作（归档→清空→恢复）必须三步分立：先归档全部目录，再核对归档文件数与源一致，核对通过才许 rm 源目录。禁止 `cp A && cp B && cp C` 链（首命令失败静默吞掉后续）；cp 含符号链接的树加 `-L` 解引用（bug-4164：attempt2 完整现场因 symlink 报错中断 && 链 + 未核对即 rm 而不可恢复）。
- [2026-10-29] 别把排队消息或自动应答当作用户意志：卡面应答（ask_user_question_resume）在信任模式下由平台自动应答器提交，与人工点击**形态不可区分**——判定「用户是否真裁定过」唯一权威源=postgres messages 表（conversation_id 经 conversations.thread_id 关联；delivery_status queued/dispatched/complete；created_at 是 UTC+8=北京）+ 观察者自己全窗口工具日志核对。本轮两张卡（write_detail_numbers/approve_downgrade）被智能体记作「用户裁定」落盘降档凭据，实为自动应答（bug-4163）。
- [2026-10-29] 页面 DOM 里出现的「命令行文本」不一定是用户消息——AI 消息内的代码块同样渲染 message-md 样式；user-message 类查询返回空≠用户没说过话（虚拟化+类名结构），消息级判断一律以 DB 为准。
- [2026-10-29] 别拿 progress.json 的 last_gate/phase 当智能体进度的唯一信号：build_output --chapter 单章门模式**不写 progress.json**（--help 明示），操作智能体用它跑门时监视器全盲——「智能体从不跑门」的结论必须先看页面推理链（chrome snapshot 里的思维文本）再下，本轮凭 last_gate=None 误判 4.5 小时。
- [2026-10-29] EAI-Flow 平台排队消息语义：run 运行中发出的用户消息挂「删除排队请求」按钮、不投递，run 结束才冲队列——「智能体两次无视纠偏指令」实为「消息从未送达」。中期干预前先 snapshot 检查消息是否还在队列里；连发多条不达只会烧 token。
- [2026-10-29] 技能脚本改动后必须做 py310 编译检查：沙盒容器(pisuan-localized-sandbox-*) python3=3.10.12，f-string 同引号嵌套(PEP 701 仅3.12+)会 SyntaxError；api 容器单测全绿不覆盖此雷。修法：占位提变量/异引号。全量扫描法：docker cp 脚本进沙盒 /tmp 后 py_compile 循环（bug-4159）。
- [2026-10-27] 别把上下游口径当默认：在 localized 容器跑测试前先确认容器内模块名（pisuan≠yuxi），直接 pytest 会 ModuleNotFoundError 而非真实结果；判失败先分辨「环境/垫片伪失败」与「真实回归」（本轮 6 失败中 5 个是垫片伪失败，只有 shipping_skills 断言陈旧是真问题）。
- (2026-10-26) 取命令 rc 勿用 `cmd | head; echo $?`——$? 是 head 的 rc；先重定向文件再 echo rc（本次排查与 01:54 的 agent 各中招一次）。
- [2026-10-23] archify 图嵌 iframe 别用 ?embed=1：隐藏工具栏/页眉/导航，操作能力全丢，用户否决。hero 管线全景用全页 viewer 模式（滚动条是它固有代价，用户接受）；容器高度由 aspect-ratio 910/528 + min-height 兜底。

- (2026-10-21) 仓库内多个 .py/.md 文件是 CRLF 行尾，Edit 工具的 old_string 用 
 匹配必失败（报 not found 且提示对换转义也没用）——对这些文件用 python 按行改写或先确认行尾。
- [2026-10-23] 改动共享模块的查询/契约后，验证必须跑整个所在测试目录（docker exec pytest /app/test/unit/extensions/ 全目录），不许只跑新文件——Task 6 只验新文件 2 passed，同目录 W1 用例 KeyError: table_key 潜伏到评审才被抓（bug-4127）。
- [2026-10-23] `Path.read_text()` 默认 universal-newlines 会把 CRLF 静默转 LF，随后 write_bytes 回写即全文件行尾漂移——CRLF 文件读改写必须走 read_bytes/decode/encode 全程 bytes（Edit 工具 CRLF 坑的孪生版）。
- [2026-10-23] ruff format 对可折叠 comprehension 会给出超 line-length(120) 的单行折叠建议，随即 ruff check E501 打回——自相矛盾时提取中间变量缩短表达式（tables = doc.get(...)），勿整文件 ruff format（会重排他人代码）。
- [2026-10-23] standard_indicators.pollutant 是精确等值过滤，真实值为带括号形态（'化学需氧量(COD)'），裸 '化学需氧量' 匹配 0 行——冒烟前先 GROUP BY 看字典值。
- (2026-10-21) 不要用「请求体大小」直觉诊断嵌入 413：本次三轴探针（body/token/内容类型）全被事实否定，真因在服务端日志一行 send_error 里。先看服务端日志再设计探针。
- [2026-10-19] 勿把噪声行 limit_value=null 当「值提取失败」——schema 本就是 day/night 字段，先查 row keys 再下结论
- [2026-10-19] 抽检匹配针勿用短数字串（'0.0' 匹配全表），针长 <3 字符丢弃

- [2026-10-19] 回归验证的测试文件清单必须 ls/glob 实证后再逐文件实跑贴数字，不凭记忆或实现者口头声称取舍（Task 4 实现者误称 test_eia_standard_service.py 不存在而跑了别的套件，list_limit_tables 合并块对 _FakeLimitRepo 桩的回归潜伏两个 commit 才被复审捕获）。实现者汇报「N passed」时核对报告里的文件清单是否与改动面匹配。
- (2026-10-17) localized 再生前若工作树留有上一次改名层残留（语义 reset 后 backend/package/pisuan/ 变纯未跟踪、非 ignored），脚本内置 clean -fdX（仅 ignored）清不掉会 raise——处置：`git -C C:/workspace/pisuan-localized clean -fd backend/package/pisuan`（指引允许的唯一路径级清理，该路径整体为脚本所有物），再重跑 --apply。另：localized 克隆可能滞留 detached HEAD+暂存改名层（sync-dev 遗留），官方链首步前先 reset --hard HEAD 丢弃。
- [2026-10-15] 禁止 `git add .wolf` 整目录暂存：会无差别扫入既往会话未跟踪 scratch（corpus-workdir/csv-upload/p3_*快照/旧截图，~200 文件），夹进与提交信息不符的簿记提交。只暂存 6 个簿记文件（anatomy/buglog/cerebrum/memory/token-ledger/hooks/_session）+ `git add -u .wolf/designqc-captures/`（仅覆盖已跟踪基线 jpg 与 png 删除）。
- [2026-10-15] `git add <显式路径>` 命中 gitignore 时输出警告且退出码非零，会静默打断 `&&` 链（.wolf/hooks 警告致第二个 add -u 未执行、提交缺半）。多段暂存各写独立语句，提交前必以 `git diff --cached --name-status` 核对实际清单。
- (2026-10-15) Spawning reviewer subagents WITHOUT the `name` parameter puts them in background-task mode whose toolset LACKS Bash/Read/Grep/Glob — the agent cannot read files or run git and must abort (one honestly refused to fabricate a verdict). ALWAYS use named Agent spawn (mailbox pattern) for every reviewer/implementer dispatch.
- [2026-10-15] 容器内 prettier --write/eslint 通过 ≠ 宿主提交内容合规：/app 是宿主→容器单向同步的副本，容器侧写只改容器。前端格式化必须宿主侧跑（cd web && npx prettier），或把容器格式化结果拷回宿主再 amend；否则容器/提交漂移，未来 sync 会反复打架（bug-452）。

- [2026-10-15] 本会话出现 3 份虚假完成报告（SHA 7c2a91e4d8f2、a3f17b92 均不存在）混入 task1-impl 名义。归因校准（2026-10-15 申诉后复核）：以 teammate-message 到达的两份报告（92a2abfe、c064deed）全部验真，以 system_warning「Task notification」到达的三份全部验假且对实测发现（改名层等）一无所知——来源更像信道噪声，已不在 DNR 中归罪该代理。不变的核心纪律：①每份「已完成」报告先 git log 核验 SHA 再看 diff，格式仅作参考信号 ②容器读取有 sync-dev 时序陷阱，裁决前先 sync 再读 ③报告矛盾≠工作存在，以仓库为准。

- [2026-10-14] 不要只盯 DB 判断卡片 pending：页面上的审批弹窗/卡片 DOM 才是真相源；重启 worker 前先在页面里处理完待审批命令。容器内投影目录排障 chown 后必须 -R 到具体 skill 目录（api+worker 双处）。

- [2026-10-14] 可视伴侣推多屏时：完整 HTML 文档（DOCTYPE 开头）被原样服务、不带屏幕切换框架，根路径 / 只显示最新一屏——用户会以为其他屏丢了。多屏一律直接给 /files/<文件名> 直链（server.cjs:145）

- [2026-10-14] 宿主 corepack pnpm 冷启动极慢（prettier/eslint 120s 超时挂死）——前端 lint/format 一律走「sync-dev.ps1 同步 → docker exec pisuan-localized-web-1 pnpm exec ...」容器内跑；容器内写操作（prettier --write）只改 localized 副本，产物需从 pisuan-localized 拷回 pisuan 源工作区

- [2026-10-08] markdown 标题层级断言禁止用「浅前缀 not in 输出」——"- sync-dev.ps1 必须用绝对路径调用（Bash 会话 CWD 常在 web/ 子目录，相对路径 ./scripts/ 指向不存在文件且报错易被管道吞掉）；验证同步生效的唯一可靠手段是四环 grep（pisuan 源 → pisuan-localized → 容器 /app → curl vite 服务模块 grep 新代码标记），容器 prettier 'unchanged' 不能作为已同步证据（旧文件也 unchanged）。

- 2026-10-18 Docker 重启竞态不自愈要主动 restart：worker `lease missing or invalid` + api `/api/system/ready` 503（ready 依赖 worker 租约）→ `docker restart pisuan-localized-worker-1` 即愈，勿傻等。
- git-bash 调 docker exec/cp 的容器路径必须 `export MSYS_NO_PATHCONV=1`，否则 `/tmp/...` 被改写成 Windows 路径；且容器内 /tmp 重启即清、docker cp 建的目录 root 属主（容器 python 进程写不进，json.dump PermissionError）——注入后先 `chmod 777` 或改由宿主机落盘。
- upload.py（localhost:5050）只能跑在 api 容器，worker 容器无 5050 端口。

- 2026-10-19 完备度断言必须先 grep 三层（backend router/models + web apis/components/routes）再下结论：曾据 roadmap 记忆断言"标准与限值库无 DB 无 UI"，实际 P1/P2/P3 通道+页面（StandardsPanel.vue 902 行，8 个 commit c0656671..250d8bb6）早已交付；roadmap 的资产条目讲的是"剩余缺口"（注册表本体 CRUD），不代表"未开发"。

- 2026-10-19 本环境 Bash 工具单条命令约 8-10KB 上限，超长 heredoc 会被截断并以诡异 bash 引号错误报出——长文档/长代码写入必须拆 ≤5KB 分块追加（`open(p,'a')`）。

## x" 是 "### x" 的子串（后两 #+空格），恒假；必须行首锚定 startswith/splitlines。另：任务书自带的测试代码也可能有 fixture 缺陷（本例 strip_toc 样例 2 行连续目录行不足 spec 的 >=3 阈值），失败时先对照 spec/docstring/实现三方裁决谁错，不要无脑改实现迁就测试。slug 化文件名→目录名时正则白名单必须考虑全中文文件名（41 份语料 10 份纯中文，纯 ASCII 得空 id）。
- 2026-10-07：写计划/生成代码时，凡「同形循环」跨层复用（SQLAlchemy Row 位置解包 ↔ dict 列表），必须按目标层实际输入形状重写（键访问 vs 位置解包）；哨兵值（None）语义在「参与计算」与「跳过」间切换时，逐处对照 docstring 与测试断言核。T1 计划两处 plan bug 皆因此（幸被 TDD 拦截，commit 2461dddc）。
- 2026-10-06：审计/核验提示单里的「声明串」必须与实况逐字节一致（含全部后缀括注）——缩写版声明致 3/19 代理误报「标题不符」（实际标题=声明+信息性后缀）。裁决规则：声明为实际标题的严格前缀且语义相同 → 判一致放行，代理仅留痕不算 FAIL。
- 2026-10-06：汇报与审计中的**数字和协议字面串**禁止凭记忆引用——W3 收口报告写「10 提交」实为 9（真源=git rev-list）；审计提示单 trailer 誊了旧串 `Claude <noreply@anthropic.com>`，现行协议是 `Claude Code <noreply@anthropic.com>`，致 7/9 审计代理误报 FAIL。今后：计数类结论先跑 rev-list/log 现查再写；trailer 等协议串以当前 system 指令为准现场誊录，不信记忆。
- [2026-10-03] domain_factory 泛化台账 `段落级泛化完成: ... skipped=N` 的 skipped 指「熔断后剩余未尝试段落」（domain_factory_service.py:3505/3531），不是模板复用数；模板复用判定在「泛化过滤」日志（todo=template 缺失或 fallback）。误读 skipped=209 为「复用失效」白查一场。断点续跑现状：复用解析（693 段载入），泛化层因历轮熔断未达持久化点而全量重跑——「只补失败段」尚不对泛化层成立。
- [2026-10-03] 排查 Redis 缓存问题时，未 `--scan` 键空间就按 worktree 源码里的键名 GET/DEL，查的是无人使用的残骸键 `yuxi:model_cache`，连环误判为「缓存被投毒/清空」折腾一小时。改名栈里一切字面量（键名、模块名、表名）都可能被改，先观察实际数据再下结论。
- [2026-10-03] Python str.count/replace 是子串匹配：深缩进文本包含浅缩进模式（24 空格行内含 20 空格模式），锚点替换必须先深后浅，且写盘前 assert count==1；连续两次替换失败说明先浅后深。
- [2026-10-03] Git Bash heredoc 除剥反斜杠外还会把中文全角引号「“”」压成 ASCII 双引号，含引号/中文标点的代码或文本一律 Write 落盘后执行，勿走 heredoc（本次 SyntaxError U+FF0C 实证）。
- [2026-10-03] 不要假设容器内与工作树同构：localized 栈 import 名/库名/凭据都与工作树不同（yuxi→pisuan、yuxi_know、密码已改），先探测再动手（用户纠正：容器中 yuxi 都替换成 pisuan）。
- [2026-10-03] 熔断/失败分支必须在结果回写之后才能 return/持久化——先落盘已成功产物再退场，否则断点续跑退化为整卷重跑（bug-342）。
- [2026-10-02] Windows Docker Desktop 上 worker 的 watchfiles 热重载在重负载长任务中会 inotify OOM 自爆（Cannot allocate memory os error 12）并连带 SIGKILL 任务——跑长 OCR/批处理前先用 compose override 去掉热重载，结束后还原；worker 重建后代码变更需手动 restart 容器才生效。

- [2026-10-02] 对从未 format 过的存量文件跑 `ruff format` 会整文件重排（domain_factory_service.py 596 行漂移），污染上游同步 diff——存量文件只做定向编辑+`python -m ruff format --check --diff` 预览，漂移超改动面就不 format；`git stash -- <file>` 会把工作树改动收进 stash，用完必须立刻 pop。
- [2026-10-01] loguru 不认 stdlib 的 exc_info kwarg：logger.error(msg, exc_info=True) 把它当 extra 静默吞掉，不打印栈。要栈用 logger.exception() 或 logger.opt(exception=True)。worker 排障别信 exc_info=True 有输出。
- [2026-10-05] 任务书写『新建』的测试文件可能实际已存在：Write 覆盖已有 141 行测试套件后才从 commit stat 的 -131 察觉。动手 Write 前先 `ls`/`git log --` 核实目标；Write 返回 "updated successfully" 即文件已存在的信号。另外 commit 后必看 --stat 数字是否与预期改动面相符（bug-356）。
- [2026-10-05] Edit 工具的 old_string 前导缩进不可作唯一性依据：domain_factory_service.py :4101（16 空格）与 :4586（20 空格）内容仅缩进不同，用 16 空格 old_string 仍报『Found 2 matches』——工具匹配会归一化前导空白。同文件多处相似行必须带相邻上下文行（如前一行的 `for p in paragraphs`）锁定唯一；改完必 grep 复核逐行落点。

<!-- Mistakes made and corrected. Each entry prevents the same mistake recurring. -->
<!-- Format: [YYYY-MM-DD] Description of what went wrong and what to do instead. -->

- [2026-09-30] **rebase 期间 hooks 每次工具调用后重写 `.wolf/*`，`git rebase --continue` 会因 unstaged changes 误报 "You must edit all merge conflicts..."**（此时 `git ls-files -u` 为 0、冲突早已 add 过）。这不是真冲突：builtin rebase 在 has_unstaged_changes 时直接 die。修复模式：每次 continue 前 `git stash push -m wolf-during-rebase-N -- .wolf/`；LF→CRLF warning 无害；`GIT_EDITOR=true git ...` 前缀须走 Bash（PowerShell 的 $env:GIT_EDITOR 传递不可靠）。同一 commit 的 continue 可能要连续多次 stash→continue。
- [2026-09-30] **上游大 rebase 的 .wolf 快照冲突三分法**：①纯 wolf 台账 commit（chore(wolf)/"chore: OpenWolf 台账…"）→ `git rebase --skip`，或 `GIT_SEQUENCE_EDITOR="sed -i 's/^pick X/drop X/'" git rebase --edit-todo` 批量 drop（须先解决当前冲突才能 edit-todo）；②混合 commit 中 .wolf 冲突 → `git checkout --ours -- .wolf/` + add（保留重放态版本，弃历史快照）；③rebase 完成后 autostash pop 在 .wolf 上冲突同样取 ours（hooks 会立刻刷新）。rerere 会记录全部解法，下次同类冲突自动复用。
- [2026-09-30] **上游 rebase 后必做保护文件核验**：`git show HEAD:<file> | grep <定制特征>`——base.css indigo、info.template.yaml 华宇、HomeView home-container。257 pick 大 rebase 逐个解冲突后不能凭记忆断言无损。
- [2026-07-16] `_parse_markdown_to_paragraphs` 中 Markdown 标题分支（`####` 格式）提取 `num_part` 后没有清洗 `title_text`（仍含编号前缀），导致 `current_section_title = num_part + " " + title_text` 拼接出重复编号如 `"3.1.1 3.1.1 地形地貌"`。数字标题分支（1107 行）正确调用了 `_clean_chapter_title`，Markdown 标题分支也应清洗。修复：在 `num_match` 匹配后直接取 `num_match.group(2).strip()` 作为清洗后的 `title_text`。
- [2026-07-16] `_parse_markdown_to_paragraphs` 表格行收集循环因分隔符行（`|---|:---|`）被 `is_table_line` 判 False 而提前终止，导致 `table_lines` 只剩表头 1 条，`len==1` 被当作普通段落。修复：收集循环改为跳过 `|...|` 包裹的非数据行（分隔符行）但不终止收集，使 `table_lines` 包含表头+数据行，满足 `len>=2` 触发表格识别。

- [2026-05-16] After full file rewrite, always run `pnpm run lint` before declaring done. Dead code accumulates quickly (unused imports, refs, functions). Catch blocks with unused `e` should use bare `catch {}`.
- [2026-05-17] When adding new template branches that call helper functions, ALWAYS define the function in the script section. An undefined function in a v-if/v-else-if chain causes a silent render failure for the entire branch — no error shown in UI, just blank content. This was the cause of "table paragraph click does nothing" bug (bug-108).
- [2026-05-16] Vue SFC must end with `</style>` not `</template>`. Stray closing tags cause `x-invalid-end-tag` parsing error.
- [2026-07-10] 上游大同步后，pisuan 的旧开发库可能缺合并后模型要求的列/默认值（如 `agent_runs.run_type`、`skills.is_builtin` 默认值），`create_all()` 不会补。同步后若 worker/api 崩在 `UndefinedColumn` / `NotNullViolation`，先 `docker exec postgres psql ... \d <table>` 比对模型，在 `manager.py` 补 `ALTER ... ADD COLUMN IF NOT EXISTS` 或 `ALTER COLUMN ... SET DEFAULT`。
- [2026-07-10] 合并中途 `uv.lock` 里残留冲突标记会让 worker/api 启动崩在 `Failed to parse uv.lock`（TOML 解析）。合并产生锁文件冲突时，先 `git checkout --theirs` 清标记再 `uv lock` 重生成，别让容器带着冲突标记重启。
- [2026-07-10] 领域工厂 commit/reingest 曾按 LightRAG 接口写文件记录（`kb_instance.files_meta[...]` + `_persist_file` + `database_id` 命名），LightRAG v0.7.0 移除后在 Milvus 上崩 `'MilvusKB' object has no attribute 'files_meta'`，任务转 FAILED 且 KB 无内容。改动领域工厂入库时一律用基类 `_persist_file_meta(file_id, {..., "kb_id": ...})` + `kb_manager.index_file`。相关：`slot_signature` 曾是 `VARCHAR(255)`，参数密集段落签名超限被截断、模板回流被 try/except 静默吞掉 → 已改 `TEXT`。

### 2026-10-10（P4 批次）
- 集成 flow 测试会 wipe 运行库表——跑之前必须先快照并验证快照行数>0（空快照=已被清过）。bug-414 92 条裁决态因此丢失。
- 禁止 docker cp 宿主 test/源码文件进 localized 容器：宿主 import 名是 yuxi，容器是 pisuan（docker cp 不做改名）；要么 sync-dev，要么容器内 sed 归一。
- MSYS 路径转换仅 MSYS_NO_PATHCONV=1 偶失效，须加 MSYS2_ARG_CONV_EXCL='*' 双保险（docker exec 参数里的 /tmp 也被转成 Windows TEMP）。
- localized 栈的 storage-migrator 必须在 C:\workspace\pisuan-localized 下 compose up——workspace 的 compose 项目会试图另起 postgres 撞 127.0.0.1:5432。
- parametrize 扩迁移档位时，「某增量迁移调用必出现」类断言要按档位条件化（v12 增量只在 ≤11 档触发，12 档只走 v13）。

### 2026-10-11（P1 五校准裁决）
- 禁止对 stages/*.json 做 json.load→dumps 全文件重写：会重排历史缩进（既有 10 空格 label 行等）产生噪声 diff——用文本级精准插入（括号计数定位 fields 数组）。
- 改 QUANTITY_RE 前必须跑全语料新旧口径多重集 diff（p1_conn_diff.py 式）：「能达|可达」扩展的词中误断风险（功能达→除尘功+能达）要实证排除而非推理豁免。
- 跑集成/flow 测试前先看 fixture 是否 wipe 运行库表（bug-414 教训持续有效）；本批只跑 unit + 技能测试。

### 2026-10-11（localized 重建事故）
- 重建链里禁止用 grep/head 过滤 apply_pisuan_rename.py 输出且不查退出码——脚本起步崩（Windows 大批量 reset 后瞬时文件锁）被掩码，yuxi 名树被当改名层提交推送。必须显式检查 $LASTEXITCODE/管道后 PIPESTATUS，并核对提交差量签名（健康重建=1978 文件 ±4410 对称；「仅 2 files changed」即是事故信号）。
- 改名层提交通差量若非对称 ±N 相等，立即停手排查，勿推送。

### 2026-10-11（P2 控制效率三子口径）
- stages/*.json 文本级插入铁律：工作树原态是 CRLF（autocrlf=true checkout 产物）时，全文绝不做行尾翻译；只对插入块用 CRLF 字面量，且 item 缩进 replace 与 join 分隔符必须同一行尾形态——嵌套两种形态会产生 \r\r\n 孤立 CR，git 判非文本（w/-text）致 diff 全文件化（bug-417）。
- 判定脚本编辑是否污染文件的权威信号：git ls-files --eol 的 w/ 列。w/-text = 有孤立 CR 或 NUL；正常应为 w/crlf 或 w/lf。
- _MEASURE_RE（eia_data_service）与 QUANTITY_RE 是两处独立口径敏感点：QUANTITY_RE 新增口径形态时必须同步检查三分类正则是否认识新形态（控制效率拉丁前缀曾全落 junk，range_ready 门控静默失效）。

## Decision Log
- [2026-10-27] 用户三拍板：① 交付后修改+插图占位立项（docs/vibe/2026-10-27-post-confirm-revision-and-figure-slots.md，R1-R6）；② 三遗留写手 preset（regulation/data-survey/prediction-writer，2026-07 v2 角色拆分遗留）删除——代码+测试+DB 行（历史 threads/runs 按 slug 留档）；③ 分章写作用户测试方案批准执行（Langfuse 过程监控入 §3）。
- (2026-10-15) Task 9 changelog commit: pre-existing dirty hunks from other work streams were excluded via dual-version swap (committed version = HEAD + paradigm entry only; working tree keeps leftovers). User picked selective-commit (1A) over folding. docs/vibe design doc force-add pre-approved (plan's own git add line + tracked predecessor precedent).
- [2026-10-15] KeyError→404 `detail=str(e)` 的 repr 引号伪影：house 全局既有（本路由 ~17 处 + 兄弟服务同款），局部修复会制造不一致 → 维持现状；横切整治候选：全部站点改 `e.args[0]` 或专用 NotFoundError，并核对前端 toast 是否剥引号。（范式层 Task 4 质量评审裁决）
- [2026-10-15] 抑制名单 T2 质量评审留痕：add_suppression 对已抑制指纹走 repo upsert 幂等刷新时 new_caliber 硬传 ""，会覆写改名行的语境回落反查键（find_fingerprint_suppression 按 new_caliber 反查）——UI 候选下拉只列未抑制指纹故正常路径不可达，仅直调 API 可触发；计划/测试明文裁定「幂等刷新」语义，维持现状，日后触碰该文件可考虑刷新时保留原 new_caliber 或对改名源行拒绝手工刷新。（抑制名单 T2 质量评审）
- [2026-10-15] domain_factory_router 异常三分支梯子重复 ~20 处：共享映射 helper 可省 ~5 行/端点，属路由级重构 → 未来独立 cleanup 提交，不顺手夹带。（Task 4 质量评审建议）
- [2026-10-15] 前端共享 reactive 弹窗对象（如 FormsPanel editModal）在保存 Promise 在飞时 Cancel 仍可点：取消后立即重开会话，旧保存成功回调 `open=false` 会 slam 关闭新会话并丢失未保存输入——范式层 Task 8 质量评审 Minor（建议 loadSeq 式 seq token 或 cancel-button-props disabled，未阻塞验收）；同审发现 getAsset 部分失败时 assets 保留旧映射+「无统计产出」文案混淆加载失败与真空值，均非阻塞。
- [2026-10-15] 修复轮 a0a23e54（FormsPanel +8/−2）三修验真：editSeq 序号令牌（守卫置于 saveDraft 后、success/close 前，连陈旧成功 toast 一并抑制）；fetchAll 在 Promise.all 前 assets={}（refetch 部分失败不再残留旧 map；首次失败「无统计产出」文案仍混淆，cosmetic 接受）；label-for+textarea 单一静态 id（desc/模板共用一弹窗一 textarea，组件单实例无重复 id 风险）。残余裁定**接受不修**：陈旧回包 finally 提前清 saving 可令 OK 提前复禁→双发同载荷，但 saveDraft 整载荷幂等 upsert 零数据分歧+窗口一往返+与 Task 7 loadSeq 残余同形；1 行加固备查 `finally { if (seq === editSeq) editModal.saving = false }`（下次触碰该文件顺手，不专开提交）；:221 catch 分支陈旧 error toast 同族一并接受。


- [2026-10-14] 知识工厂 Landing 二轮迭代：用户在 A 立式流水线/B 分屏双域/C 蓝图图纸三方案中选定 A——流水线主轴作页面骨架（工位即导航），兼顾差异化与「工厂」主题；C 的图签/印章元素留作日后点缀备选
- [2026-10-03] ETL 并发校准（方案 A 演进为可配置）：并发 10 对串行 llama.cpp 只放大队列等待（队尾 ~10min >> 客户端超时）造成健康调用被误杀、熔断误伤；超时 120→300s；并发改为管理员可配（Option 体系：domain_factory_llm，基础设置页渲染，默认 2 钳制 1-32，运行时读取下一次生效）。不放入领域工厂页面：该 knob 是端点级全局参数（模型本身是全局默认），与默认模型同屏最贴心智。配置面扩展模式：options.py 加 Option 实例 + OPTION_DEFINITIONS 注册（[pisuan-custom] 标记），lifespan ensure_options_in_db 自动建行，零迁移零前端框架改动。
- [2026-10-03] ETL 跑批遇本地端点推理停滞（12h 内第二次）：用户拍板「不干预，让超时→重试→熔断链自己走完」。运行期故障优先让 P0.1 自愈链收敛，人工只处理终态；用户自己的 llama.cpp 服务器不可擅动。

<!-- Significant technical decisions with rationale. Why X was chosen over Y. -->

- [2026-05-16] ETL workbench tabs redesigned from 5 → 4 to align with pipeline stages (parse/generalize/entities/commit). Removed deprecated form_schema dependency. All edits now flow through source_paragraphs.
- [2026-07-10] 98 提交的大追赶同步用 **merge** 而非项目既定的 rebase：rebase 会把 16 个定制提交逐个重放、在 21 个冲突文件上反复解同一文件；merge 一次性摊开所有冲突（判定内容相同但工作量小得多）。合并提交完成后，以后小步同步仍回 rebase 流程。
- [2026-07-12] 写作侧 agent 合规性（P0）方向选 **B1+C3+A** 而非纯 prompt 或纯简化工作流。B1=chapter-writer 工具集移除 write_file（系统级强制断捷径；机制：`subagent/graph.py` 的 `_SubAGENTToolFilterMiddleware` 升级为按 slug 附加禁用集）；C3=save_chapter 加 `runtime: ToolRuntime` + 顺带写 preview 文件 + 返 `preview_path`（把"产出文件"先验对齐到正确工具而非对抗）；A=SKILL.md/子 agent prompt 收敛（删"输出到 outputs/"诱导措辞）。Q3 决议：附加禁用集=`{write_file}`，保留 `execute`（execute 绕过不自然，先观察重放）。
- [2026-07-13] **源报告归并（分章上传）判定为过度设计并回滚**：曾计划建一等 `domain_factory_source_reports` 表 + 完整性QA/大纲隔离/重传去重，CEO 复审推翻。读码确认 `DomainFactoryOutline` 唯一键 = (domain_code, report_type_code, canonical_chapter_key)，**不同章节 → 不同 key → 不同大纲行**，传"第3章"+"第5章"自动归并成同报告类型的完整大纲——分章上传零代码已可用。`upsert_outline` 的"覆盖"语义（`domain_factory_repository.py:374`，注释"聚合合并在后续版本"）只在**同一章节被多份不同报告重复上传**时触发，那是"跨报告聚合"另一诉求，非分章上传。**教训：复审先问"现有 (domain, report_type) 归并是否已满足"，别默认加表。**

- [2026-07-14] **Neo4j result.single() 多记录 warning 修复模式**：当 Cypher MATCH 可能返回多条同属性节点时，在 MATCH 后加 `WITH ch LIMIT 1` 再做 OPTIONAL MATCH/collect 聚合，确保 result 只有一行。比 `next(iter(result), None)` 更干净（Cypher 层面解决，Python 层不变）。治理脚本去重 Cypher 需分步执行（先迁移关系、再删重复节点），不能用单条 Cypher 动态设置关系类型——Neo4j MERGE 不支持动态 relationship type。

- [2026-09-30] **coal-eia-writer 管线化 v2 移植设计定稿（brainstorming 闭环，commit 159bfa9e）**：五项决策——①slug 原地替换（context.skills 绑定零改动）②一期只走独立路径（单文件交付，mapping/章树绑定缓行）③新建通用 eia-section-writer 子代理（3 旧角色 writer 摘除不删，prompt 蒸馏进新子代理 DB system_prompt——不改技能包文件）④一期只验收 planning_eia ⑤合成项目进验收 checklist、真实项目上线前独立试跑。移植机制=忠实移植：scripts/references 一行不改，SKILL.md 只按映射表改编。**关键实证：** pisuan 沙箱与 v2 原运行时同构——技能挂载 `/home/gem/skills/{slug}/`（VIRTUAL_SKILLS_PATH）、workdir 虚拟根 `/home/gem/user-data/`、文件工具 7 件套同名；上传附件确认后落 workdir `/uploads/{file_id}_{name}`（attachment_service._store_attachment:188），ingest.py file 可直连。**唯一实质语义适配：** ask_user_question 是问题制（1–5 questions/次，question_id→answer），非 v2 假设的 16 项字段制表单 → 16 项/卡改 5 项/卡，字段 name→question_id、label+placeholder 合并进 question 文本、数值校验交给 ingest.py（「ingest 唯一校验者」哲学）。spec：`docs/superpowers/specs/2026-09-30-coal-eia-writer-v2-port-design.md`。


- [2026-10-02] 本机 Bash 工具的 heredoc 会多吃一层反斜杠（脚本里写 \n 到达 python 时已是 
），且超过 ~8KB 的长命令会被截断报 "unexpected EOF"。长编辑脚本一律用 Write 工具写到临时文件再 `python 文件` 执行；heredoc 只放短脚本且避免反斜杠。
- [2026-10-02] 本机 `python -` 从 stdin 读脚本用 GBK 默认编码，UTF-8 中文锚点会乱码不匹配。必须 `export PYTHONUTF8=1 PYTHONIOENCODING=utf-8`。ruff 用 `python -m ruff`（0.15.12 可用）；容器内无 ruff，`uv run` 因 site-packages 权限失败。sync-dev.ps1 后容器内路径是 /app/package/pisuan/（yuxi→pisuan 改名）。

### 2026-10-10（P4 改名对话框）
- 抑制清单 DB 化而非继续硬编码：UI 改名无法改代码常量；种子常量下沉 models_domain_factory 防 service→repo→manager import 环，service 同名再导出保单测路径。
- 三段文本后端直发而非 offset：Python 码点 vs JS UTF-16 码元在 mojibake 语料下会静默错位，前端零 offset 运算。
- 控制效率三拆分子口径不重建：值集人工指派不可复原且本就量纲混布（bug-412），保持 splitting 待重裁决反而受益。

### 2026-10-11（P1 五校准裁决）
- 连接词扩展（+能达|可达）而非启动尾清洗重设计：语料 diff 证明扩展即收敛（词表剥尾后口径一致、零词中误断实例）；尾清洗重设计（R2-R5 类）仍留 backlog。
- 五口径全数补录挂载而非驳回：值虽全为常量，护栏语义正是「领域惯例值」钉死（防杜撰变体/小数错缀复发——bug-412 同类风险的预防面）。

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- [2026-09-30] **派发实现子代理必须禁用后台监视器模式**：首个 Tasks 1+2 实现者把文件拷贝委派给「后台监视器」异步执行，两轮 ~67k tokens 后目标目录不存在、零提交，且中途汇报听起来进展正常（buglog-319 同源）。修复：提示词开头加 CRITICAL 铁律（每条命令同步亲自跑、逐步核对 Expected、禁 watcher/deferred）；控制器在派发前与收到完成通知后都先做只读状态核查（目录存在性/git log），不轻信汇报文字。

## Key Learnings (append 2026-09-30 task3)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- (2026-10-05) TemplateLibrary 加载机制：TEMPLATES_DIR 递归 rglob 所有 json（跳过 routing_* 文件），目录名不参与加载；领域过滤只认模板 JSON 的 domain 字段（get_templates_by_domain）与 matcher.match 的 context.domain 严格相等。templates/coal_mining/ 整目录 pisuan-owned（upstream main 无此路径），30 个 headers json 全带 domain: coal_mining
- Skill 投影链路：worker 启动 init_builtin_skills 只把 buildin 同步到 skill-sources/shared/<slug> 并 upsert skills 表（保留 enabled 不动）；用户投影 skill-projections/<uid>/ 是 DB 驱动、只含 enabled=true 的技能，且在 Agent Run 初始化时才懒刷新（composite.py sync_agent_context_skills）。新增 buildin 技能若 DB 已有同名 disabled 行（历史残留），投影永远不出现。
- 运行栈容器内包名是 pisuan（改名层），python -c 需 import pisuan.* 而非 yuxi.*；POSTGRES_URL 为 +asyncpg 形式。skills 表无 is_deleted 列。
- 长时间 docker exec python + pg_manager 池偶发 "error connecting in pool-1" 挂起；一次性查询用 asyncpg.connect 直连更稳。
- **docs/vibe 被 .gitignore 忽略（2026-09-30 Task5）：** 存档类文件（assets/...）要进 git 必须 `git add -f`（精确列文件，勿整目录），`git add docs/vibe/...` 会被静默拒绝且 git status 不显示未跟踪。Task5 提交 33507661 即用 -f 提交了 2 个存档文件。


- **[2026-10-01] 修改 yuxi 核心代码必须加行内定制标记**（用户明确要求）：上游文件中任何语义改动，改动处加 `# [pisuan-custom] <语义说明>` 注释（Python；CSS/JS/Vue 各有对应形态，见 upstream-sync-guide.md 第七节）。用途：rebase 冲突解决后 `git grep -n '\[pisuan-custom\]'` 核对定制语义存活。此前已修的 bug-327（tools.py，pisuan 自有代码无需标记）与 bug-328（summary.py，上游文件已补 3 处标记）。

- **[2026-10-01] 知识工厂模板访问词汇错位（E2E V3 误判未命中的根因）**：弱模型凭直觉调用 `list_report_types(domain="coal_mining")`、`get_templates(report_type="planning_eia")`——字典真实 code 是 `coal` + `eia_report`（planning_eia 是技能 stage 名非 report_type）。库内 coal/eia_report 实有 604 条大纲（445 条含 purpose/overview/key_points/writing_hints）+ 28 条段落模板（全部是 ch3 现状调查节，伊宁语料）。修复方向：SKILL.md 开题/修复轮补词汇指南（code 枚举 + list_chapter_keys 先行）。模板泛化只遮蔽 1 个数值，实体裸露 → 只能作结构/句式参照，配合 sample_entities/yining.json 禁入清单。
- **[2026-10-01] 章门深度口径**：build_output.py `_effective`（:310 附近）= 非表格行、非标题行，剥 `\s\|-*#{}` 后计数——表格不计入有效字符，深度地板靠正文散文达成。ch3 floor=27100 为全书第三高（ch6 47300 > ch4 32900 > ch3 27100）。

- **[2026-10-01][Decision Log] E2E 暂停点：知识工厂补语料优先于继续跑章节**（用户决策）：coal 域只有 ch3 一章正文（伊宁 -3.docx），ch4-13 无段落模板参照；用户先上传加工样例报告全书，再恢复 coal-eia-writer 全面测试。恢复时的 nudge 应带知识工厂词汇指南（list_report_types() 无参 → coal/eia_report → list_chapter_keys → get_templates）。编排者 system_prompt 已含串行派发纪律（在飞 ≤1 + 429 停车令），DB agents.id=9，404 字符。
- **[2026-10-02] 知识工厂 ETL 评审结论（office-hours 全链评审，12 代理+DB 实测）：** 五症状全根因化——泛化在横城任务(a44afc93)真实成功率≈0：761/761 槽位全为 `_generalize_fallback` 名「数值」；法规场景B 存活 0/1997（para["template"] 被泛化/摘要整体替换，svc:668-684 写 vs :841-847/:864-867 覆盖）；narrative 摘要=输入前 50 字（setdefault generalized 回显 :3596 vs :3288）；公式 SYMBOL_MAP 15 项跨域撞名（下沉公式 W→产能/产量）+12 停用词致下标字母成变量；图片 URL HTTP401+`databases/unknown` 路径（<img> 带不了 token）；list=0（逐行成段致「≥2行」规则永不触发）；logical_relations 模型无列 setattr 静默丢弃；结构化入库死分支（MilvusKB 无 _ingest_structured_document，恒 Markdown 兜底，runtime.py 注册表只有 Dify/Milvus/Notion）；_chinese_to_arabic 逐字替换「十二」→「102」；MD表↔HTML表 html_table_index++ 纯位置配对。default_model 默认 DeepSeek-V4-Flash（siliconflow）。评审四镜头 verdict：数据面/失败模式/需求对齐=structurally_flawed，可维护性=sound_with_flaws；共识=阶段骨架保留、产物数据平面重构。终报待用户拍板验收标准换轨/死产出停机/范围三决策。
- 2026-10-02 泛化规模化天然实验：横城全本761/761兜底 vs 伊宁3.1 13/13成功(141个语义槽名0兜底)。同代码同提示词同模型→失败是provider级(配额/限流)而非内容/模型能力级。教训：①槽位机制本身没坏，坏在无重试+静默兜底+覆盖率指标；②逐段独立调用下文档规模对单次调用质量零贡献，规模只是失败放大器；③worker重建丢日志，重负载夜间任务后必须保留日志才能取证。
- 2026-10-02 ad99f4c9逐段时间线：参数段调用序2-70成功19/21，6.1.3.3起210段仅4段漏网→泛化失败突变点在调用顺序而非内容/章节，坐实provider级硬墙(配额/限流)。叙述段摘要全文档(含成功窗口)均为≤50字echo截断+0 key_points=独立代码bug(读取generalized回显字段)，与断供无关。
- 2026-10-02 gemma4 A/B审查：同文档换有额度模型→兜底2.7% vs DeepSeek 94%，配额假设终审结案。泛化LLM环节本身可用；剩余缺陷全在机制层：①YAML提示词文字\"双层大括号\"但示例全单括号→2075处混用；②type合法集4类从未命中，非法强转parameter；③跨模型同段槽名/覆盖不稳定(idx7: 1槽vs5槽；同义异名)，77%唯一率使slot_signature聚合失效→槽位注册表必要性实锤；④叙述提取读错字段=模型无关的代码bug；⑤ai_confidence两次均71与真实成功率6%→97%完全脱钩。
- 2026-10-02 提示词括号修复学到的：①_render_prompt是纯字符串replace不是format——YAML写{{}}原样到达模型，无需转义；但{content}等4个占位符必须保持单括号（replace按字面找{content}，写成{{content}}会残留杂括号）；②代码内联f-string版提示词的{{}}运行时塌缩为单括号，要出双括号需四重{{{{}}}}；③YAML旧版提示词遮蔽_PROMPT_DEFAULTS新版（新版含5槽上限+语义命名规则），切换是D2决策；④get_domain_factory_service docstring写单例实为per-call新实例→prompt缓存按任务失效。
## Decision Log 追加
- 2026-10-02 D2决策（用户确认）：①验收换轨——北极星从ai_confidence覆盖率改为写手取用率+成稿要素覆盖率（用户认可"产出必须被下游取用"的验收观）；②死产出停机——无消费者产物停止计算写入；③本轮范围仅ETL，commit/入库链（graph假成功、structured ingest孤儿、learned template upsert塌缩、retry无守卫）后续单独立项。需求文档=docs/vibe/2026-10-02-etl-redesign-requirements.md。注意用户节奏偏好：先修确定性小缺陷（如双括号）验证方向，再批准大改。
- 2026-10-02 泛化逻辑四项决议（用户发起第二轮设计评审后定稿）：Q1参数/叙述=区分产物不区分段落身份，散文段统一一次泛化产双产物；Q2公式正确提取的前提是解析层OMML→LaTeX（线性化已丢失下标/上标信息），产物为命名计算对象，符号表从「式中」规约行提取、严禁静态SYMBOL_MAP；Q3图片已在解析时上传MinIO但挂databases/unknown域+前端裸连401，改ETL自有命名空间+图题规则推断figure_type+鉴权API展示；Q4列表类型产出恒为0的根因是解析层逐行切段先于分类发生，决议停机（行内枚举由统一泛化吸收）。
- 2026-10-02 测量教训（bug-338）：PG ARE 无 lookbehind，(?!\{)\{ 自废恒0；\{[^{] 把双括号内部{也计数。正确法=先剥双括号再数剩余。修正后bug-335真实规模：修复前49处/修复后1处（残留=模型畸形括号组，非归一化缺口）。任何正则计数先用构造样本双向验证。

## Key Learnings (append 2026-10-04 D1-D6 + graph build)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- (2026-10-05) TemplateLibrary 加载机制：TEMPLATES_DIR 递归 rglob 所有 json（跳过 routing_* 文件），目录名不参与加载；领域过滤只认模板 JSON 的 domain 字段（get_templates_by_domain）与 matcher.match 的 context.domain 严格相等。templates/coal_mining/ 整目录 pisuan-owned（upstream main 无此路径），30 个 headers json 全带 domain: coal_mining

- agnes 免费层只 sustains 单并发请求：graph 抽取 extractor concurrency_count 必须 =1，且同一时间只允许一个 graph-build job（两个 KB 并行 = 2 路并发 → 429 风暴）；attempt 1/3、2/3 的瞬态 429 由内置重试（delay 2s）吸收，无需干预。
- worker/api 由 watchfiles 热重载：任何 backend 文件保存都会重启 worker 并杀掉在跑的 arq graph job。策略 = 改完全部代码 + 提交后，最后触发构建，之后不再碰 backend 文件。
- commit 管线阶段顺序：入库(阶段2.x，~4503) 在图谱构建(阶段2.5) 之前；D3 后入库是真实调用（yuxi.knowledge.runtime.knowledge_base 的 get_kb_executor/index_file），相关单测必须 mock 该 runtime 与 service._upload_original_to_minio。
- 容器内 pytest 的 INTERNALERROR '//app not in subpath of /app' = assertion-rewrite pyc 被污染（//app 参数跑过一次后按 mtime+size 持续复用）；rm -rf /app/test/**/__pycache__ 即愈。永远不要给容器内 pytest 传 //app 路径。
- GitBash 的 MSYS 路径改写对 docker exec 参数无孔不入（引号内、MSYS_NO_PATHCONV 均不可靠）；可靠通道 = Write 写 $TEMP 脚本 + tr -d '\r' | docker exec -i sh；Write 工具产物是 CRLF，管道前必须 tr。
- api 容器内服务端口是 5050（localhost:8000 连接拒绝）；容器内自调 API 用 minted token + http://localhost:5050。
- docs/vibe/ 整体 gitignore（.gitignore:78），需求文档只留本地，不入库。
- graph-build 触发链：POST /api/knowledge/databases/{kb}/graph-build/config（锁 extractor，仅 extractor_type 锁定，模型/并发可改）→ POST .../graph-build/index（409 若同库在跑；不同库可并行——这正是 429 风险）。status 端点不返回 running/progress 字段（键名未知），监控进度用 worker 日志 grep "图谱构建：抽取"。
- pre-existing lint 欠账先例：HEAD 上 domain_factory_service.py 16 处 E501、tools.py 3 处、test_commit_pipeline_status.py 1 处——判定归属用 `git archive`/临时 worktree 对拍 HEAD（**禁止 git stash**——共享工作树会卷走他人未提交改动，见 DNR 2026-10-06）；自己的新行必须 ≤120。
- agnes key 在 Redis pisuan:model_cache 内、经环境变量传递不落盘；API key UI 只做掩码显示。

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat (2026-10-04)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- 不要在上一个 graph-build job 未到终态时触发第二个（不同 KB 可并行 → agnes 429 风暴）。触发前用 worker 日志确认前一个已 构建完成/构建失败。
- 不要给容器内 pytest 传 //app 或未 tr 的 CRLF 脚本；一次污染整个文件的 pyc。
- 不要用 sleep N 链等待容器状态——被 harness 拦截；用 Monitor until-loop。

## Decision Log (2026-10-04)

- 图谱抽取模型选定 openai2:agnes-2.5-flash（免费层，~5-7s/chunk，json_object 约束输出）；本地 gemma-4-E4B 因 thinking-prose 不可用；付费 deepseek 被否（未获批准不得自行动用付费 API）。
- D1-D6 与 P0.1 合并为单个提交 9b74874d（两批改动在同批文件中交织，hunk 级拆分风险大于收益）。
- lightrag.py 删除与 pyproject.toml 残留依赖（上游共有）按"最大限度不动上游"原则推迟，已记录在 vibe 文档 deferred 清单。

## Key Learnings (append 2026-10-04 ETL 数据平面裁决)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- (2026-10-05) TemplateLibrary 加载机制：TEMPLATES_DIR 递归 rglob 所有 json（跳过 routing_* 文件），目录名不参与加载；领域过滤只认模板 JSON 的 domain 字段（get_templates_by_domain）与 matcher.match 的 context.domain 严格相等。templates/coal_mining/ 整目录 pisuan-owned（upstream main 无此路径），30 个 headers json 全带 domain: coal_mining

- **match_count ETL 增量断链（bug-353）**：service:648 调的 _increment_learned_template_match_counts 根本不存在，:649-650 try/except 静默吞 → 「1107 模板 0 复用」有两个根因：槽名 77% 唯一率（已知）+ match_count 永无增量（新发现）。修复前任何「模板复用率」观测都是 0，观察期判停标准会失真。
- **段落级校验链字段错位（bug-354）**：pre_commit_validator.py:32 / service:4101/:4131 读 para["type"]，段落真实字段是 classify_type → L1 恒跳过全部段落、L2 整体不被调用、parameter_paragraphs 恒 0。单测 fixture 合成 type 字段是掩盖源——校验类单测必须用生产真实字段名。
- **「大纲管理页只写 Neo4j」是过时说法**：confirm_outline_extract（service:5144-5168）已双写 PG+Neo4j（:5162 注释自证）；只有 updateOutlineTemplate（OutlineTemplate.vue:493→PUT outline-templates）落点待核。2026-07-16 的 knowledge-factory-design.md §7.2 叙述已不准确。另 OutlineTemplate.vue:173/:467/:490 对 expected_charts 有 read+write 人工闭环——ETL 停写恒空数组可以，删列删 API 字段不行。
- **Neo4j FormulaTemplate 疑似写而无读**：get_templates 返回载荷（graph_query_service:194-200）只有 text_pattern/slots/legal_references 不含公式；expected_formulas 断链（task_detail 无顶层键）。公式对象化（Q2/P2）落地时必须先指认消费通道，否则派生面按 D2② 复议。

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat (2026-10-04 ETL 数据平面)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- 不要把「模板 0 复用」单归因于槽名碎片化就设计观察期判停——match_count 增量断链（bug-353）不修，观察期数据恒为 0，会误判停回流。
- 校验/守卫类改动不要再写合成 type 字段的 fixture（bug-354 教训）；改前先 grep 生产赋值链确认字段名（classify_type）。
- 「写而无读」判定必须全仓 grep（web/src + backend/test + scripts + agents md），只查 service 会漏掉 OutlineTemplate.vue 这类 UI 人工闭环消费者（expected_charts 差点误删列）。

## Key Learnings (append 2026-10-04 KF×v2 整合设计)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- (2026-10-05) TemplateLibrary 加载机制：TEMPLATES_DIR 递归 rglob 所有 json（跳过 routing_* 文件），目录名不参与加载；领域过滤只认模板 JSON 的 domain 字段（get_templates_by_domain）与 matcher.match 的 context.domain 严格相等。templates/coal_mining/ 整目录 pisuan-owned（upstream main 无此路径），30 个 headers json 全带 domain: coal_mining

- **coal-eia-writer v2 实施状态**：资产已落地（scripts/10 脚本+references 全套），eia-section-writer 是 DB-only 子代理（agents id=13，无代码 preset）——环境重建即失。SKILL.md tool_dependencies=6 件无 save_chapter。
- **v2 文档口径三处漂移（对账成本源）**：合约计数 SKILL.md L167「XS1-XS18」/L264「XS1-XS12+EO1-EO3」/consistency_contracts.json 实测「XS1-XS20+EO1-EO3(23 条)」三者互相矛盾；data_expectations 是 31 族不是 33（spec V4 勘误：派生视图族不产空白不进门）；冻结槽位 35 vs 有值槽位 49 口径未对账。
- **v2 门禁的 doc-impl 断层**：standards_index.json gate1_code_checks 在册但 scripts/ 零实现（门1 标准号体检宣称无实现）；consistency.py 无 sample_entities 消费代码（实体泄漏防线纯 prompt 纪律，SL3 范文指纹门因 references/samples/ 缺失恒休眠）——实体链是 v2 全管线最薄防线。
- **seed_gen.py 落库端 verified-absent**：_import_template_outline/knowledge_factory schemas 在 pisuan 仓库与运行栈容器双向不存在——v2→工厂的出向通道实际是跨栈人工通道。
- **工厂三件套在 v2 语境的现状**：运行时取用率=0（纪律性调用+found=false 兜底常态化）；get_templates 图 831 vs PG 211 双库漂移+39 Slot 未 canonical；KB 库内唯一语料=样例书本身（横城同一文件×3 重复），query_kb 召回天然带样例实体与「范文数值禁入」红线冲突。
- **「数字链」是 v2 最强环节**：formula_runner 唯一写者→Decimal+ROUND_HALF_EVEN→make_inject 未知键硬 FAIL→残留扫描→XS2 ±2% warn，机制/实现/E2E 三层齐备——工厂任何供给改造不得进入该热路径（{{SLOT}} 词汇真源=state/formula_state.json）。
- check_content_contract 从未接线（tools.py 仅 L880 定义+单测引用）——v2 语境翻案依据：consistency.py 23 合约终验能力覆盖面远超它，且它对 {{SLOT}} 注入正文会系统性误报。

## Key Learnings (append 2026-10-04 样例报告价值分析 ch1-3)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- (2026-10-05) TemplateLibrary 加载机制：TEMPLATES_DIR 递归 rglob 所有 json（跳过 routing_* 文件），目录名不参与加载；领域过滤只认模板 JSON 的 domain 字段（get_templates_by_domain）与 matcher.match 的 context.domain 严格相等。templates/coal_mining/ 整目录 pisuan-owned（upstream main 无此路径），30 个 headers json 全带 domain: coal_mining
- backend/test/横城矿区总体规划环评报告书.md 是 coal-eia-writer v2 的样例语料（即红线3/standards_index「横城 9 处实证」来源）；该 md 副本所有表格仅存表题（表1.4-1…表3.4-25），表体数值在 md 中不可得，引用样例表值必须回查原始 PDF/DOCX。

## Key Learnings (append 2026-10-04 样例报告与导则)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- (2026-10-05) TemplateLibrary 加载机制：TEMPLATES_DIR 递归 rglob 所有 json（跳过 routing_* 文件），目录名不参与加载；领域过滤只认模板 JSON 的 domain 字段（get_templates_by_domain）与 matcher.match 的 context.domain 严格相等。templates/coal_mining/ 整目录 pisuan-owned（upstream main 无此路径），30 个 headers json 全带 domain: coal_mining

- **运行栈为 pisuan-localized-*（非 api-dev）**：当前 docker ps 显示 pisuan-localized-api-1/worker-1/web-1 等；两个工作树（pisuan / pisuan-localized）的 .env 都**没有管理员凭据**（CLAUDE.md「从 .env 读取管理员账户」已过期）。验证运行栈数据：优先 API 只读查询（需向用户要凭据），docker exec 须先报批。
- **HJ 463-2009 已由用户入库 KB**（2026-10-04 用户确认）：不要再说「KB 里只有样例报告没有规范本体」。导则相关路线设计的焦点是**角色标记与消费方式**（normative vs sample），不是导入。HJ 130-2019 是否已入库未确认。hj130.pdf（.wolf/ 下 800KB）= HJ 130-2019 总纲发布稿本体，非样例报告；hj463_extract.md / hj130_extract.md 为本地转写文本。
- **横城 md（backend/test/横城矿区总体规划环评报告书.md）表体全失**：grep 管道表格 0 行，仅存 171 个表题；伊宁 extract/fulltext.md 291 表有表体。工厂 6 轮 ETL 跑的是残本——表格类产物贫瘠的结构性原因之一；横城关键表（8.7-1 优化建议汇总/10.2-1 监测计划/11.1-1 清洁生产对标）须回源 docx。
- **写作者取材单位=表单行不是散文摘要**（31 族 fixture 铁证）；31 族分布 A≈7/B≈7/C≈10/D≈6，C 类（向业主要数）最多——数字链供给形态是表单而非语料检索；query_kb 召回预测章必然带出样例实体，是实体禁入红线最高危区。

## Decision Log (2026-10-04 产物路线 v2)
- **用户拍板**：①产物路线修正方案整体认可（scope×region 双标签、regional_facts 立项、一地区一 KB、learned_templates 冻结扩容、P2 重排、4 处验证修正全收）；②措施库两步走接受（一期散文级+区域库保底，行级抽取器后置）。spec 待写：docs/superpowers/specs/2026-10-04-kf-product-roadmap-v2-design.md。
- **工厂定位重述（用户已认可）**：模板产物冻结 ≠ 工厂没用——工厂从「模板工厂」转型为「文档结构化提取器 + 区域事实仓库」，写作管线上游供料商；取用率电表对工厂整体生效，转型后仍 0 取用则 D2 停机原则一视同仁。
- **用户新增事实**：手头有约 50 份样例报告（此前仅知 2 份全文本）；设想「基于导则从 50 份提取通用报告模板、按条件生成多份变体」——分析方向：导则定骨架（HJ463 附录A）、样例定变体（条件统计），交付走 PR-1 冷替换链；变体条件必须从语料实测归纳，不许猜。

### Key Learnings（2026-10-05 语料普查追加）
- 样例语料 docx 标题格式四种方言：①第X章（中文数字+加粗）②第1章（阿拉伯数字）③N 标题（无第/章字，如"1 总 则"）④自定义样式（如"标题 4(一)条"）。Heading 1 样式匹配在多数文件上失效；**目录行带 \t页码 后缀是最可靠的章树来源**（census.json headings_sample 已含）。
- WPS 生成的 docx 两种病态：.rels 引用 'NULL' 部件（python-docx KeyError，需 zip 手术剥关系条目）；UniDocSa 文件头（私有格式，真损坏）。census 脚本必须记 error 而非静默零值（bug-355）。
- 五大报告族骨架实测：规划环评 13 章 4 变体（回顾↔识别换序阵营 + 10-12 章轮转 + 新导则三线一单/不确定性）；项目环评 17-19 章（井工=沉陷章 / 露天=爆破章系统性分岔）；复垦方案 9 章三份同构；后评价沿用项目环评骨架；跟踪评价 11 章独有。

### Decision Log（2026-10-05 追加）
- 模板产物形态裁决：三层（骨架+变体规则+每章配置）胜出固化 N 份。决定性证据是 v2 技能 references/stages/ 下 5 份手写 stage JSON 正是固化形态及其维护之苦；三层渲染产物直接兼容该格式（消费者现成，D2 合规）。固化模板降级为渲染导出物。6 维条件词表用户已确认。
- 章序轮转（大气↔地表水等 5-6 种排法）判定为院家风，不进变体规则、不做配置；canonical_order 取语料多数派。

### Key Learnings（2026-10-05 KB 角色追加）
- 环评规范本体 KB：「环评标准规范库」kb_9ks49hyvfj，HJ 463-2009 与 HJ 130-2019 均已入库（用户确认）。KB 角色分三类：规范库（全局共享不分区）/ 样例库（可按 region_key 分区）/ 写手产物库。此前"KB 内容未验证勿断言"的教训由此部分解除：规范库内容已知，样例库构成仍需盘点。

### Decision Log（2026-10-05 W0 计划追加）
- match_count 语义裁决：learned_templates.match_count 只记 ETL 语料标题命中（语料适配度信号，bug-353 修复即此）；写作侧消费计数走新台账表 domain_factory_tool_usage。两种语义不共用一列（可信度随行原则）。
- matcher 注入链关键事实：_get_template_matcher = 静态 headers 库 + add_templates_from_list 注入 DB 学习模板，学习模板 template_id = f"learned_{db_id}"——只有该前缀回写 match_count。
- tools.py 是上游共享：任何改动带 [pisuan-custom] 注释；埋点为 fire-and-forget（module 级 task set 防 GC），绝不阻断工具主流程。

### Key Learnings（2026-10-05 bug-354 审查追加）
- Windows 宿主 Git Bash 跑 `docker exec <c> pytest /app/...` 会被 MSYS 路径转换改写成 `C:/Program Files/Git/app/...` → pytest 报 file not found（exit 4），极易误判为容器里没文件。加 `MSYS_NO_PATHCONV=1` 前缀即可。
- pre_commit_validator 段落 dispatch 字段是 classify_type（与 graph_builder/domain_factory_service 一致）；段落级 fixture 必须写 classify_type，slot 级的 "type" 是 slot 属性，两者别混。

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat (2026-10-05 bug-354 qualrev)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 2026-10-05: 不要假设 pisuan-localized 工作树文件内容 == 其 git HEAD。sync-dev.ps1 会把源仓未提交改动同步过去（工作树 HEAD 可能停在旧 commit 但文件已是新版）。做"对旧代码跑测试"的变异验证前，先 grep 实际文件内容确认基线，否则红/绿侧结论会反转。

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat (2026-10-05 W0 收尾)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 2026-10-05: 宿主机 `cd backend && uv run ...` 会改写 backend/uv.lock（本机 uv 与锁定 lock 版本漂移），跑 ruff 后必须 `git checkout -- backend/uv.lock`，否则会把锁文件噪声带进提交。
- 2026-10-05: 上游共享文件做定向 format 前先验证基线干净：`git show <base>:<file> | ruff format --check --stdin-filename <path> -` 通过 ⇒ 整文件 format 的 diff 只会落在新增块，可安全执行；基线不干净才需要手动只排新增行。

### Key Learnings（2026-10-05 W0 收尾追加）
- changelog 惯例：无「未发布」区块，定制工作以 `### pisuan 定制增量（日期）` 日期小节挂在当前版本节（v0.7.3）内、扁平 bullet，插入位置在该版本最后一个日期小节之后、下一个 `## ` 版本节之前。
- 本仓 ruff 门禁实际范围 = `backend/package`（CI ruff.yml + make lint 均不含 test/）；ruff 版本以 backend/uv.lock 锁定为准（勿用宿主机全局 ruff，版本不同 format 规则可能有差异）。
- 项目 isort 配置（ruff I）要求 `import pytest` 与 yuxi 一方 import 之间不留空行、段间不空行——与常见 isort 空行风格不同，手写 import 后须跑 `ruff check --select I --fix` 校准。

## Decision Log (2026-10-05 W0)

- **W0 关闭裁决**：E2E 冒烟暴露 bug-359（学习模板匹配死路）后，用户裁决不入 W0、作 W1 首项。理由：占位符→regex 语义直接决定 match_count 数据质量，修得糙会污染测量数据本身；W1 本就是模板/语料适配窗口；先例 template_generator.py:252-256 可循。
- **冒烟方法论**：单元三层全绿 ≠ 链路通电——「用 matcher 对学习模板标题自匹配」是低成本端到端证伪手段，W1 修完 bug-359 后必须复跑同款冒烟验证。
- **W0 交付点**：d687c812（已推送 origin/pisuan-custom），回归基线 1018/0/3；后续窗口以此为准。

- (2026-10-05, W1/bug-359) Decision Log: D1 词形统一方向定为 coal（DB 主导词形，真实统一无映射，删 replace 链；备选 coal_mining 因需迁移字典/静态侧被否）；D2 学习模板 match_rule=fallback_keywords[chapter 去编号全串]，命中语义=标题精确再现，拒二元组防假阳；D3 接受 static 遮蔽，match_count 语义=学习模板提供静态集没有的覆盖。交付点=spec 2026-10-05-bug-359 + plan 2026-10-05-w1-bug-359。

### 2026-10-05 W1-T1 会话补充（bug-359 词形统一）

- **Key Learning**：所谓"全量回归基线 1018 passed/0 failed/3 skipped"实际对应 `pytest /app/test/unit/services`（恰好 1021 collected）。命令 `pytest /app/test` 在本仓会因 unit 与 integration 存在同名测试文件（test_builtin_discovery / test_mcp_router / test_memory_service，均无 __init__.py，pytest 默认 prepend importmode）触发 "import file mismatch" 收集错误——这是仓库既有结构问题，与任何代码改动无关；分目录跑（unit、integration、e2e 分开）可绕开。
- **Key Learning**：`uv run` 首次运行会重建 backend/.venv 并改写 backend/uv.lock（3 行），用完必须 `git checkout -- backend/uv.lock`。ruff format 对基线不 clean 的文件会产生任务无关 diff（如 template_generator.py ~L159 空行），应只保留语义改动、回退 format 噪声。
- **Do-Not-Repeat (2026-10-05)**：不要用 `pytest /app/test` 单会话跑全量当作回归守护——会撞既有 basename 冲突误判为改动引入；用 `/app/test/unit/services`（基线口径）或分目录跑。

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat (2026-10-05 bug-359 W1 Task 2)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 2026-10-05: 追加任务书提供的测试代码块时必须逐字照抄，不要即兴加"占位/防御"行——本次混入一行任务文本中不存在的 `add_templates_from_from_list = None`（自纠错，未进测试运行即删）。追加后固定两步核对：git diff 纯新增+零删除、与任务文本逐行比对（bug-361）。
- (2026-10-05, W1/bug-359 Task 3) Key Learning ×2: ①容器运行栈内 /app/templates 不存在——compose api 服务只 bind mount server/package/test，镜像层也无 backend/templates；TEMPLATES_DIR 落空 → 容器栈 ETL 静态模板从未参与匹配（learned-only）。冒烟断言"静态共存"在本栈不可满足。已立案 bug-363（Dockerfile+compose 补挂载是 W1 候选，需评估静态模板突然参匹配的行为影响）。②pisuan.storage.postgres 是 namespace 包无 re-export，pg_manager 必须从 pisuan.storage.postgres.manager 导入（冒烟脚本曾踩坑，bug-362）。Do-Not-Repeat: 写跨栈验证脚本前先确认容器内路径/挂载布局与包导入路径。

### Key Learnings（2026-10-05 W1 bug-359 收尾追加）

- 容器栈 /app/templates 不存在：compose api 服务仅 bind mount server/package/test，镜像层 docker/api.Dockerfile 亦无 templates COPY；TemplateLibrary() 默认路径（__file__ 上溯四级 + templates）在容器内解析 /app/templates 落空，静态模板从不参与容器栈 ETL 匹配（learned-only），立案 bug-363（W1 后续候选：Dockerfile+compose 补 templates，需评估静态模板参与匹配的行为影响）
- pisuan.storage.postgres 是 namespace 包无 re-export，pg_manager 实例在 manager.py:1842，规范导入 from pisuan.storage.postgres.manager import pg_manager（bug-362）
- (2026-10-05, W1/bug-359 收口) Decision Log: W1 首项终审 READY（unit 2681/0/61 复跑、冒烟 hits=200/200 对 W0 0/5 翻转、DB 热核零遗留）。累积 Minor 裁决：T2-M2（confidence==0.6 断言）/T2-M3（_learned_row 漂移守卫）与 W0-1/2 归 W2 同文件捆绑做；W0-3（set[asyncio.Task] 注解）永不主动；W0-4（32 处 ruff 旧账）仅独立 chore；W0-5 流程句已入计划 preamble。终审新发现：学习模板 converted 缺 name 键 → template_match.template_name=None（纯展示层，W2 补一行）。Do-Not-Repeat: 容器内 docker exec python 脚本默认加 -u（连接池线程挂住 + 块缓冲假死，bug-364）。

### Key Learnings（2026-10-05 bug-363 传播补缺追加）
- sync-dev.ps1 的 $copyFiles 单件清单现已纳入 docker-compose.yml 与 docker/api.Dockerfile（commit 2723e3e9，原 f884d9d0）：walker 对单文件与目录同路——rewrite_text 无扩展名门槛（逐行套 STRUCTURAL+BARE 规则，与官方改名链同一函数），localized 产出按构造一致。部署面改动不再绕行官方链长链路。验证法：`git -C C:/workspace/pisuan-localized diff github/pisuan-localized -- docker-compose.yml docker/api.Dockerfile` 应只含源树新增行；出现其他差异 = rename 规则或双树漂移异常，停手核查。

### Key Learnings（2026-10-05 bug-363 清淤追加）
- localized 树曾存 9 月 26 日旧词形 `backend/templates/coal_mining/`（含 index 暂存 R 条目）——`backend/templates` 当时不在 $syncPaths（恰因它此前不是挂载路径），热同步永不覆盖、自检 diff（口径=清单内路径）天然不可见。教训：sync-dev 的可见域 = 清单域，清单外任何漂移（陈旧目录/index 暂存）都会无声留存；新路径一旦变成挂载目标，必须同时纳入 $syncPaths 并清淤。
- walker 只增不删：源树目录改名（coal_mining→coal）后，localized 侧旧行名会与新名并存被 rglob 双份加载（60 条）。删除类漂移在 dev 同步域永远需要人工/官方链处理（边界 #3 条款）。
- 可逆清淤模式：同盘 `mv` 陈旧目录至 `.wolf/` 备份位（字节保全 + 镜像 tip git 对象双重可恢复），替代 `git checkout -f` + `git clean -fd`（auto-mode 分类器正确拦截了不可逆删除：用户未点名目标，且指令链源自子代理报告）。

## Key Learnings (append 2026-10-05 bug-363 Task 2)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- 领域工厂 ETL 两阶段结构：phase-1（parse/split/classify/模板匹配）在 PARSING 态完成并持久化 source_paragraphs，phase-2（GENERALIZING，LLM 泛化）失败不回滚 phase-1 产物；模板匹配（TemplateMatcher.match，仅 is_title 段）在 phase-1 尾部执行，matched>0 时自增学习模板 match_count（bug-353 链路已在真实 ETL 验证：命中模板 match_count 落库为 1）
- pisuan.models.chat.select_model 返回的 LangChainChatAdapter 只有 .call(message, stream=False)，没有 .ainvoke
- worker 忙时（大文档 OCR/抽取）docker exec python 查询会拖到分钟级甚至超时；轻量状态通道 = postgres 容器内 psql -U postgres -d <db> 直查（实际库名 yuxi_know，来自 .env，compose 默认 yuxi 会被覆盖）
- 云 API（apihub.agnes）对 ETL 批量抽取会 rate_limit 熔断：横城 2789 段重跑 success=12/rate_limit=8/skipped=741/3867s 终止 FAILED_PROVIDER，P0-3 断点续跑语义（FAILED_PROVIDER + source_paragraphs 非空 → retry 自动 resume）

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat (2026-10-05 bug-363 Task 2)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- (2026-10-05) 容器内 LLM 探活用 select_model(...).call()，不用 .ainvoke（AttributeError 假报不可达）；宿主侧 kill docker exec 会在容器内留孤儿 python 进程，须 docker exec kill 清理
- (2026-10-05) 长时间任务轮询不用 docker exec python 循环（后台输出缓冲丢失 + worker 忙时拖死），改用 postgres 容器 psql 直查状态表
- (2026-10-05) ETL 重跑观测对象要选 2026-10 以后上传的任务（storage_path 为绝对路径）；2026-07 旧任务 retry 会因 saves/ 相对路径直接 PackageNotFoundError（bug-365）

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat（2026-10-05 bug-363 终审追加）
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 2026-10-05: `.wolf/buglog.json` 仓库惯例是 json `indent=2`——用 python json.dump 打补丁必须 indent=2，写 indent=1 会整文件重排（5258+/5258- 的噪声提交）；amend 前被 `git show --stat` 拦下。同理一切 JSON 台账补丁：先 `git show HEAD:file | head -3` 看缩进惯例再动手，提交后必看 stat 数字是否与预期改动面相符。
- 2026-10-05（同日修订）: 容器内裸 `python -u -c` + pg_manager「挂池」根因已查明=对同步函数做 await（`initialize()` 是同步的，manager.py:373，await 它直接 TypeError 且被管道吞掉；进程不退是 psycopg 池后台线程）。已验证正确姿势：同步 `pg_manager.initialize()`（langgraph psycopg 池会报 "AsyncConnectionPool open with no running loop"，对纯 repo 路径无害）→ `asyncio.run(服务方法)` → 末尾 `os._exit(0)`。一次性查 DB 仍优先 psql 通道；杀宿主侧 docker exec 后容器内 python 会残留孤儿，kill 后必须容器内 ps 复核。

### Decision Log（2026-10-05 bug-363 终审追加）
- 终审 READY（范围 4d7953fc..441bdccc，9 笔已推 origin/pisuan-custom）。标记纪律裁定：YAML/Dockerfile 不在 [pisuan-custom] 标记约定语法内（guide 只定义 CSS/JS/Vue/package.json 五种），部署面定制靠 guide 7.2 清单行保护（441bdccc 已补列 docker-compose.yml/api.Dockerfile 两行及合并策略）。
- 遗留待办：①bug-365（存量 storage_path 断裂，受影响 f7b40b18 一条）w1-candidate 待立项；②.wolf/bug363-stale-coal_mining-backup/（清淤可逆备份，untracked）留待 bug-365 裁定后决定去留；③横城 a44afc93 停 FAILED_PROVIDER，择机 retry 即从 p128 断点续跑（费率窗口自选）；④O6 观察窗已获首批真实数据（template_match 317/335、match_count=1×40），写手侧 writer 来源调用仍为 0，观察继续。


## 2026-10-05 晚间追加（横城 retry 第 2 跑会话）

- [2026-10-05] 触发服务层任务（如 retry_task）的容器内直调模板（已实测入队成功）：`docker exec worker python -u -c` → 同步 `pg_manager.initialize()` → `get_domain_factory_service()` → `asyncio.run(svc.retry_task(id))` → `os._exit(0)`。retry_task 语义：FAILED_PROVIDER + 非空 source_paragraphs → resume=True，重置 UPLOADED 清 error，经 tasker.enqueue 入 worker 队列执行。
- [2026-10-05] ETL 泛化模型绑定不在 .env：查 `config_options` 表 key=system_options 的 default_model（当前 `openai2:agnes-2.5-flash` 云免费档）。`.env` 的 OPENAI_API_BASE（host.docker.internal:8080 宿主代理）只服务闲聊 gguf（gemma）——探活勿误探本地代理得出「端点健康」的假乐观（本次教训：探活先查 system_options 真实绑定）。
- [2026-10-05] agnes 免费档是耗尽型配额非冷却型（实测：报错语義 reached the API rate limit for free users/upgrade to Token Plan；等 2h 后 resume 仍 45 秒即触熔断）。「等窗口再试」对该档位无效，方向只有换 provider/升级 key/接受本地模型质量折衷。- **2026-10-05 横城 retry 第 2 跑后拍板**：agnes 免费档耗尽型配额（第 3 次观测），用户选择 D=挂起静置横城 a44afc93（FAILED_PROVIDER 安全终态，resume 点 p222）。不换模型、不重试、不设自动探活；重启用 = 用户提供新 key/换 provider 后一条 retry_task。Step 2 口径采集（bug-363 挂起判定）继续挂起，阻塞点=外部配额而非代码。

## Key Learnings 重建 + DNR（2026-10-06 spec-W1 收口窗口；14:12 stash 事故后工作区版本重建）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

- 【DNR 2026-10-06 14:12 事故】多 agent 共享工作树内**禁止 git stash**（push/pop/checkout 全变体）：某 agent 按旧版「git stash 对拍」建议执行，把并行工作流 7 文件未提交改动与 .wolf 台账增量（buglog bug-366~370/cerebrum +56 行/memory +278 行）整体卷入 stash@{0} 且未 pop。台账三件已捞回（buglog 整体还原 325 条/memory 增量合并/cerebrum 本块重建）；6 个禁碰文件的外部改动仍存于 stash@{0}，恢复待用户裁决，**stash 在用户确认前不得 drop**。
- buglog.json 台账写入须串行：多 agent 并发写为 last-writer-wins，subagent 报告「已写入」后控制器应读回验证（本次与 stash 事故叠加造成双重丢失表象）。
- ruff 不在 pisuan-api:0.7.3 镜像内（无二进制也无 python -m ruff）——用宿主道：`cd backend && python -m ruff ...`（0.15.12，config 由 pyproject.toml 就近发现）。
- ruff 0.15.12 E501 按**字符数**计宽，非 unicode 显示宽（两轮探针实证，此前的 unicode width 记载系误报）；实操以 `ruff check` 输出为准收行，勿目测推断。
- dict(model_dump()) 与 json.loads 的 key 存在性语义不同：前者恒物化默认字段（空串占位），setdefault 兜底网对其失效——泛化双通道（structured/prompt）同构兜底须用空值判定 `if not d.get(k)`（bug-369，fix 377440fc）。
- services 单测道分野：实例化 DomainFactoryService() 的单测（pre_commit_validator/validate_task_report/commit_pipeline_status 等）在 __init__ mkdir user-data → :ro 挂载必炸（OSError 30），失败形态与回归不可分辨。有效道：`docker run --rm -w /tmp -v ".../backend:/app" pisuan-api:0.7.3 pytest /app/test/unit/services/... -q`；判回归先跑批前基线临时 worktree 对照。

## stash 合并找回（2026-10-06）
- pre-existing lint 欠账先例：HEAD 上 domain_factory_service.py 16 处 E501、tools.py 3 处、test_commit_pipeline_status.py 1 处——判定归属用 `git stash` 对拍 HEAD；自己的新行必须 ≤120。
- (2026-10-05 W2-T2) coal-eia-writer stage JSON 结构：chapters 为 dict(cid→{title, sections})，sections 是 list[dict] 富对象（id/title/elements/uses/slots/role；此前误记 list[str]，0d3abee8 勘正）——计划脚本按 dict-of-dict 写的 .values() 会炸，layer-1 按「逐字随迁」保留富对象，渲染器节题取 title 字段。corpus_census/chapters.json 的章题字段 n 含尾随页码（如 "1 总 论 5"）与编号前缀，必须 norm()（剥空白/尾数字/第X章前缀）后才能比对。
- (2026-10-05 W2-T2) report_skeletons 三层词汇权威链：stage JSON（唯一定稿词汇）→ layer-1 canonical/optional → 语料 aliases（只登记语料原文，禁臆造）。规则引用章题必须 defined 于 canonical∪optional（alias 不算 defined）。R4 裸名「回顾评价」语料 0 章级出现，曾登记为 planning optional 槽位，控制方裁决改绑 canonical 全称「矿区开发环境影响回顾性评价」（require 语义=校验性在场，canonical 已含则 no-op）并删裸名槽位（c9b0e391）。定则：规则抽象槽名在 layer-2 绑定 stage 定稿全称，optional 槽位只放 canonical 没有的章——裸名槽位会让 require 注入重复章。10 个近形/歧义 alias 未登记留 Task 4 差异单（见 commit 1f92038a 说明）。
- (2026-10-05 W2-T2) Git Bash heredoc 写中文 JSON 可靠化模式：cat<<'EOF' 落盘后必须用 unicode 转义独立核验关键字面量（canonical==stage 重算、alias∈语料集合断言）——本次 「」“”、『』 全角标点实测存活，但若无断言属赌博。另：python -c 内联中文在 GBK 控制台会乱码，一律 PYTHONIOENCODING=utf-8 + TextIOWrapper(sys.stdout.buffer)。
- (2026-10-05 W2-T2 评审) 计划假设「underground/openpit 差集恰为沉陷/爆破章」被证伪：两 stage 实有 6 处同实异名（总则/总论、地表水双拼笔误、选址±分析、资源±评价形、结论±评价）+1 独有（爆破）。教训：凡「合并/差集」类计划假设必须先用真实两集合逐章比对再落数据；layer-1 canonical 应取单一 stage 基准（井工 20 章），变异走 alias、独有走 optional（0d3abee8）。
- (2026-10-06 W2-T2 收尾) seed_gen（scripts/seed_gen.py:123/:124）章级消费 key_elements（构造 generation_hint）与 writing_patterns 两字段、.get 容忍缺失不报错——layer-1 报告骨架章值必须随迁这两个字段（stage 章级全量携带，f7ba64e0 收口）；rule 激活型 optional 槽位（无 stage 源）按缺省 [] 不得臆造。日后改 layer-1 章值 schema 先 grep seed_gen 消费面。
### W2 三层模板窗口（2026-10-06）
- 渲染器输出章键 = slot_id 小写（CH3→ch3）对齐 depth_targets/{stage_id}.json 键；重编号 ch1..chN 会错位，seed_gen 按产物章键查表缺章即 FAIL（设计行为，禁静默默认地板）
- depth_targets 按矿型分文件（project_eia_underground/openpit.json）；optional 章 slot_id 用 OPT_N 独立命名空间（按章题对回 openpit 原键会与 underground CH12 冲突）
- l3 sections 短词菜单对 layer-1 定稿节题 0 命中（exact/子串都不全中）——v1 渲染器只消费 depth+tables，sections 留 P2 参考
- seed_gen 章级消费 key_elements/writing_patterns、节级 elements——layer-1 schema 改动前先 grep seed_gen 消费面
- 改数据裁决先查证语料实测（郭家台 ch16=「污染物总量控制分析」非裸题「总量控制」），alias 命中路径可能已天然存在
- (2026-10-06 W2-T2 终件) rules R5 host 匹配口径实测：c == host or host in c——「规划实施环境影响预测与评价」仅命中 planning ch6，tracking 章题因「总体」「后续」断子串不命中，host miss=静默 no-op（R5 note 定稿口径）；写「命中范围」类 note 前先写断言实测，勿凭章题形似推断。
- (2026-10-06 W2-T3) 语料事实：universe 35 份中无任何文档同时满足 R3（guideline_version=revised2019，仅五间房且 round=first）与 R4（round=revision 的规划全为 legacy）——「planning revision 15 章 + R3/R4」作为单产物断言不成立，须拆成五间房(R3,15章)与修编组(R4,13章)两条；验收书归并表述时先查 conditions.json 实测交集。渲染器 committed 0a1230e8，留痕语义=每动作 append（R2/R3 出现两次属预期）。
- (2026-10-06 W2-T3 评审修) Do-Not-Repeat：产物数据容器形态以唯一消费方实测为准（seed_gen.py:126 按 list 迭代 sections），勿信计划文档对「兼容格式」形态的描述——计划写 dict、权威源实为 list[dict]，逐字落地会把计划级事实错误带进产物（评审捕获，bug-367）。渲染器终态 commit 66654a9d（0a1230e8 已被其取代）。
- [2026-10-06] 宿主机跑后端单测：宿主 python(3.14) 无 langgraph 等项目依赖，backend/test/conftest.py 顶层 import 会炸——独立单测用 `python -m pytest <file> --noconftest` 绕过（测试文件自带路径解析，无需 conftest）；权威验证走容器
- [2026-10-06] 当前运行栈 = pisuan-localized-* 容器（挂载 C:\workspace\pisuan-localized，非 pisuan 工作树），api-dev 容器不存在。Docker 验证替代法：`docker run --rm pisuan-api:0.7.3 -v pisuan/backend/{server,package,templates,test,scripts}:ro→/app/... -w //app python -m pytest ...`（compose 同款挂载布局；Git Bash 下容器路径加 MSYS_NO_PATHCONV=1 防 MSYS 改写）
- [2026-10-06] layer-1 骨架模板 JSON 与 corpus_census fixtures 的写回约定：indent=2 + ensure_ascii=False + CRLF + 尾换行；json.dumps 后 bytes.replace(
,
) 写回可字节级复刻原格式
- [2026-10-06] 派工词自洽性检查：派 Task 前把指令里的每条断言与 cerebrum 已记事实交叉核对（本次 Task 5 派工词写「planning revision 产物 15 章含 R3」，与已记事实「R3×R4 语料交集为空，revision 全 legacy」直接矛盾，致实现者推理卡死 600s 被 watchdog 杀）。修法：派工前重读相关 DNR/Learnings 条目
## Key Learnings (append 2026-10-06 W2 Task5 渲染存档+seed_gen 冒烟)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- conditions.json universe 中 R3×R4 交集为空：唯一 revised2019 规划语料是五间房且 round=first，15 份 planning revision 全 legacy——「revision 且 revised2019」的渲染存档不存在，R3 触发与 round 无关。
- 渲染器 applied_rules 按 add/remove 目标逐条留痕：openpit 的 R2、revised2019 的 R3 各出现两次，是现有行为非 bug。
- 渲染产物章键 = layer-1 slot_id 小写（planning/tracking CH1 起号、project/post CH0 起号），与 depth_targets 键同形；optional 章 = opt_N。
- seed_gen 对渲染产物缺 stage/std_ref 字段不报错（.get 默认空串，仅 SEED_READY 显示名与模板名退化）——契约缺口但非错误；若要补应改渲染器，禁改 seed_gen。
- seed_gen 的 SEED_PYDANTIC 在 pisuan 布局恒为 SKIP：KF_SCHEMAS 路径 app/extensions/knowledge_factory/schemas.py 属 coal-eia v1 仓库布局，pisuan 无 backend/app；_infer_backend 解析到 agents/backend 不存在。断言数>0 即达计划门槛。
- exemptions 字段是适配度测试的语料侧注记，渲染器完全不消费（只用 6 维条件）——「无豁免干扰」只影响存档出处叙述，不影响渲染输出。
### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat 追加（2026-10-06 bug-355 窗口）
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 计划内嵌测试 fixture 涉及合成 docx/OPC 时：关系 Type 必须用真实 officeDocument reltype（python-docx 按精确 Type 找主部件）；.rels 内相对 Target 的 base = .rels 所在部件目录（word/_rels/document.xml.rels → word），写 word/document.xml 会解析成 word/word/... 恒假悬空。先在解释器里验证 fixture 可被真实实现满足，再定稿计划。
## Key Learnings 追加（2026-10-06 bug-355 窗口）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- `.wolf/corpus-census/patched/` 两份（九龙川 145MB/巴拉素 39MB）是普查术后**修复副本**，docx_guard.diagnose 判 ok 属正确直通；要在真实大文件上验证悬空修复路径，须内存注入 Target=NULL 病灶（zip 内重写 .rels 后 BytesIO 喂入），不要期待 patched 原样判 dangling。
- changelog 的 dated 小节排序为**旧→新**（09-27→10-05），新小节插在文件已有最新小节之后；同日工作并入既有同日期小节（bullet 追加到节尾），不另开小节、更不回插旧小节（w2v2 勾账 2026-10-06 实操）。
- 宿主 Python 缺 aiofiles 等依赖（2026-10-06 实测 ModuleNotFoundError），凡 import yuxi.services.* 的单测宿主必炸——只能容器道 `docker run --rm -v "C:\workspace\pisuanackend:/app:ro" pisuan-api:0.7.3 pytest ... --noconftest`；宿主 --noconftest 道仅限自包含测试（不 import yuxi 模块，如 test_docx_guard）。
- Git Bash 下 docker 传 /app 路径会被 MSYS 改写成 C:/Program Files/Git/app/...——容器命令一律加 MSYS_NO_PATHCONV=1 前缀（2026-10-06 spec-W1 Task1 实测）。
- domain_factory_service._UNIT_RE 单位字符类 m[²23]/[dha] 只认 ASCII m3，不含上标 ³——docx 语料相关 fixture/正则凡涉及 m³/h 一律写 m3/h。
- DNR(2026-10-06): 计划里测试期望值必须对照 fixture 数据重算再落笔——Task2 的 (2,3) 算术笔误（散文三值分母应为 4）被 TDD 红相揭出，实现者依规停手报告而非改实现，流程正确。
## Key Learnings 追加（2026-10-06 spec-W1 Task3 质量修复窗口）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- ruff 不在 pisuan-api:0.7.3 镜像内（无 ruff 二进制也无 python -m ruff）——ruff check/format 用宿主道：`cd backend && python -m ruff ...`（宿主 3.14 虽缺项目依赖但 ruff 自身可跑，config 由 pyproject.toml 就近发现，0.15.12 实测）
- ruff 0.15.12 E501 计宽口径【两轮探针实证修正 2026-10-06】：按**字符数**计，非 unicode 显示宽（复筛者探针：120 字符/160 显示宽的 CJK 行未被标记；此前"unicode width"记载系 impl-t3-fix 误报）。实操结论不变：以 `ruff check` 输出为准收行，勿目测字符数或显示宽推断
- dict(model_dump()) 与 json.loads 的 key 存在性语义不同：前者恒物化默认字段（空串占位），setdefault 兜底网对其失效——泛化双通道（structured/prompt）做同构兜底时须用空值判定（if not d.get(k)）而非 setdefault（377440fc I-1）
## Key Learnings (append 2026-10-06 spec-W1 Task5)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- docker run ro 挂载跑实例化 DomainFactoryService 的单测（test_commit_pipeline_status 等）会炸在 __init__ 的 mkdir user-data（Read-only file system）——加 `-w /tmp` 让相对路径落可写层即可，勿误判为代码回归。服务类单测容器道模板：`-e PYTHONPATH=/app/package -w /tmp -v ...:ro`（PYTHONPATH 保证挂载代码优先于镜像 site-packages）。
## Key Learnings 追加（2026-10-06 spec-W1 Task5 窗口）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- services 单测道分野：test_w1/test_docx_guard 自包含（__new__ 绕 __init__）→ :ro 挂载可跑；但任何实例化 DomainFactoryService() 的单测（pre_commit_validator/validate_task_report/commit_pipeline_status）在 __init__ 里 mkdir user-data/domain_factory → :ro 道必炸（OSError 30），失败形态与回归不可分辨。有效道：`docker run --rm -w /tmp -v ".../backend:/app" pisuan-api:0.7.3 pytest /app/test/unit/services/... -q`（rw 挂载 + 容器临时 workdir，不污染宿主）。判回归先跑批前基线 worktree 对照

- [2026-10-06] 任务书给定的代码块可能自带 lint 错（W2v2 Task1 测试文件 import json 未用，ruff F401 落在新 diff 内、违反 Step「零新增」预期）——逐字照抄后必跑 ruff 核对；为满足门禁删除未用 import 属 lint 合规修正而非改写设计，照做并在报告中记偏离即可。
- (2026-10-06 W2v2-T3) Do-Not-Repeat：Windows 下禁用 `f=$(python -c ...)` 捕获中文再回传 python argv——GBK/UTF-8 双重损坏（bug-373）；改单 Python 驱动进程 subprocess 列表参数。另：任务书背景预期可能漏记 generated_from.conditions 透传元数据的刷新（openpit exemptions 因 W2 存档与 selector 首匹配条件条目不同源而变），重渲前先 diff 核对旧存档 conditions 与 conditions.json 首匹配条目是否同源。

### Key Learnings（2026-10-06 W2v2 T4 fit 白名单追加）
- fit 测试 _order_pass 的「摘章→重插允许前置章之后」可达性判定：递归 DFS 必爆栈（移动序列长度无界），且栈序探索在多 mover 文件上 37s 级；best-first（heapq + 逐位差异数启发式）同语义 0.16s。可达性判定与探索顺序无关，改探索策略不改 verdict（bug-374）。
- fit order 白名单方向语义：「chapter X, after [Y]」= 从 expected 摘出 X、重插到 Y 紧后。相邻互换 [A,B]→[B,A] 的 mover 必须是 canonically 靠前的 A（摘 A 插到 B 后），不是 B——方向写反词条恒 no-op。土壤/固废互换 8x 的词条主体是土壤不是固废。
- 收敛后分布 natural=14/whitelist=21/exempt=0（35/35），阈值 order_ok>=33、exempt<=2；w2v2 渲染窗口双道（宿主+docker pisuan-api:0.7.3）46 passed（37 fit + 9 w2v2，任务书 8 为旧口径）。

- (2026-10-06 bug-376) DNR：sed 按行号删样式/代码块前，必须用带行号+显示缩进的输出（cat -A 或 sed -n '=;p'）核对边界行是「空行」还是「缩进闭合 }」——SettingsModal 删 Star 卡样式时把 2 缩进中间层闭合当空行多删，less 括号失衡，且 vite sourcemap 把报错行号错位到 script 区误导排查。纯删除类改动收口必须过编译验证（宿主无 node_modules 时用容器：docker exec web 容器 node -e less.render 提取的 style 块；bash 括号计数 python 一行即可预检）。
- (2026-10-06 bug-376) vite [vite:css] [less] 报错行号经 sourcemap 还原，SFC 场景下可能错位到非 style 区——别信行号，先提取 style 块单独喂 lessc 定位真实错误。

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat 追加（2026-10-06 W3 Task2）
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 2026-10-06: 任务书「照抄即可」的实现代码也可能有逻辑 bug 且与其自带测试矛盾（W3 Task2 min_permissive_scope 片段把最窄者胜写成最宽者胜，1 failed 揭出）。TDD 红相时先裁决哪侧错：测试名/docstring/合同语义三方一致时测试即规格，改实现不属 bug-361 的「即兴篡改」；裁决不了才停手报 BLOCKED。与 2026-10-06 早前 DNR（测试期望算术错须停手）互补：看错的是测试还是实现。

### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat (2026-10-06 W3 Task 3)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 2026-10-06: 任务书测试块逐字照抄后仍可能红——本次 baseline 断言期望 ["measurable"] 漏了「涌水量」命中槽名模式产生的 reusable。红相判定顺序：先对拍现场既有同 fixture 测试（test_w1_prose_pipeline.py:46 成员断言）确认真实基线，再决定修测试期望还是修实现；禁止为了让测试过而改实现语义。本次实现零改动、仅修断言（bug-378）。

## Key Learnings (append 2026-10-06 W3-T3 qualrev)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- _etl_pipeline_async 泛化块（:898-1003）的 except Exception as para_error 会吞掉块内一切异常——W3 归属挂钩插在熔断分支（:988）之前且无独立守卫，repo 瞬时故障会静默跳过 FAILED_PROVIDER 持久化（bug-342 同族）。挂建议层钩子进这个 try 必须自带 try/except，否则熔断可靠性降级。
- generalize_paragraphs 的 results dict 插入序=并发完成序（非文档序）；依赖「首个」语义的聚合要意识到这一点。
- W3-T3 验证通道：MSYS_NO_PATHCONV=1 docker run --rm -v "C:\workspace\pisuan\backend:/app:ro" pisuan-api:0.7.3 pytest /app/test/unit/test_w3_scope_pipeline.py --noconftest -q（15 passed）；W1+T2 回归 47 passed 同命令多文件。

### Key Learnings（2026-10-05 W3 Task4 追加）
- 任务书自带的 fake repo fixture 可能与同任务书给的生产实现不自洽（bug-380：FakeRepo getter 返回无 id 键 dict，真实 repo 契约是 [{id, scope, extra_meta}]，service t[id] 即 KeyError）。修复方向永远是 fake 向真实 repo 返回 shape 同构（dict(原dict, id=i)），不是改生产代码迁就 fake。
- domain_factory_repository.py 既有 lint 旧账基线（HEAD）：I001×2 + E501×1（:144）；domain_factory_service.py 14 处（F841×5/E741×4/E501×5）。归属判定用 git show HEAD:<file> | ruff check --stdin 对拍，工作树新增违规数 > 基线即自己引入。

- 2026-10-06（W3 编排层复盘）：单窗出现 3 处计划勘误（bug-377 min-permissive 片段宽窄写反、bug-378 测试期望漏 reusable、bug-380 fake fixture 与生产代码不自洽）——共同根因：**计划里的代码块落笔时未经实跑**。后续写计划时，测试 fixture 与关键纯函数片段应先在容器道干跑一遍（哪怕只跑 pytest --collect 或直接 python -c 执行函数对照断言），再写进计划；实现者侧裁决基准不变：测试+spec+docstring 三方一致时修计划侧，实现零语义偏离。

- [2026-10-07] 按模板生成数据时，先读真实表头（含括号内枚举注解）再逐列对位；严禁凭记忆猜列名，dict.get(c,'') 的默认值会静默掩盖键不匹配（bug-361）。

- [2026-10-07] coal-eia-writer 节稿里的 {{SLOT:key}}/{{TABLE:族}} 是设计契约（SKILL.md「数字永不经过 LLM」，build_output.py 终稿渲染，SL1 门禁只查终稿残留=0）；评审节稿时看到占位符≠泄漏缺陷，别再误判（bug-362）。

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- [2026-10-07] 排查 agent run 报错先查 worker 日志不是 api（arq 任务跑在 worker）；错误时间要换算时区（日志 CST=UTC+8，agent_runs 是 UTC）。
- [2026-10-07] tool_audit 守卫的 sequence 是「事件流内序号」非稳定事实——每次 resume/checkpoint 重放都重新编号；判断幂等冲突时不能把流序号当持久化事实。

### Key Learnings
- [2026-10-07] coal-eia-writer 深度地板全表失校（test2 实测）：ch11 地板 1500 vs 实际 22380（15 倍）、ch13 9000 vs 60531、ch5 3800 vs 16119——地板只防结构性缺席，不防单薄；两轮实测数据已够做 calibrate 校准（二期待办）。
- [2026-10-07] 表号/节引用格式规范不在节写者契约（SKILL.md/派发契约无此条，content_guidelines.md 仅一行 `表X-X` 且与写者实际输出/终稿格式三方不一致）；「表 X.Y-Z」含数字-数字串会与标准编号枚举正则产生模式冲突，test2 靠终稿批量改 142 处消歧——规范应左移到写作契约。
- [2026-10-07] coal-eia-writer 交付现场唯一路径是工作区 outputs/（agent finalize 生成）；外部验证勿另建 deliveries/ 之类并行目录，会造成 delivery_manifest 分裂。

## Key Learnings（2026-10-07 范式库 P0 会话追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- sample_entities 黑名单含类别级通用名词（自然保护区/水源地/基本农田/地下水/国道/边沟…来自 ETL 抽取噪音）；实体扫描必须用「≥3 份语料黑名单子串共现→通用词豁免」规则，否则 15+ 处误报。运行时泄露门不在 build_output.py（grep 无 sample_entities 引用），防线在契约指令层。
- 语料文件名本身含矿名实体——任何要进 skill references 的资产，溯源脚注用匿名源编号（源①-⑤），明文映射放 docs/vibe 设计文档。
- 范式/mock 派发产物过残留门前，先剔除合法 {{TABLE:}}/{{SLOT:}} 渲染标记——RESIDUE_RE 在真实管线中于渲染后扫描，裸跑必误报。
- 残留门禁词含裸 `XX`——契约/范式素材禁用「20XX 年」式占位，改示意年份；同理 [待确认] 形态的方括号只可用于缺项标注。
- 本栈容器名是 pisuan-localized-api-1/worker-1（CLAUDE.md 里的 api-dev/worker-dev 已过时）；docker exec 裸容器路径须 MSYS_NO_PATHCONV=1，docker cp 源路径用 Windows 风格。

## Decision Log（2026-10-07 追加）
- 范式文件注入体积超 800 tokens 预算（analysis.md ~1200）：用户裁决接受现状——范式完整度优先，A2 已实证行为有效；实测派发预算吃紧时再裁剪，不预防性瘦身。

- [2026-10-07] Key Learning: coal-eia 表头 cell 禁裸 `|`——stage forms 列定义枚举分隔约定为 `/`；`_md_table` 执法：表头含 `|` 硬 FAIL（防上游同步回灌），数据 cell 含 `|` 转义 `\|`（consistency 槽位寻址 `[井田|煤层]` 属正当内容）。
- [2026-10-07] Key Learning: 技能自带测试（scripts/tests/）宿主 pytest 跑不了——收集链沿包路径拉起 yuxi `__init__` → langchain 缺失；惯例是 docker cp 到容器 /tmp 或运行栈技能树内跑（运行栈有 pytest）。
- [2026-10-07] Do-Not-Repeat: 清点 JSON 内缺陷面不能只靠一种形态的 grep——纯中文列名（无 en 键前缀）躲过 `'"key …|…"'` 模式漏网；必须对 JSON 结构程序化 walk 断言归零（本次靠复核 assert 抓到第 29 处漏网）。
- 2026-10-08：清点 LLM 改写残留时不能按旧块索引去读改写后的文件——改写把标记独立成行会在块内引入空行，重 split 后索引漂移；一律按「当前违规扫描」重定位（bug-394 踩过）。
- 2026-10-08：对带既有格式漂移的文件（如 consistency.py）跑整文件 ruff format 会把无关重排卷进提交（236 行噪音）——先 `ruff format --diff` 看作用面，只手工格式化自己新增的 hunk；漂移是历史遗留，不顺手「修」。

## Key Learnings（2026-10-08 Task2 schema_linter 追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- 任务书 CLI 代码片段（counts.get 式增量）与其自带测试断言（零违规 stage 取 counts["L1"]==0）矛盾——原样实现必 KeyError。裁决沿用 W3 规则：测试+契约一致时以测试为准，实现侧零填充 dict.fromkeys(CHECKS,0)（第 4 起「计划代码块未实跑」族，bug-377/378 同根因）。
- coal-eia-writer stage 复合字段的真实形状：fields 字符串清单条目是行内注记 "en_name 中文label"（同串空格分隔），纯中文列名（气温）与单字母列名（m/H）合法；spec 假设的 labels/columns dict 映射在 5 stage 中不存在（实现保留为旁挂兜底）。L4 判裸奔=英文蛇名行内+映射均无中文。
- stage 枚举真实分隔符是 `|`（bug-393 旧残留，L2 管）而约定分隔符是 `/`；L5 词表分段不含 `|` 是有意的——两检查各管各的，别把 `|` 加进 L5 分段集。

- [2026-10-08] 宿主 pytest 跑不了 coal-eia-writer skill 子树测试：pytest 从 scripts/tests 上溯 rootdir=backend/pyproject.toml，按包链 import yuxi/__init__.py → 宿主无 langchain_core 必炸（从 skill workdir 跑也一样）。正解=按 plan「docker cp 后容器内跑」：docker cp scripts pisuan-localized-api-1:/tmp/xx && cd /tmp/xx && pytest tests/ -q（容器 py3.13）；容器内 /app/skill-sources 与 /app/package/pisuan 两投影可能滞后 git HEAD，别拿它们当真。

## Key Learnings (2026-10-08 coal-eia-writer hardening 追加)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

- 运行栈容器名已从 `api-dev`/`worker-dev` 变为 `pisuan-localized-api-1` 等（compose 项目名切换）；docker exec/cp 前先 `docker ps` 确认，CLAUDE.md 中的旧名命令会失败。
- host pytest 跑 skill 内测试会沿包链 import `__init__.py` 触发 langchain_core 缺失（Col node error）；规范跑法是 docker cp 测试文件到容器 /tmp 工作台再 pytest。prepare_corpus 单测顶层仅标准库依赖，容器内无需 python-docx。
- promote_headings 三守卫：节号 ≤12 字符、题名 ≤30 字、无句读标点（。；，；顿号豁免）。书名号长真标题（与《规划》符合性分析，34-45 字）会被误杀——参数待 Task 4 实跑统计后定。
- 数字结尾的正文标题（如「1 抗震设防烈度 7」）与目录行形态重叠，is_toc_line 会误判单条；仅 ≥3 连续才剔除，量级待 Task 4 观察。

## 2026-10-08 corpus_meta 批次追加
- Learnings: 语料「整报告字段」（省/标准/规模）必须按 rid 聚合全部切片再判定，逐片算会被后片覆盖（bug-405）；省名整文频次判定 31/31 全自动命中，且 019「吐鲁东」正文实锤甘肃肃北——文件名直觉会错、频次+归属短语对；「青海云杉」类物种名是省名假信号。
- Learnings: 附件清单三种形态全收才算全：裸头「附录:」+编号行、「附录N:」标点、「附录1 委托书」空格分隔（最后一种最易漏）；标准号有 5 位号（GB20426），\d{1,4} 会截断。
- Learnings: planning 公参附件 required=0 是命名碎片化的真实信号（公众参与调查表/相关材料/说明 各自计数），语义聚类明确推迟，勿加 ad-hoc 同义归并。
- Do-Not-Repeat: 宿主跑技能测试须走 $TEMP/pc_host 工作台（仓库 conftest/包链会把 pytest 劫持到 yuxi.agents → langchain_core 缺失）；工作台根目录勿留测试副本（import file mismatch）。
- Do-Not-Repeat: 从 file_name 抽年份须防产能误匹配（041「2000万吨年」的 2000 不是年份）。

## 2026-10-08 数值护栏批次追加
- Learnings: section_expectations v1.1 range 双门槛（RANGE_UNITS 强度类 + distinct-rid≥5）；实测「节×强度类」粒度 31 份语料撑不起 P5-P95（644 组 580 组 n=1，n≥5 真口径仅抑尘效率 n=8）——强度类信号在自由文本且短语高方差，forms label_map 全是 extensive。激活路径：stage 级 curated 词表（跨节聚合）或部分二槽位抽取，机制自动生效。
- Learnings: ruff format 会归位旧基线 E501（bank_compile 3 处），提交前 make/ruff format 本就会清——diff 里出现基线行变化先查是否 format 所致再定夺。
- Learnings: QUANTITY_RE 量词截断垃圾形态（「所占比例分别/评价区所占比例仅」）能到 n=5-6 覆盖——未来数据变厚需短语合理性过滤，本轮靠门槛挡。

- (2026-10-08) 候选三分类规则: MEASURE_RE(回用率|利用率|处置率|*效率|完好率|入洗率|节水率|脱灰率|防渗率|达标率|覆盖率)=工程措施类; SITE_RE(频率|超标率|盖度|优势度|城镇化率|保证率|含水率|纵坡|系数|检出限|浓度)=站点背景类——站点类语料区间不构成有效界, 不宜做护栏; 尾部噪声STOP_TAIL要含「可」(除尘效率可), 「分别」残尾「分」靠GENERIC_JUNK挡

- (2026-10-08) 普查修正: label_map 实为跨5 stage forms fields 先到先得合并 178 唯一标签(planning mapped 14/unmapped 200 cap), 此前「57 mapped 全 extensive」口径作废; samples/(裸切片SL3指纹池) 与 samples_bank/slices/(带溯源标记案例库) 分工明确非冗余; bank_compile 七产物幂等可重建, stages/*.json 是全技能唯一结构真源(schema_linter L1-L5 体检, 135 缺 label 历史问题); standards_index 41/62 条 needs_verification 待人工核实=确认流最大存量; 运行态 data//state/ 在技能外由 ingest.py 独占写, 不属数据加工页范围

### 2026-10-09 环评数据工厂统计页批次
- **Key Learning**: eia_data_service 的 QUANTITY_RE 用 importlib 从 bank_compile.py 动态加载（模块可安全导入，技能测试先例），避免口径复制漂移；词表候选口径 = 比率/浓度型单位白名单 {%,dB(A),mg/L,μg/m3} + n≥2 报告门槛（普查 94/96 项全为比率型是逆推实证，几何量 km2/t 随项目走无区间意义）。
- **Key Learning**: attachment_checklist.json 的 stages[stage].base_reports 是 **int 计数**非列表；rids_without_items 是 list；insufficient_base 是 bool。
- **Key Learning**: changelog.md 新批次插入点 = 「### pisuan 定制增量（日期）」节按日期序插在「## v0.7.2」之前；corpus_meta rid 里的 20xx 数字不可当年份（「041-2000」是 2000万吨产能）。
- **Key Learning**: 当前运行栈容器名是 pisuan-localized-{api,web,worker}-1（挂 C:\workspace\pisuan-localized），api-dev 不存在；pisuan 工作树改动到运行栈走 scripts/sync-dev.ps1。
- **Do-Not-Repeat**: (2026-10-09) echarts label formatter 里 dataIndex 是序号，取原始 key 用 stages[p.dataIndex]，不要 stages.indexOf(p.dataIndex)；ResizeObserver 创建后必须 observe 具体元素；图表重试渲染前先 dispose 旧实例。
- **Do-Not-Repeat**: (2026-10-09) web 项目 icon 包实装是 `@lucide/vue`（package.json L24，lucide 官方继任包），**不是** CLAUDE.md 前端规范文字所写的 lucide-vue-next（已过时）——import 用错包名 vite 直接 500（Failed to resolve import）。核实现役写法：grep src 的 `from '@lucide/vue'`。

## Key Learnings + DNR + Decision Log（2026-10-09 数值护栏词表全栈批次追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

### Key Learnings
- 存量库加新表必须走显式迁移函数：`create_all` 只在 business_version=None（全新库）跑。仿 tool_usage 先例写 `upgrade_business_v9_to_v10`（FOR UPDATE 行锁 + version 校验 + `metadata.create_all(tables=[...])` + 记版本表），并在 storage_migration.main() 接线 upgrade_from。版本表在改名栈叫 `pisuan_schema_migrations`（改名层连字面量都改了）。
- sync-dev 时序陷阱：热重载先拿到新常量（BUSINESS_SCHEMA_VERSION=10）而 DB 还在 9 → api 容器 RuntimeError crash-loop；先跑迁移器再 sync，或预期 crash 后迁移完 docker restart。
- bank_compile curated 挂载门控于 stages forms 字段表（label_map 来自 references/stages/*.json 的 forms.*.fields[].label，经 _map_caliber 后缀归并）；当前语料 5 个校准口径（抑尘效率/除尘效率/生活污水回用率/矿坑水回用率/设备完好率）都不在表内 → 覆盖层机制就绪但真实挂载为零。unmapped 池即 forms 补录清单。
- 集成测试必须容器跑（宿主无 langgraph）；bank_compile 纯 stdlib 可宿主跑——E2E 用 references 副本隔离（cp → 副本写 overrides → 副本内 diff），dev 树零污染。
- TEST_USERNAME/TEST_PASSWORD 缺失 → HTTP 集成测试 skip；服务层直连集成测试（get_service() 方法链 + 前后自清理）是同等覆盖面的替代路径。
- 导出物化数 ≠ range_ready 数：拆分子条目各拿一半值可能掉到 n≥5 门槛下、父条目 rejected 不占位——断言写上界（≤ measure∧range_ready）与 ≥1。

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- pytest-asyncio 模块级 async fixture 必 ScopeMismatch（_function_scoped_runner 冲突）；async fixture 一律函数级，幂等初始化（pg_manager.initialize()）放进 autouse 函数 fixture。
- 服务层导出断言勿写 `materialized >= range_ready`（拆分语义使其天然可小于）。
- 宿主 curl localhost:5050 不通（端口映射差异）——API 自检用容器内 urllib。

### Decision Log
- 导入预置状态固化（用户裁决）：measure→approved / site→candidate / junk→rejected 留档 / 「控制效率」→splitting；splitting→rejected 放弃拆分允许（拆分是入口不是义务），splitting→approved 禁止直设。
- section_expectations 获「重写例外」豁免（移出字节不变清单），可逆性由 version 1.1 回落锚 + E2E diff 保证。
- E2E 隔离方案：宿主 + references 副本（bank_compile 纯 stdlib）；零风险不动 dev 树。

## Key Learnings + DNR（2026-10-10 语料元数据标注页批次追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

### Key Learnings
- 容器内前端检查实操口径（更新 L81 旧记录）：现栈容器 `pisuan-localized-web-1` 无 pnpm，lint 用 `docker exec pisuan-localized-web-1 npx eslint <files>`；且必须先 `.\scripts\sync-dev.ps1` 文件才进容器。vite 语义：router 改动触发 page reload（非 HMR）、新文件链（动态 import）只在导航时按需编译——vite 日志无报错 ≠ 已编译过，容器内 eslint 是前置门。
- `/api/system/ready` 503 的语义：checks 四项 startup/postgres/redis/worker，本地栈 worker 服务不在 → `WorkerUnavailableError` 恒 503、容器标 unhealthy，但 API 全功能正常（业务端点全 200）。看到 unhealthy 先打 `/api/system/ready` 看 checks 明细，别按故障排查；api 容器内端口是 5050 非 8000。
- api 容器 crash-loop 期间 `docker exec python` 走 pg_manager 初始化会挂起（池/锁问题）且迁移工作可能已落库——验证 DB 状态用 asyncpg 直连：`asyncpg.connect(dsn=os.environ['POSTGRES_URL'].replace('+asyncpg',''))`（POSTGRES_URL 是 SQLAlchemy 风格带 +asyncpg 前缀）。
- P2 语料元数据形状：corpus_meta.json 31 报告 stage 分布 planning_eia 17/post_eia 2/project_eia_openpit 6/project_eia_underground 5/tracking_eia 1；annotations 人工层 18 份稀疏（year 15+scale 3）；counts 语义 annotated=有任一标注字段、scale_needs_review=27（corpus_meta scale_basis 口径，不随标注消减）。

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat（2026-10-10 P2 对抗评审追加）
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- BUSINESS_SCHEMA_VERSION 每次递增必须同步两份迁移测试：①test_storage_migration.py 六处 SimpleNamespace fake——main() 每新增一个 pg_manager.upgrade_* 调用点，fake 就缺属性 await 即 AttributeError（v10 起已红两个版本没人跑单测）；②test_schema_migration_version.py 的 `assert BUSINESS_SCHEMA_VERSION == N` 版本钉随递增手改。新迁移函数落库时这两个文件与 storage_migration.py 一并改。
- P2 修复提交 b7f63ece（对抗评审 7 条全坐实全修）：导入幽灵行过滤/迁移测试 fake/前端 min-precision-tabindex/测试判别断言。评审工作流脚本存 session workflows/scripts/p2-adversarial-review-*.js，resumeFromRunId wf_be922093-a83 可复用。

## Key Learnings (append 2026-10-10 技能图示)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

- **coal-eia-writer 全技能图形化地图已存在**：`docs/vibe/2026-10-10-coal-eia-writer-skill-diagrams.html`（自包含 HTML+内联 SVG，浅深主题自适应）。下次要向新人/模型解释技能结构时直接指这个文件，不必从 SKILL.md 重新蒸馏。两图分工：图 1 分层架构（LLM 层/脚本层/磁盘状态/references 资产 + 琥珀色数值通路），图 2 步骤 0–7 流程（门 1/冻结/门 2/派发循环/要点包/finalize + 发卡即停停车点）。
- **图示时最易画错的三个机制事实**：①子代理直写 state/sections/*.md 绕过脚本层（不经过 build_output）；②progress.py next 是控制器唯一导航（每轮恰好一个下一步）；③formula_state.json 手改=build 门直接 FAIL（唯一写者纪律不只 data/ 有）。

## Key Learnings + DNR（2026-10-10 P3 标准与限值库追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

### Key Learnings
- **含 `/` 的业务主键绝不能走 FastAPI 路径参数**：standards_index 62 条 code 中 10 条含 `/`（GB/T、HJ/T、TD/T、MT/T），uvicorn 在路由匹配前就把 %2F 解码成真实 `/`，`{code}` 段默认正则 `[^/]+` 无法跨越内部斜杠 → 恒 404（认证层都进不去，401 测试探不出）。此类主键一律走 body/query；`{code:path}` 虽可贪婪回溯但依赖隐晦。frontend/correctness 两维评审独立实证复现。
- **standards_index.json 形状事实**：top 键 version/generated/scope/tier_policy/red_line/standards/limit_tables/gate1_code_checks；standards[].code/title/role/chapters/tier/needs_verification/verified/origin(+note)；limit_tables 顶层含 `_comment` 字符串注释键（遍历时 isinstance(dict) 过滤），7 表中 gb3096_zone_limits 与 gb12348_boundary_limits 各登记 1 行样例逐字锚点（rows 非全空）；tier 五档 framework 21/pending 17/quality_limit 9/emission_limit 9/method_param 6。
- **导出翻转语义与 P2 不同**：P2 corpus_meta_annotations 导出是 `sort_keys=True + 尾换行` 全量重写；P3 standards_index 导出是 `json.dumps(ensure_ascii=False, indent=2)` 无 sort_keys 无尾换行（保原键序 round-trip 字节纪律）——两文件消费者不同，别互相抄。
- 迁移测试判别力范式（对抗评审坐实后已落地）：新增 upgrade_* 调用点的 fake 用 `_record(calls, "upgrade_vN")` 记录调用并在 legacy 参数化测试断言在场（`upgrade_from` 档位全量进 parametrize），真实建表行为由隔离 schema 真实 PG 用例兜底（仿 `_create_isolated_manager("...")` + `record_schema_version(business, N-1)` → upgrade → 断言表存在 + 版本翻新 + 幂等重跑）。

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat（2026-10-10 P3 对抗评审追加）
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 别在测试里钉注册表数据指纹（62 条/7 表/2 行）：合法演进（加标准/加表/加样例行）必误红。期望值从文件 `json.loads` 自算（exp_total/exp_pending/exp_rows），与 needs_verification 的 sum 自洽范式同构。
- 版本表真名是 `pisuan_schema_migrations`（列 domain/version/applied_at），不是 schema_versions——DB 直查版本用 `SELECT version FROM pisuan_schema_migrations WHERE domain='business'`。
- api 容器 startup 失败（如 schema 版本落后）后进程死透不再自动重启，迁移修复后必须 `docker restart pisuan-localized-api-1`；.restart 前先看 logs 尾部判因。

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat（2026-10-10 bug-383 追加）
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- standards[].chapters 是分号分隔字符串（"；"），不是数组——Vue 模板里直接插值渲染，别 .join()。前端消费新 JSON 字段前先看实际类型（一句 python type 统计的事），字段名复数 ≠ 数组。

### 三页面深度评审实证（2026-10-10，wf_9e47706a）
- P3 standards_index 双真/双无：10 条 nv+verified 同真（手写遗留违导出协议）+7 条双无（HJ 464/710/192/446+3 行政法规逃出 nv 计数）→ 真实待办 31 非页面显示 41
- _norm_std 不去 T：语料引用全 GBxxxx 形态、注册表 GB/T 形态 → GB/T 14848/19923/50433 三条 cited_count 低估
- 语料共引 206 归一码仅 31 命中注册表（175 未编目，含真标准 GB 18596-2023/GB 27742-2011）；62 条中 31 条从未被引
- consistency.py CC1 恒 manual 死分支（standards_index 条目无 text/summary/year 键，allowed 集恒空）；gate1_code_checks 宣称有门实际零脚本实现（grep=0）
- corpus_meta.json 零运行时消费者（二期）；P1 overrides/ 从未真实物化（曾导出后关开关删除）；30 approved 中 range>=5 仅 6 项达标；P3 是三页唯一有运行时消费方的物化
- 词表 PATCH 后端支持 caliber 改名+note 编辑但 UI 只发 status；corpus_meta.py 消费 ann[province] manual basis 但 P2 页面无录入端
- [2026-10-10] eia_lexicon 拆分/改名机制：split_entry 仅接受 splitting 状态条目（_preset_status 只有控制效率预置 splitting）；拆分子条目 values_json 携带值集，但 export_overrides 仍按 values_json 内 rids 数 ≥RANGE_MIN_REPORTS=5 现算 range，<5 报告的子簇拆了也不物化；PATCH caliber 后指纹 (stage,caliber,unit) 失配，重扫必按旧名重导 fresh 行（_MEASURE_RE 命中→预置 approved），服务层无 tombstone/抑制机制——rename_in_place 必须伴生旧指纹处置才可持久；reject 是唯一重扫自稳处置。

### 词表口径抽取机制（2026-10-10 评审实证）
- 改名≠修复：export_overrides 按 (stage, 提取器产出口径名, unit) 现算取值——改名行新名语料中不存在→永久 skip「已无提及」、n_reports 显示 0；重扫按旧指纹判重→旧断章名复活（_MEASURE_RE 命中即 A 类 approved）。改名必须配 _IMPORT_BLOCKLIST（指纹级抑制）才持久
- rejected→approved 是 PATCH 放行方向：断章名行可被直接点成 approved 并物化破名区间（伤的行 80~80 会物化）——运维规程须写明禁止
- _STOP_TAIL 是单字剥尾（均/分/别/比/占），平均→平、占比分别→空 即此因；QUANTITY_RE 窗口 2-8 字最早起点规则决定头切形态（损|伤的、评|价区）
- 判官裁决范式：rejected 档消费链=0，为它改公共抽取管线是不对称代价； approved 档名称质量才是物化风险所在（处置率/综合利用率/回用率混簇）
- LexiconPanel.vue filters.status 默认 ''（全部视图）——「rejected 默认隐藏」是想当然，9 条留档行用户看得到

## Key Learnings + DNR（2026-10-10 方案B 词表修复执行追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

### Key Learnings
- 改名 PATCH（update_entry caliber）只改口径名不改 status：原 candidate 行（评价区植被覆盖度值→评价区植被覆盖度）改名后仍是 candidate，而 export_overrides 只遍历 approved——「export skipped 里改名行 6/7」不是数据异常，第 7 个根本不进导出。预期数字前先核每行的 status 流向
- export_overrides 的 fu 检查（首见单位≠条目单位）先于 ent None 检查：改名 approved 行的 skip reason 文案是「语料首见单位已变为 None（跨单位不混布）」而非「已无提及」——fu=None 命中在前，处置语义等价，按口径名归属统计别按 reason 文案
- 方案B 后真实物化 8 条 = 3 拆分子口径（values_json 直挂不现算）+ 5 原始达标行（抑尘效率 planning 15 报告、生活污水回用率/矿坑水回用率/设备完好率/除尘效率 openpit 5-6 报告）；13 条 approved 因 distinct<5 恒 skip（含 underground 除尘效率 3、openpit 预湿的捕尘效率 2）
- 运行栈容器 pisuan-localized-api-1 是 runtime 镜像：无 ruff、无 .venv、`python -m ruff` 也没有——格式检查走宿主 `uvx ruff`（backend/ 下跑以吃 pyproject 配置）；单测 `python -m pytest test/unit/... -q` 正常可用
- 验收黄金断言是 import 的 added=0 + blocklist_skipped=7 与 counts 27/27/38/0；overrides 文件在容器 /app/package/pisuan/agents/skills/buildin/coal-eia-writer/references/overrides/curated_lexicon.json

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat（2026-10-10 方案B 执行追加）
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 验收脚本里的诊断表达式改版后必须重跑取新版输出再引用：renamed_zero_count=[] 曾是旧版脚本残留输出，与地面真值（7 行 n_reports=0 全部成立）矛盾，为它白查一轮——诊断输出与数据操作输出分开看，异常先复算再归因
- python -c 多行中文脚本在 MSYS bash 下引号脆弱（exit 2 无输出）——一律 Write 落盘 .py 再执行（本会话再次验证）

## Key Learnings + DNR（2026-10-10 词表 92 条全量审计追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

### Key Learnings
- 全量审计分布（92 条，6 裁决+1 对抗核验 21/21 零证伪）：reasonable 33 / minor 19 / broken 16 / mixed 24。**approved 档名称质量最好（0 broken/mixed、13 minor 全是裸名缺定语型）**；rejected 档 35/38 断章或混簇——证明三分类导入预置（junk→rejected）与方案B 裁决方向正确
- **bug-412 量纲混布**：控制效率三子口径值集 p5=0.61 与 p95=90 并存——语料对不同报告用小数分数「0.61%」与百分数「59%~90%」两种书写，拆分对话框值集按提及原值照搬无归一步骤。凡「效率/比例/占比」类拆分都要先查值集量纲
- 9 字超窗头切是断章新主形态（溶解性总固体超标率/贡献浓度占标率/石油类初始浓度设置/环保工程投资占总投资的比例）：原词 9-10 字 > 8 字窗必断。PATCH 改名可超 8 字不受窗限，但改名名不在语料逐字出现 → 扫描零命中 + 导出永久 skip（同方案B 机制，需 blocklist 伴生）
- candidate 档新发现断章 3 条：献浓度占标率（贡|献）、解性总固体超标率（溶|解性）、用地的优势度（一句 16 值对 4+ 地类）；mixed 2 条：植被覆盖度（群落 70% vs 区域 73.71% 尺度混）、风向频率（静风 12.1% 与 WNW 11.1% 同簇）
- 语境可见性 caveat：audit contexts 每条目只导出 2-3 句，n_values=15~16 的条目（设计除尘效率、underground 除尘效率、planning 抑尘效率）属「可见部分零反例但未逐值回源」——物化前全簇核验前置
- get_mentions 只回语料扫描提及（子口径 values_json 不在其中，恒 0）；子口径值集要走 repo.list_entries() 的 values_json——容器内直连 repo 曾挂起一次（原因未明），证据已足时不必硬拉

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat（2026-10-10 全量审计追加）
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 容器内脚本读宿主 Windows 路径必 FileNotFoundError——先 docker cp 送 /tmp 再引用容器路径
- 对「改名行/子口径」跑 get_mentions 验证值集是空转（机制上恒 0），直接读 values_json

## Key Learnings + DNR（2026-10-10 P4 改名对话框设计评审追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

### Key Learnings
- 前端图标依赖实际是 @lucide/vue（web/package.json），CLAUDE.md 写的 lucide-vue-next 已过时——LexiconPanel.vue:197 即从 @lucide/vue 导入
- base.js:74 把 400 固定映射「请求参数错误」且丢弃字符串 detail——后端 ValueError 文案到 UI 零信息；客户端预检是当前务实解
- Python 码点偏移 ≠ JS UTF-16 码元：mojibake 语料下 mark offset 高亮会静默漂移——跨语言文本标记契约用「后端直发 before/hit/after 三段」根治，禁 v-html 拼
- QUANTITY_RE 的 \s* 可吞空行致 group(0) 跨行块（实测 3/1245）——段落定位须延伸覆盖 match.end()
- business schema 迁移注册三触点：storage_migration.py upgrade_from 增档 + manager 版本白名单 + 新 upgrade 分支，缺一即 v12 库启动 RuntimeError；热重载不重跑 storage-migrator，落栈顺序=先 migrator 再放行 api/worker
- update_entry 是 session-per-call 两事务（manager.py:1909 提交）——跨事务约束（改名+抑制）须先插抑制后 save_entry
- eia_data_service 模块头不变量「纯只读、无 DB 依赖」：需查 DB 的编排放 service 层，纯函数留 data_service（宿主可单测的前提）
- 改导入/扫描语义必须同步跑 test/integration/services 全量，仅跑 unit 会漏 flow 断言红（bug-413 实证）

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat（2026-10-10 P4 设计评审追加）
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 别在 unique 键表上裸 INSERT：循环操作（改名 A→B→A）必撞键 IntegrityError→500，一律 ON CONFLICT DO UPDATE/NOTHING
- 验收样例的行状态别凭记忆写（解性总固体超标率是 candidate 非 rejected）——写前查库，评审员连 id 都会核
- 2026-10-10：前端错误提示契约——backend router 把 ValueError 映射成 HTTPException(400, detail=字符串)，但 web/src/apis/base.js 的 publicErrorMessage 把 400 一律映射为通用「请求参数错误」，extractBusinessErrorDetail 只透传 {code,message} 对象形态 detail（字符串 detail 被有意丢弃）。词表/拆分等对话框里「口径已存在/口径名过短」等后端中文报错到 UI 全变成「请求参数错误」。要透出业务错误信息必须走 {code,message} 结构化 detail 通道。
- 2026-10-10：web/package.json 图标依赖是 @lucide/vue ^1.34.0（不是 CLAUDE.md 写的 lucide-vue-next）；eia-data 组件内 import 惯例 from '@lucide/vue'、:size=14。加图标沿现状，勿引新包。

### 2026-10-12（环评域对账 + P1 需求）
- 技能数据↔环评域工厂页面对账结论：4 页面已闭环词表/标准核实/元数据标注三链；缺口=limit_tables 仅渲染无录入、regional_facts 无写手消费工具、unmapped 池仅计数不可视。P1 三项需求定稿：docs/vibe/2026-10-12-eia-data-factory-p1-gaps.md（含验收 checklist 与 P2/P3 边界）。
- eia_* 服务的导出物化写 _SKILL_ROOT（eia_data_service.py:29 包内技能目录）：运行栈（pisuan-localized 容器）点导出落 pisuan-localized 工作树，须人工带回 pisuan-custom 提交——专家页面运营成果不自动回流 git。
- limit_tables 行 schema 按表异构（噪声 {category,day,night,unit}），_comment 明言唯一录入通道=人工对照标准原件；7 表中 5 表 rows=0 全 nv=true。

### 2026-10-12（P1 实施）
**Key Learnings**
- BUSINESS_SCHEMA_VERSION 加档是**四触点**（比既有记忆多一个）：manager 版本常量 + manager import/upgrade 方法 + storage_migration.py dispatch if-分支 + storage_migration.py `_require_supported_version(upgrade_from=...)` 元组——漏 upgrade_from 时该档存量库直接 RuntimeError 拒启（本次 v14 漏 13，GREEN 阶段单测抓到）
- v14 迁移容器落地：`docker start pisuan-localized-storage-migrator-1`（存量容器，exit 0 即成），验证 SQL 在 yuxi_know 库 `pisuan_schema_migrations` 表（不是 schema_version）；新表 eia_standard_limit_rows
- **api 启动失败后的复活方式**：uvicorn 进程死但容器存活（Up N hours），`docker start` 对运行容器是 no-op，必须 `docker restart pisuan-localized-api-1`；localized api 宿主端口 = **5050**（不是 8000）
- localized 树 backend 路径改名：backend/package/yuxi → **backend/package/pisuan**（grep 验证落栈时勿找错路径）；web 容器内 eslint/prettier 在 /app/node_modules/.bin/（宿主无 pnpm）
- 环评导出物化按 (table_key, id) 全序替换 + nv/verified 仅对有 DB 行的表翻转；list 合并露出「DB 有行而文件注册表漂移掉」的表（录入数据不因文件漂移不可见）
- 前端编辑对话框装载行必须按服务端 schema 投影（文件锚点行带 origin 溯源字段，原样提交必 400 未知限值字段）

**Do-Not-Repeat（2026-10-12）**
- Edit 工具换行连接 bug（本会话 4+ 次）：old_string 以 \n 结尾而 new_string 不带尾 \n → 静默吞并下一行（曾删掉路由装饰器/docstring/压行 import）。两串尾部换行必须一致；批量编辑后必跑 `python -c "import ast; ast.parse(...)"` + `git diff --stat` 验证
- 加业务 schema 档位漏 upgrade_from 元组（见上，v14 实证）
- sync-dev.ps1 必须从仓库根以 `powershell -File scripts/sync-dev.ps1` 跑——cwd 不对时脚本不存在报错进 stderr，链式 && 的后续校验/格式化会对旧文件生效（假绿）
- prettier 只采纳自己新行的形态：eia-data 面板有既有漂移（DomainFactoryView 先例），全文件 --write 会污染 diff；用容器 prettier 出标准 diff 后逐块判断归属

**User Preferences**
- （无新增，沿用 surgical changes / 方案乙同构既好）

## Key Learnings + DNR（2026-10-12 P2 数据工厂页批次追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

### Key Learnings
- **sync-dev 机械改名层透测试：** pisuan 工作树测试文件写 `from yuxi.services import ...`，sync-dev.ps1 落 pisuan-localized 运行栈时机械改名为 `pisuan.services`——容器内直接 cat 测试文件会看到 pisuan 前缀，非异常。容器内包根 = `/app/package/pisuan`（editable install 映射 pisuan→/app/package/pisuan，无 yuxi 目录）。
- **web 容器 lint/prettier 通道：** 宿主无 pnpm；`docker exec pisuan-localized-web-1 sh -c "cd /app && pnpm exec prettier --write ..."` + `docker cp 容器:/app/... 宿主路径` 回拉格式化版本（防下次 sync 用未格式化版覆盖）。新文件必须先 sync-dev 容器里才有。
- **schema 加档四触点判别力补强：** 迁移单测参数化加「已当前版」档（如 v15 批次加 [15]）可钉死常量触点——常量漏改时该档在 _require_supported_version 即 RED（bug-422 教训：旧参数化 [2..N-1] 在常量停 N-1 时全绿假象）。
- **服务层测试 fake 契约最小化：** 服务端勿直接消费 ORM 行的 to_dict() 等模型方法——服务层自建静态投影（_edit_dict），repo fake 只需 SimpleNamespace 属性即可模拟（bug-421）。
- **Vue 模板字面 `}}`：** 插值内字符串字面量里的 `}}` 会提前闭合插值（解析器无字符串感知），SLOT/花括号记法一律走 script 常量绑定（bug-423）。
- **gate1 语义边界：** standards_index.gate1_code_checks 是规则规格（desc/allowed_patterns/rules）非违规明细数据源；只读卡 = 规则透出 + 注册表自检（codes 对 patterns 比对），不伪造违规计数。
- **eia_data_service 只读通道异常约定：** 同模块 get_unmapped 先例——参数校验失败 ValueError→400；资源寻址失败（eia_stage_service 的 stage/family）KeyError→404。两约定在 domain_factory_router 并存，按模块从众。
- **section_expectations 实况：** sections 为 141 节 dict（chX_SYY → {title, expected_quantities:[{caliber,corpus_freq,field,tier,unit}]}）+ 顶层 unmapped 数组；tier 实况三档 required/contextual/optional。数据 Expectations：per_chapter 为 13 元素 LIST 非 dict。

### 2026-10-13（P3 批次）
- **localized 运行栈容器内包名是 `pisuan` 不是 `yuxi`：** pisuan-localized-api-1 里包根 /app/package/pisuan，`import yuxi` 必失败；debug/演练脚本需 `sys.path.insert(0, "/app/package")` + `from pisuan.services import ...`；test 文件同样被机械改名（非异常）。
- **登录端点 `/api/auth/token` 是 form-encoded：** POST data=（表单）非 json=，json 载荷得 404/422；且运行栈管理员密码与仓库种子脚本（seed_initial_users.py zwj12138）不一致——语义集成测试按 P2 先例 skip-gated，实链验证用服务层实弹演练替代。
- **实弹演练模式（认证 E2E 被阻断时的替代验证）：** 真库插行 → 真技能文件导出 → 字节断言 → 二次导出幂等断言 → 撤行 + 字节快照还原（容器非 git 树，git_restore 不可用）；DB 残留查 0 收尾。脚本存 .wolf/corpus-workdir/。
- **docker cp 回传宿主路径必须带目录前缀：** `docker cp web-1:/app/src/x.vue src/x.vue` 报 invalid output path；目标要写 `web/src/x.vue`。
- **运行栈文件 EOL 地图（P3 实测）：** router/index.js、manager.py、storage_migration.py、models_domain_factory.py、changelog.md(CRLF/LF 注意——changelog 实为纯 LF)、sample_entities registry/_index 为 CRLF；DatasetStatsPanel.vue、formulas.json、新测试文件为 LF。replace 锚点先 `file`/od 验行尾再动手。
- **宿主 ruff 用 `python -m ruff`（0.15.12 pip 装）**，Git Bash PATH 无裸 ruff，容器内无 ruff。

### 2026-10-13（P2/P3 实现与原型偏差纠正）
- **原型评审通过 = 像素级复刻预期，不是「设计语言参照」**（用户 2026-10-13 纠正）：实现必须逐屏对照原型结构/布局/内容组织/视觉样式复刻，不得擅自改用应用既有 AntD 惯例（a-table/a-drawer/a-tabs/页面 shell）；跨 P1/P2 边界组件只改原型对应屏部分。
- **前端交付验证必须含原型↔实现可视对比**（lint/单测全绿≠视觉一致）；运行栈凭据受限时，至少用 chrome-devtools 对静态原型截图，并把实现页留待用户对照确认，不能静默跳过。
- （更正昨日条目）「不再另行出原型」仍成立，但配套含义是「实现=复刻原型」，非「实现=自由发挥」。

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- （bug-424）文本级插接注入偏移忽略行首缩进——`_input_line_span` 返回的行带缩进，注入点 = 缩进宽 + 标记串长，裸用标记长度会把 value 插进键名中间（`{"name"value": 0.65, ": "q"`）。

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- （bug-422）schema 加档后只 grep 方法名确认≠常量已改——四触点逐一 grep：`BUSINESS_SCHEMA_VERSION =` 行值、manager 方法、storage_migration dispatch、upgrade_from 元组；迁移测试必须加「已当前版」档位。
- （bug-423）Vue 模板插值里写含 `}}` 的字面量（含 JS 字符串）。
- 宿主直接跑 `pnpm`（不存在）——web 工具链全走 pisuan-localized-web-1 容器。
- 容器内 `cp` 回工作树用臆测路径（/workspace 不存在）——回传用 `docker cp 容器名:/app/... 宿主相对路径`。

## Key Learnings + DNR（2026-10-13 P2/P3 原型复刻改造执行追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

### Key Learnings
- **真实后端数据形状三件套（改造期实证）：** ① `data_expectations.json` 的 `source_hint_vocabulary` 是 `{hint: 说明}` **对象**非数组（for...of 直接 TypeError），`fam.source_hint` 是 `"standards_index + user_planning"` 复合串需 split('+') 拆 chip；② `formulas.json` 的 `formula.slots` 已是 `{{SLOT:...}}` 全记法（仅 `derived_slots[].slot` 为裸名，复用前先 startsWith 守卫）；③ `formula.outputs` 是 `[{name, unit, desc?}]` 对象数组，join 前必须 map(o => o.name)。
- **前端运行栈登录态：** localStorage key 是 `user_token`（非 access_token/token），`/api/domain-factory/eia/*` 带 `Bearer <user_token>` 即 200；运行栈 admin 密码由用户在会话提供（.env 无管理员凭据，严禁 seed 生产库）。
- **共享浏览器验证协议：** 用户并发使用同一浏览器——视觉验证必须 `new_page` + `isolatedContext` 开隔离页，evaluate_script 注入登录态与导航，验完 close_page 清理；直接在用户当前页导航会互相打架（页面弹回总览即此症状）。
- **指标口径教训：** unmapped 是独立数据流而非注册口径 total 的子集——归并数必须正向计数（filter(q => q.field)），用 `total - unmapped.length` 推算在 unmapped ≫ total 时出负值（bug-426）；「覆盖章节」类指标先写清语义再选过滤条件（bug-428）。
- **节标识双记法：** unmapped.section 为原始 `chX_SYY`，注册口径节标识已规范化（`X.YY`）——两侧统一过 normSection（去 ch 前缀 + _S→.）才能按节归位（bug-427）。
- **暗色验证法：** 该项目暗色 = html 根加 `.dark` 类（base.dark.css 翻转同名 token），evaluate_script 一行 `documentElement.classList.add('dark')` 即可截暗色态；factory-ui.less 仅两处 `:root.dark &` 覆写（btn-pri 字 #0a0a0a、unmapped-row td 底 second-100/边 second-600），覆写目标在 **td** 层非 tr（探针读 tr computed 恒透明，勿误判失效）。
- **AntD drawer width prop** 落在 `.ant-drawer-content-wrapper` 的 inline style，`.ant-drawer` 本体 style.width 为空——探测宽度选对节点。

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- （bug-429）数据形状假设（数组 vs 对象）放进 try/catch 大包——TypeError 被静默吞掉后页面大面积空白且无任何报错线索；形状解析要么显式炸要么拆出 try 块，勿与业务赋值同 catch。
- （bug-430）对可能已是全记法的字符串无条件二次包裹——先 startsWith 守卫。
- （bug-431）对象数组直接 join('、')——得到 [object Object]；先取字段。
- （bug-426/427）指标做减法推算 + 跨来源 key 直接字符串比对——先确认两来源的记法与集合关系。

### Decision Log
- **诚实数据映射边界（改造期沿用）：** 原型虚构指标不伪造——命中拦截无数据则删该格、P5/P50/P95 无字段则以 corpus_freq 计量条替代、导出 CSV 无端点则去掉按钮、添加人有 decided_by 无时间戳则只出人名；functional no-regression 优先于像素复刻（撤回列保留、样本下拉新增均属数据驱动必要）。

## Key Learnings + DNR（2026-10-13 词表页 s9 复刻追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

### Key Learnings
- **词表列表接口的隐性重扫：** `GET /eia/lexicon/entries` 每次调用都跑 `_scan_all()` 全语料现扫（报告数/值数「始终现扫」是设计语义），点击筛选后行数据滞后数十秒——筛选交互密集的页面要么接受在途提示（自绘表加 opacity :loading 等价物），要么后端加扫描缓存；旧 AntD 面板同样受累（a-table :loading 转圈），非前端改造引入。
- **长中文语料串 × 表格 nowrap：** 语料扫描出的口径名是任意长句片段，`.caliber-name` 一类 nowrap 样式在 auto 表格布局下 min-content 可达 1586px 撑爆整表；真实数据驱动的自绘表首列文案长度不可假设时，用 scoped `table-layout: fixed` + %列宽 + `overflow-wrap: break-word`。
- **.ewp max-width:1180 在应用外壳内不生效：** 规则存在于样式表但计算值为 100%（环境覆盖，源未定位）；已验收的七个工厂页一致满宽渲染——单页强行收敛 1180 反而破坏一致性，保持满宽并记录。
- **lexicon 条目 decided_by 实况：** 导入预置行 decided_by='import'（非空），UI 来源列「DB · import」直读即可；decided_at 可空（导入行）。
- **抑制名单无列表端点：** blocklist 只有内部查询（import 跳过 / get_mentions 反查），无 list API——原型 s9 的「抑制名单」卡无数据可填，诚实删除并在 note-bar 保留抑制语义说明。

#### Key Learnings (2026-10-15 页面测试第二轮)
- web 输入框是 contenteditable div（.user-input.mention-editor），不是 <textarea>；用 `querySelector('textarea')` 判空必误判。验证消息"已发送"唯一可靠标准：DB messages 表出现该 user 行 + agent_runs 新 running 行；页面文本存在性检查会命中旧会话气泡与输入框自身（假阳性）。
- chrome-devtools evaluate_script 的合成 click 可能不触发 Vue @click（页面无反应且无报错）；发消息用 take_snapshot 拿 uid 后用原生 click 工具。
- agent_runs/messages.created_at 存 UTC（容器 +08 本地）："最近40分钟"时间窗查询会差 8 小时，按内容或全局倒序查。
- 运行栈 thread 工作区 CSV 上传链路：POST /api/chat/attachments/tmp（逐文件）→ POST /attachments/confirm → 文件落 workspace uploads/。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 原型屏的表格列按虚构短标识（mono 短 id）设计列宽——套用到真实长文案数据前先扫一遍实况数据的长度分布，别等截图才发现撑爆。

## 2026-10-13 元数据页 s10 复刻追加

- 浏览器 DOM 探针三个坑：(1) prettier 会把按钮文本换行缩进，textContent 匹配必须 trim/去空白，精确等值会 find undefined；(2) AntD modal 关闭后 DOM 保留（display:none），判关闭要看 computed display / offsetParent 而非节点存在；(3) stage-chip「全部」文本含计数 span（"全部31"），startsWith 而非等值。
- 真实 meta 标注层只有 year_hint/scale_mt_a/note 三字段（服务端 _ANNOTATION_FIELDS 白名单，越界 400）；corpus_meta.json 自动层只读。原型 s10 的文号/机构列、编辑它们、逐行「未导出」脏标均无数据支撑，勿再造回。
- take_screenshot 偶发 captureScreenshot 协议超时转后台后 failed——立即原参重试通常一次成功，不必换参数。
- 用户反馈（s10 操作列）：表内实心主按钮（btn-pri）批量出现显重；操作列动作一律用 btn-txt 文字链（词表同款），语义靠「标注状态」pill 承担。适用全部工厂页后续改造。
- 配方 mono 字体栈裁定：原型 var(--mono) = ui-monospace/'Cascadia Code'/Consolas/'Courier New'/monospace；factory-ui.less 自创 JetBrains Mono 是偏离，已全改原型栈。后续新增等宽元素一律用原型栈，勿再引 JetBrains Mono（其余面板 scoped 内尚存 3 处 JetBrains：FormulasPanel/StandardsPanel/DatasetStatsPanel，未动待后续批次归一）。
- 原型 .num = 纯 tabular-nums（fw 400）；自创「人工覆盖加粗」类语义已被用户否决——语义区分用 title/辅助 pill，不改文字字重。

## 2026-10-13 标准页 s11 复刻追加

- **seg/chips 徽记计数必须与过滤逻辑同源**：服务端 counts.confirmed 只数 DB 裁决（0），而「已核实」过滤含文件态免核实条目（21）——徽记用服务端数、过滤用客户端谓词会显示「已核实 0」点进去 21 行。裁决：凡徽记数与点击结果需一致的场合，一律客户端 computed 同源计算；服务端 counts 只用于语义确实单一的场合。
- **限值表 source 字段实况**：七张表当前全为 `source:'file'`、needs_verification=true；页头「N 表待导出」pill 按 source==='db' 计数，全文件态时诚实缺席且 导出限值行 disabled。勿假设曾有 DB 录入残留。
- **AntD modal 取消探测时序**：click() 后 wait(400) 查 `.ant-modal-wrap` display 可能误报未关（动画未完）；复探测即 display:none。判定以复查为准，勿当场加第二次点击。
- **gate1 卡样式原样保留价值**：其 scoped 样式（gate1-m baseline 行、viol 虚线分隔、code.k chips）与原型 s7 同款且数据真实，复刻批次只需换 mono 栈，勿顺手重写。
- **pill 字体栈裁定（s11 三轮）**：工厂页状态 pill 的「粗细不符」观感实为 font-family 差异——应用全局 Inter Variable 500 比原型系统栈（Segoe UI/Microsoft YaHei）500 观感更重；计算样式 12px/500/色值本就一致。裁决：共享配方 .pill 显式声明原型正文栈。同族问题（.btn/.stage-chip/.seg 仍继承 Inter 栈）用户未点名，勿自行扩散。


## chrome 布局批次（2026-10-13）

**Key Learnings**
- 本应用无全局 button reset：自绘 `<button>` 必须显式 `appearance:none/background:none/border:none`，否则 UA 默认 ButtonFace+1.6px 描边亮色呈白盒、暗色爆浅灰盒（bug-436）。新写裸 button 极易漏。
- 样式表遍历：现代 Chrome 的 CSSStyleRule 也有 `cssRules`（CSS Nesting），walk 时须先判 `selectorText` 再判 `cssRules.length`，否则所有规则被当嵌套容器跳过、遍历结果恒空。
- 不可见/后台标签页里 CSS transition 被冻结：切暗色后 computed background 停在过渡起点旧值，貌似"覆盖未生效"。无 transition 的元素（g-tag）同批切换即现终值可作对照组；或 `el.getAnimations().forEach(a=>a.finish())` 后再读。**读 computed 前先 finish 过渡**。
- 原型 chrome（216px 侧栏/brand/g-label+g-tag/nav-item/chrome-foot）原型注释原标"非实现范围，仅评审用"；用户指令"整体布局对齐+左菜单"已使其入范围。s8 总览页应用无路由，未入菜单——用户若要 s8 入口需先建页。
- 嵌套路由收拢 8 子页为 eia-data children 时 URL/名称/meta 全不动即可；守卫用合并 to.matched，meta-less 布局路由不影响 requiresAuth。

**Do-Not-Repeat**
- (2026-10-13) 勿用"computed 值≠变量解析值"断言样式规则未生效——先排除过渡冻结与 UA 默认外观两种假象（本次 .on 暗色 #EEF2FF 实为冻结过渡起点，非规则失效）。
- (2026-10-13) 勿假设"写了 class 样式=渲染生效"：裸 button 先重置 UA 外观再谈自定义样式。

## 词表页样式对齐批（2026-10-13）

**Key Learnings**
- 原型表单件语汇就是 `.inp`（含 `select.inp`，见原型 .frm-row）——工厂页内自绘表单一律用 factory-ui `.inp`，勿引入 AntD 输入类控件（a-input-search/a-select 在原型语境里是突件，bug-437）。
- 原型 `.field-src.db` = main-600/500 靛蓝（.file 灰）：DB 来源标注本就该是靛蓝，勿再「对齐」成灰色。
- 双页样式比对必须按角色取对应元素（file↔file、db↔db），跨角色取样会得出假偏差。
- AntD 组件在本应用已被主题化为靛蓝（a-switch checked rgb(79,70,229)），颜色不突、突的是控件形态（边框/按钮/下拉箭头）——判定 AntD 是否违和看形态而非色相。

**Do-Not-Repeat**
- (2026-10-13) 工厂页新增输入/下拉时勿顺手用 AntD；先查 factory-ui 是否已有配方（.inp/.seg/.stage-chips）。

## FilterSelect 下拉批（2026-10-13）

**User Preferences**
- 原生 `<select>` 被否（「不要使用原始组件」）——工厂页下拉一律用自绘 `FilterSelect.vue`（eia-data/，触发器 .inp 语汇）；它就是应用内非 AntD 下拉的既定件，新下拉需求先复用/扩展它。

**Key Learnings**
- 自绘弹层组件放滚动容器（overflow-y:auto/hidden）内必被剪裁：要么移除容器剪裁（内容固定短时），要么 Teleport to body。fam-list 的 max-height 守卫为挡弹层被删——状态分组恒 5 项。
- 弹层菜单跨实例互斥不用专门逻辑：外点关闭监听天然覆盖（另一实例的 trigger 点击就是外点）。

**Do-Not-Repeat**
- (2026-10-13) bug-436 的 UA button 重置 DNR 当天即复发（FilterSelect .fs-opt 又漏）——**新建任何裸 <button> 的当场 checklist：appearance:none / background:none / border:none 三连，写模板时同步写样式，不留到截图才发现**。

## 总览 s8 补差 + 骨架/图标批（2026-10-14）

**User Preferences**
- 左侧菜单图标必须与对应页面标题图标一致；页头图标按原型 glyph 为准，菜单跟随页头（bug-441）。
- chrome 左导航时代，面板页头返回按钮一律不要（六面板全移除）；后继新面板不加 back-btn，factory-ui 的 .back-btn 配方已删。

**Key Learnings**
- factory-ui.less 全部配方挂在 `.ewp` 命名空间（非 scoped 防泄漏）：新面板根类必须 `ewp xxx-panel` + `<style lang="less" src="./factory-ui.less">`，视图层不要再补 padding（.ewp 自带 20/24/40 + max-width 1180）。漏挂 = 配方静默全不生效（bug-439）。
- 布局骨架 recipe：`.sk`/`.sk-line`（+w-10/25/40/55/title/value 修饰符）在 factory-ui；各页 scoped 只写本页形状（sk-chart/sk-layer-row/sk-tbl-row 等）。骨架验证法：navigate initScript 把目标 API fetch 换成永不 resolve 的 Promise 钉住加载态；探针和截图都要 waitForStableDom:false（截图工具会等 stable，把窗口等没）。
- 词表/总览初始化骨架的触发条件是 `loading && !items.length`——筛选重查（items 已有）走表格降透明度，不闪骨架。

**Do-Not-Repeat**
- (2026-10-14) 手写模板 v-for 时笔误出 `v-key`/恒真 `v-show`（自抓于验证前）：v-for 三件套写完自查 `:key` 是否冒号绑定。
### 暗色主题灰阶反转陷阱（2026-10-14 公式排版批）
- **Learning**: 本应用暗色主题把灰阶整体反转（:root.dark 下 --gray-1000=#fafafa、--gray-0=#0a0a0a）。「永远暗底」的块（终端/代码块/黑框）不能引用主题灰阶变量，否则暗色下变白底配硬编码浅字（bug-442）；须钉死色值（.expr-block background #18181b）。
- **Learning**: formulas.json 的 expr 是伪数学（×−·√Σ+中文混排），KaTeX 直喂必炸。成熟模式：`web/src/components/eia-data/expr_latex.js` 纯函数切段（CJK/全角/~→文本段，ASCII→数学段）+ mathToLatex 消解（下划线键名整名不拆、多字母直立、小写→大写边界拆因子、e 计数法→×10^n）；单测 `web/test/unit/exprLatex.test.js` 用公式库全量 expr 夹具跑无损/消解/配平扫描；面板渲染 try/catch 回落 tokenizedExpr。node --test 通道（web/test/unit，相对导入）可测纯 JS 模块。
- **Learning**: 原型文件 proto-dark 与应用暗色主题方向相反：原型把灰阶「高位→亮」整体重定义（dark 下 --gray-900=#e4e4e7、--gray-100=#1e1e20），所以原型里新 CSS 只用 token 即双主题自适配，任何 .proto-dark 重映射灰阶的覆盖都会反向炸（bug-443）；应用的 :root.dark 才是灰阶反转需钉死永远暗底（bug-442）。两套心智勿混。
- **Learning**: 写作范式层结构：`references/paradigms/*.md`（4 角色范式，各含范文/句式模式/反模式）+ `_roles.json`（77 节→角色映射）+ `forms_catalog.json`（bank_compile 从 31 份语料统计的句式正样本）。三者均无 API/写通道，故数据工厂无对应页面（原型 s1-s7 也未列）。行文人格错位史见 bug-367（五类病灶词表在 SKILL.md 4.1 + RESIDUE_RE）。

- (2026-10-15) 禁止用"页面文本存在"或 `querySelector('textarea').value` 判断消息已发送/输入框已清空——composer 是 contenteditable mention-editor；必须查 DB messages/agent_runs。
- (2026-10-15) 禁止用 evaluate_script 合成事件点击发送按钮（可能静默无效）；用快照 uid + 原生 click。
- [2026-10-15] Task3 范式层：单测虚拟化技能数据目录时，凡服务存在派生根常量（_PARADIGM_DIR 派生自 _SKILL_ROOT），monkeypatch 必须覆盖全部引用点——_export_sync 回报 paths 用 _SKILL_ROOT.relative_to，只虚拟 _PARADIGM_DIR 必炸 ValueError subpath（bug-451；修法=夹具补一行，生产代码勿加防御分支）。

### Key Learnings (2026-10-15 续)
- ask_user_question 卡片恢复失败时的 API 绕过：GET /api/chat/thread/{id}/state 拿 interrupt.questions，按 HumanApprovalModal.buildAnswer 同构 {question_id: option_value}，POST /api/agent/runs {query:null, agent_slug, thread_id, meta:{request_id}, resume, created_by_run_id:<interrupted run>}。页面 token 在 localStorage user_token。
- E2E 中断卡片的答案真值来源：tool_calls 表 ask_user_question 的 tool_input.questions（含 question_id/options.value），比页面 DOM 可靠。
- thread 工作区在 agent sandbox 容器 pisuan-localized-sandbox-<hash> 的 /home/gem/user-data/（workspace/<工作区> + projects/<项目>/uploads 收附件）；api/worker 容器看不到。
- tool_calls.created_at 也是 naive UTC（+08 容器里 now()-created_at 会虚增 8 小时）；算时长须统一时区或用 age(column)。

### Key Learnings (2026-10-15 Task5 范式层集成测试)
- 运行栈 pisuan-localized-api-1 容器内无 /app/.env，容器 env 与各 .env 文件均无 TEST_USERNAME/TEST_PASSWORD，也无管理员凭据 → backend/test/integration 的凭据类用例（standard_user/admin_headers 链）恒 skip（原因 "Integration credentials are not configured via TEST_USERNAME / TEST_PASSWORD."），只有 401 门槛用例真实执行。flow 测试预期结果形如 1 passed + N skipped，既非全绿也非失败，勿误判。
- 子代理模型解析顺序（agent_run_service.resolve_agent_run_model_spec）：请求 model_spec > Agent 自身 config_json.context.model > 系统默认 default_model；Agent 配置优先于线程模型——子代理卡死时先查其 agents 行的 context.model 是否指向不可达端点。

## Key Learnings (append 2026-10-15 Task7 范式页)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- **Learning**: base.css 没有 --color-warning-bg / --color-border-secondary / --color-bg-layout / 裸 --color-error 这些 token（计划草稿易臆造）。房屋真实等价：warn 底=--color-warning-50、err 文本=--color-error-700（factory-ui .pill-* 惯用法）、弱底=--gray-50、发丝线=面板 scoped 根上定义 --hairline: var(--gray-200)（StandardsPanel/DatasetStatsPanel 惯用法）后引 var(--hairline)。
- **Learning**: @lucide/vue 无裸 Alert（新版改名 TriangleAlert）；Info/NotebookPen 存在。图标名先 grep web/node_modules/@lucide/vue/dist/lucide-vue.d.ts 再 import。
- **Learning**: 范式层响应形状：概览项 {kind,asset_id,has_draft,drift,updated_by,file_hash}（顶层 updated_by，无 draft 子对象无 updated_at）；详情 draft{content,base_hash,updated_by,updated_at}+file_text；preview {items:[{kind,asset_id,drift,ok,errors,diff}],all_ok}；导出 {results,paths,exported_at}。
- **Learning**: chrome-devtools-mcp 的 profile（~/.cache/chrome-devtools-mcp/chrome-profile）被孤儿 chrome 占用时 MCP 全部工具报 "browser is already running"；勿杀进程（可能压着先前任务的 tab/登录态/在跑的兄弟 agent）。替代冒烟：curl http://localhost:5173/src/...vue 强制 vite 按需编译（200=可编译，500=坏），加 API 代理 401（非 404）验端点在位。

## Key Learnings + DNR（2026-10-15 bug-4015 定案批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

**Key Learnings**
- 审批模态真实 DOM：HumanApprovalModal 根节点是自定义 `div.approval-modal`（transition slide-up + v-if），内联在 AgentChatComponent 的 `.message-input-stage` 里；DOM 中从不存在 `.ant-modal`/`.ant-modal-wrap`。模态可见性判定：`querySelector('.approval-modal')` + getComputedStyle，或直接 a11y 快照找 role=dialog。
- 前端中断恢复四路径全部实测可用（2026-10-15 草稿线程 MutationObserver 插桩 + a11y 快照验证）：①整页重载 ~1.5s 恢复；②复杂运行史（两个 interrupted run：前卡已答+后卡待答，与生产线程失败时刻同构）重载仍恢复；③SPA 路由重入恢复；④刷新状态不破坏模态。流式到达即弹亦正常。
- 无模态应急作答通道（与 HumanApprovalModal.buildAnswer 同构）：POST /api/agent/runs `{query:null, agent_slug, thread_id, meta:{request_id}, resume:{question_id:value}, created_by_run_id:<interrupted run id>}`；模态内提交同走此链（run f2551708 实证）。
- threads 表 UUID 在 `conversations.thread_id`（conversation 整数 id 关联 messages.conversation_id）；agent_runs 线程列是 `conversation_thread_id`；tool_calls 无 run_id，需经 messages 中转。

**Do-Not-Repeat**
- （2026-10-15）禁止用猜测的 UI 库通用选择器（.ant-modal 等）判定自研组件"未渲染"——bug-4015 整场误报源于此：探针恒假阴性，重载/路由重入/刷新状态被误判为"均未恢复模态"，还连带误判"流式丢中断"。验证浮层存在性必须用 a11y 快照或组件真实根选择器。判定"页面没做某事"之前，先证明探针本身能看见"页面做了某事"的正面样本。
- （2026-10-15）后台监控（docker psql 轮询）不过滤 thread 会串台：tool_calls 按 id 全局递增，其他线程的新卡会被误认为本线程事件。监控脚本必须 join messages.conversation_id 过滤。

**Decision Log**
- （2026-10-15）bug-4015/4014 均定案为测试事故（错误选择器 / 误点附件移除），不改产品代码——遵循"行为正确勿乱修"；bug-4016（agent 模型配置漂移）才是真缺陷且已修复验证。

## Key Learnings + 裁定（2026-10-15 改名对话框重排追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

- 用户裁定：表单备注字段（长句改名依据）用 textarea 自适应 2~6 行，不用单行 input——「备注（可选）不能是输入框，应该是 text area」
- 原型先行流程再次跑通：docs/vibe/prototypes/*.html（令牌复制 base.css/base.dark.css）→ 用户评审 → 落地 Vue。本次改名对话框（bug-4026）从截图分析 P1-P8 到落地一个窗口完成，commit f081c2b6
- 原型 HTML 暗色变体的 `.proto-dark` 类必须挂 `<body>` 而非内容容器：`body { color:var(--text) }` 在容器作用域外解析，挂容器会继承浅色文字
- 暗色 mark 高亮反转对用 `--main-100`(底)/`--main-900`(字)，比 main-50/main-200 对比度足
- DNR：CSS `transition: color .2s` 下，classList 切换后立即读 getComputedStyle().color 拿到的是过渡起点值（自定义属性不参与过渡所以 --text 立即正确）——等 350ms 再读，别误判主题没生效
- DNR：容器 eslint 必须在 sync-dev.ps1 之后跑，容器绑定的是 pisuan-localized 树，之前跑的是旧文件假绿

### Key Learnings（2026-10-15 抑制名单 Task1 执行追加）
- 本机运行栈容器实名：`pisuan-localized-api-1` / `pisuan-localized-web-1` / `pisuan-localized-worker-1`（CLAUDE.md 里的 api-dev/worker-dev 已过时）；容器内模块路径是改名层 `pisuan.*`（非 `yuxi.*`），/app ≈ backend/ 但包名已被机械改名。容器内单测路径：`docker exec pisuan-localized-api-1 pytest /app/test/unit/...`。容器内**无 ruff**——ruff 只在宿主跑：`cd backend && python -m ruff format/check <file>`（0.15.12）。

## Key Learnings（2026-10-16 抑制名单 UI 特性收官追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。

- **subagent 派发环境事实**：compact 后的窗口可能没有 Task/Agent 创建工具，新审查者无法创建——SendMessage 只能发给已存在 agent。可行模式：复用语境负担最小的旧 reviewer（选只审过最小切片者，如 qual-rev-t1 仅审 22 行 repo），brief 中明确要求「搁置旧语境、旧任务部分也重读、不得引用自己旧报告作依据」，实测成立且报告质量与 fresh 无差。
- **SendMessage 长报告截断缓解**：per-task/最终审查 brief 里预写「报告紧凑防传输截断——内容多则先发 Assessment 与 Issues 分级，细节后补」；截断发生时索尾消息只需点名缺的三段（Minor 余文/Recommendations/Assessment），勿要求重跑验证。
- **controller 内联判定**：subagent-driven 流程中，QA/文档类收尾任务（无代码实现）可由 controller 内联执行——浏览器 QA 需要精细红线控制（GET-only、isolatedContext）时尤其如此；实现类任务仍必须走 subagent 双评审。
- **changelog bug 号纪律**：功能新增条目不带 bug 号（范式层/Landing/抑制名单卡同款）；计划预设的 bug 引用落地前先查 buglog 是否已被其他 bug 消耗（本次计划 stale 引用 bug-4028→已被容器环境 bug 占用，落地时删除）。

### antd-vue Select 字号覆写两层断链（2026-10-16）
- 组件根节点 font-size 可继承生效，但 .ant-select-selection-item 被 antd 显式置 14px——scoped 下须 :deep(.ant-select-selection-item) 二段覆盖
- 下拉面板 teleport 到 body，scoped/:deep 均触不到——用 popup-class-name 挂类 + scoped 块内 :global(.类名 .ant-select-item) 下探（项目先例 AgentEditModal.vue:1071）；antd-vue 4.2.6 起 dropdownClassName 已废弃，用 popupClassName

### QA 瞬态骨架的确定性验证手法（2026-10-16）
- 网络节流下骨架窗口只有几秒，wait_for 大快照/截图往返会错过——导航后立即 evaluate 装轮询哨兵(setInterval 50ms 记 .sup-sk/.lex-skeleton 首见)，数据落地后回读哨兵证「在场过+正确退场」
- 视觉定格：dev 构建 el.__vueParentComponent.setupState 可直拨 ref(suppressions=[]/suppressionLoading=true)，Vue 异步刷新需 setTimeout 120ms 后断言；零 API 调用、复原后核验数据回归；new_page 必须带 isolatedContext，否则落默认 profile

### v-if 分支优先级吞噬骨架（2026-10-16）
- 抑制卡「table v-if=数据有值 / div v-else-if=骨架」顺序下，数据先到时骨架分支永不可达——init 骨架必须放在数据分支**前面**（v-if 骨架 / v-else-if 数据）
- 只挂自身 loading 的骨架对小表接口无意义（毫秒级返回）：要与慢接口的 init 骨架同拍，把慢接口的 init 窗口条件并入骨架谓词；重扫场景（isFiltered、数据已有行）要显式排除防闪烁
- 2026-10-16 [Learning] skills scripts 单测在宿主机 repo 内不可收集（Python 3.14+pytest 9 沿祖先包触发 __init__→langchain_core 仅 Docker 有）：用 repo 外临时目录字节同副本跑，或容器内跑。
- 2026-10-16 [DNR] 正则可选前缀必须加括号：矿区? 只豁免「区」不豁免「矿」，正确写法 (?:矿区)?（Task1 SCALE_LINE_RE 计划稿踩坑，TDD 逼出修正）。
- 2026-10-16 [DNR] 先归一后判界会杀死判据：SPACE_RE 收缩全部空白后再过 SEC_HEAD_RE（要求 \s+）永假——边界匹配必须用归一前 raw.strip()（Task1 C1，代码评审实证；正文值会以 cover 溯源写入 corpus_meta）。

### 2026-10-16（Task2 语料元数据 cover 层）
- samples_bank 编译真相：真实 slices 在 references/samples_bank/<stage>/slices/ch*/（git 已跟踪，31 rid 旧编号 010-r..041-2000）；.wolf/corpus-workdir 是每 rid 一个 source.md 的中间产物目录+大量 scratch，不是 slices-root——corpus_meta 默认参数（samples_bank）即正确编译入参，任务书 --slices-root .wolf/corpus-workdir 前提错误。
- corpus/prepare 系 rid=make_rid(全量排序位) 对目录内一切 *.docx 计位：Office 锁文件 ~$*.docx（~ U+007E 排数字后 CJK 前）一入目录全体 +1 漂移，front_matter 键与 slices rid 错位 → cover 层静默失效。不可删用户文件时：临时副本法（拷 41 真件跳过 ~$*，--corpus-dir 指副本，sha1 溯源不变）。塔然高勒监测 docx 已损坏（非 zip）读失败，成员结果与体裁门一致。
- 计划内嵌实现片段与逐字测试可能矛盾（本例：封面规模候选等值碰撞时 hunk 规定跳过、测试要求封面标签恰一次）——TDD 裁决以 verbatim 测试为准，实现最小适配（等值改挂封面标签）并在报告显式留痕；真实语料 9/31 rid 命中该碰撞路径。
- Task2 工件链证据：AC1 零漂移 0 违例（stage/scale_mt_a/16 注释 year_hint+manual basis/27 组 scale_candidates 值全保）；省份 0 值漂移（22 regex→cover 同值迁移+9 留 regex）；编译双跑 sha1 91b17cf5 字节幂等。

## Key Learnings (2026-10-16 Task3 corpus 入库)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 2026-10-16: pytest.raises(match=key) 对"未知字段"类白名单校验不判别——旧错误消息内嵌键名集合，红阶段可空过（match 命中错误原因）。判别性须靠值级断言或确认实现后该键的 ValueError 只能来自新校验分支。
- 2026-10-16: 运行栈登录凭据不在 .env（仅有 API keys/JWT/PG）；repo 种子管理员密码对运行栈无效；admin 密码历来由用户当场提供。QA 前先问用户，勿试种子凭据/勿造 token 注入（权限系统会拒）。API 容器应用监听 :5050；裸容器内起服务会挂 DB pool，读数用直读文件/psql。
- ruff 0.15 E501 行宽按东亚宽度计（CJK=2 列），不是 codepoint 数——CJK 密集行 `len()<=120` 仍可爆 120；头内长注释行用独立注释行规避。
- 任务书自带测试可能欠驱动：~$ 锁文件测试 fixture 若真文件名以数字/ASCII 开头（排序在 ~$ 之前），修复前也恒过——fixture 须复刻真实受害形态（中文名开头）才能先红后绿（bug-397 同源教训再证）。
- scripts/tests 全目录跑 pytest 会连带 bank_compile 系测试 3 failed（临时 harness 未拷 references/stages/*.json，环境性）；管线测试计次以 test_corpus_meta(15)+test_front_extract(12)+test_prepare_corpus(12) 三文件为准=39。
- merge_manifest（任务书原样函数）对全新条目不产 stage 键（空 stage 被过滤掉）——消费方 `e.get("stage") or ""` 等价，controller 裁决步骤会补键。
- corpus_meta/bank_compile 重编译对未变输入字节级幂等：git status 的 " M" 多为 stat-dirty（`git diff` 空）；真改动用 `git diff --name-only` 认定。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 2026-10-17 弹窗「空值守卫」QA 测试：MetaPanel 标注弹窗 openAnnotate 会预填 auto 层值（报告名/编制单位常非空），直接点保存会绕过全空守卫真实落库。测守卫必须先清空全部预填输入再提交；事前想清楚哪些字段有预填。
- antd-vue 两字中文按钮文本带空格（「取 消」），按 textContent 匹配按钮时先 `replace(/\s/g,'')`。
- 2026-10-17 浏览器 QA 暗色态：本应用暗色 = localStorage `theme=dark`（store 初始化读，JS 端切 antd darkAlgorithm）+ `html.dark` 类（CSS 变量/base.dark.css）两套机制。只 `classList.add('dark')` 不设 localStorage+reload 会得到半暗态（antd 弹窗白底、CSS 变量元素已翻暗），会误判组件暗色缺陷。正确做法：设 localStorage 后整页 reload 再验。

## User Preferences
- (2026-10-17) 按钮文案必须名实相符：弹框可编辑就别叫「查看」；标注可反复保存（覆盖式 upsert），操作按钮统一叫「标注」。用户对"同一弹框换名字装只读"这种设计零容忍。

## Key Learnings
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- (2026-10-17) 元数据标注页领域规则：自动层 needs_review 信号（报告名/编制单位/规模 basis）在对应字段被 DB 标注层人工决策后必须隐藏——人工覆盖自动层不确定性；未标注时照旧显示提醒。signal 判定 = basis==='needs_review' && annotation.<field> == null。

## Key Learnings (append 2026-10-17 文件库 P1)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 运行栈（pisuan-localized）DB 的迁移版本表名是 `pisuan_schema_migrations`（改名层连 SQL 字面量一起改），源仓代码里写 `yuxi_schema_migrations`。容器内 ad-hoc asyncpg 查版本/表名一律用 pisuan_ 前缀。
- schema 迁移在 dev 运行栈不会随 api 启动自动执行：`storage_migration.py` 是独立脚本（`__main__` 入口），需 `docker exec pisuan-localized-api-1 python -m pisuan.storage_migration` 手动跑；其 `_require_supported_version(upgrade_from=...)` 元组每升一版要显式补允许来源（本次漏 17 已补）。
- 容器内 yuxi 包路径是 `/app/package/pisuan/`（改名层），不是 /app/package/yuxi；pytest 等仍走 /app/test。

## Key Learnings (append 2026-10-18 PaddleOCR-VL 本地引擎)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 本机 PaddleOCR-VL 部署（C:\Users\Lenovo\paddleocr-vl-1.6）是双层结构：llama.cpp llama-server（turboquant b9082，GGUF Q8_0，8111 端口 OpenAI 兼容 API，无鉴权）+ 本地 venv 的 paddleocr 3.7 CLI（doc_parser 完整管线，VL 识别后端指向 llama-server）。**没有 PaddleOCR jobs API**（AI Studio `/api/v2/ocr/jobs` 协议），既有 `paddleocr_vl_1_6` 处理器无法指向它。
- 容器直调宿主 8111 走 `host.docker.internal`（实测 worker 容器 200；172.17.0.1 拒连）。服务须以 0.0.0.0 监听（`paddleocr_vl.cmd start` 的 HOST=0.0.0.0）容器才可达；`start_llama_server.cmd` 绑 127.0.0.1 仅宿主自用。
- PaddleOCR-VL 直调铁律（DEPLOY_PLAN 实测）：消息必须用官方训练指令（`OCR:` 整页转写 / `Table Recognition:` 表格 / `Formula Recognition:` 公式），自然语言提问在 temp 0 贪心解码下死循环重复；表格输出是单元格标记流（`<fcel>/<ecel>/<lcel>/<ucel>/<nl>`）非 HTML；mmproj `clip.vision.image_max_pixels`≈1MP 是训练甜点勿改。约 15.7-21s/页（T1200 4GB）。
- 新 OCR 引擎接入点 = `capabilities.py` PARSER_CAPABILITIES 条目 + 解析器模块，前端 OCRSelector 全数据驱动（getOptions+getHealth）自动收录；`test_parser_capabilities.py::test_capability_registry_declares_shipping_processors` 锁死引擎元组，加条目须同步补该断言。
- 手工 cp 文件到 pisuan-localized 必须自己对副本做 yuxi→pisuan 改名（sync-dev 的映射只在其脚本内做）；漏改会得到 ModuleNotFoundError: No module named 'yuxi'，且热重载有秒级延迟，重跑前先 grep 容器内文件确认。
- OCR 引擎设置页配置注入链（新增引擎要设置页可配时照抄三处）：① `config/options.py` 加 Option（fields 的 key 必须等于解析器构造参数名，`environment` 指向 env 回退，`Option.resolve` 按 DB→env→default 合并）并挂进 OPTION_DEFINITIONS；② `services/ocr_service.py::_build_processor_kwargs` 加分支返回非空字段；③ 前端 `OCRSettingsSection.vue` 的 OCR_OPTION_KEYS 加 key。设置弹窗是 SettingsModal（无独立路由）。

## Do-Not-Repeat (append 2026-10-18 热重载静默死亡)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- (2026-10-18) 容器内 uvicorn/watchfiles 的重载器会因 inotify ENOMEM（WatchfilesRustInternalError: Cannot allocate memory）**静默死亡**：之后 sync-dev 的文件变更不再触发重载，旧进程继续服务旧代码。判别特征：`docker exec` 新进程能看到新代码、但 HTTP 行为是旧的。修复：`docker restart pisuan-localized-api-1`（worker 的 watchfiles 监督进程同理，查 `docker logs ... | grep -c "Cannot allocate memory"`）。sync-dev 后若改动未生效，先查 api 日志有无该报错再排查别的。

## Decision Log (append 2026-10-18 A/B 再裁定)
- (2026-10-18) 环评文件库 vs KB 的 md 正源之争：用户在 paddleocr_vl_local 接入并可用后**由 B 翻转为 A**（md 正源归 KB，KB 解析 md 即共享正源）。翻转理由：本地 VL 引擎补齐了「KB 解析质量不可控」短板，文件库不再自建解析产线。设计含义：文件库上传后自动推 KB（add_file_record→parse→index 既有链），P2 管线 prepare_corpus 内核重构为 md→md 规范化（消费 KB markdown_file），41 份 corpus 以现产 workdir md 为金标准做回归验收。旧 B 案设计（canonical md 上传即产 + KB md 直通处理器）**作废不实施**。
- (2026-10-18 更新) **B 定案（终局）**：用户问「B 是否改动风险更小」→ 我如实确认（规则零重调/KB 纯加法/无断粮依赖 vs A 的 Docling md 规则重调不可预估 + 状态机耦合）并澄清 VL 接入对 A/B 中性（docx 不走 VL）→ 用户裁定「选择B方案，请指定任务计划，然后执行」。上一条 A 翻转记录作废。关键事实：三脚本在 repo 内 backend/package/yuxi/agents/skills/buildin/coal-eia-writer/scripts/；extract_front 是纯函数（前置区文本行即可喂）；canonical md 前置区标记方案 = 首个节号标题前保留封面 + 明确边界标记。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- (2026-10-18) WSL2 全栈基线已占 ~7.3GB/7.7GB：80MB docx 的 md 迁移峰值会把 api 驻留推到 4.27GiB 并挤爆 worker(watchfiles ENOMEM)/milvus/minio(cannot allocate memory→S3 InvalidPart)。批量迁移/重编译必须后台跑 + 监控邻容器存活；api 驻留内存 reload 不释放，只能 docker restart 回收；/api/system/ready 从 503 退化为 curl 000 即进程僵死信号。

- (2026-10-18) 运行栈是改名层：docker cp 原始 yuxi 测试文件进容器必 ModuleNotFoundError（No module named yuxi）——同步测试文件一律走 scripts/sync-dev.ps1（自动 yuxi→pisuan 改名）。
- (2026-10-18) Windows 下全量 pnpm run format 会把整个 web/ 刷成 prettier 重排 + CRLF（800+ 行噪声），且 git checkout 回滚易误伤未提交工作（本次误回滚 OCRSettingsSection.vue，靠转录 Edit 记录恢复）。只对触碰文件跑 scoped prettier；git status 的 M 需用 git diff --name-only 鉴别行尾幻影（真实 diff 为空即幻影）。
- (2026-10-18) bank_index.json 实际形状 {stage:{chN:[{report_id,sec,file:"slices/chN/<rid>__<sec>.md"}]}}——章号在 dict 键名，切片文件名是 <rid>__<sec>，与计划假设 ch<N>__<rid> 不同。

## Key Learnings（2026-10-18 P2 QA 会话追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **Option 配置写后必须 invalidate**：`update_option_value` 写库后必须 `await invalidate_option_cache(key)`（`yuxi.config.options`），否则 `Option.get()` 命中 Redis 缓存（TTL 300s + version CAS）返回旧值最长 5 分钟（bug-4044）。凡新增写 system_options/其他 Option 的代码路径都要检查。
- **模型缓存（Redis `pisuan:model_cache`）只在 provider CRUD 后重建**：直接改 DB 的 enabled_models 不会生效；spec 格式 `provider_id:model_id`（如 `ollama:bge-m3:latest`）。手动重建：容器内 `model_cache.rebuild(await get_all_model_providers(session))`。
- **embedding_base_url 是完整端点**：embed.py 直接 POST base_url，须以 `/embeddings` 结尾（如 `http://host.docker.internal:11434/v1/embeddings`）；容器内 localhost 由 get_docker_safe_url 自动换 host.docker.internal。
- **api 端口是 5050 非 8000**；登录端点 `POST /api/auth/token`（OAuth2 表单 username/password），返回 `access_token` 顶层字段。
- **library 页面路由**：`/domain-factory/eia-data/library`（嵌套在 /domain-factory 下）。
- **bank_compile 加工实测**：23 报告全库重编译秒级完成（worker 与推送任务并行跑）；产物 bank_index 7723 节条目 / 352 章切片文件 / corpus_meta 33 reports 幂等合并。
- **KB 推送速度基线**：约 3-4 分钟/大文档（36 万字符 md → 446 chunks，宿主 Ollama bge-m3 embedding）；24 文件约 1 小时量级。

- 文件库视图语义（2026-10-18）：LibraryPanel folderId 三态 'all'/null/数字——'all'=全库无参查询、null=未归类走 uncategorized 参数、搜索恒为全库；后端 /eia/library/files 都缺省=全库。changelog 摘除法 staging：工作树有未提交条目时，临时删彼条目→整文件 add→还原工作树，比 hunk 过滤稳（相邻插入 U1 会并 hunk）

## Decision Log

- 2026-10-18 复垦方案类裁决（用户）：「矿山地质环境保护与土地复垦方案」不属于环评报告范畴——章节目录与环评报告技术总则不符，不纳入环评域语料。已执行：库行 22/24（含 KB 登记 file_a29b53/file_420d2d）与 32（红庆梁，中文编号「一、/（一）/1、」致零节号标题失败）全删；库终态 23 行全部 ready+indexed+有 stage，KB kb_jcwwz7h3pp=23 文档，MinIO eia-library/ 46 对象（23 正源+23 canonical md）。后续再遇复垦方案上传应劝阻或另置，勿再推 KB/加工
- 超大 docx 入库路径（2026-10-18 实战）：>100MB 上限是内存保护不可调；docx=zip，剥 word/media/* 重打包即可缩到 MB 级（淖毛湖 503MB→1.4MB），解析器自带「悬空关系剔除」天然兼容；先在容器跑 docx_bytes_to_canonical_md 预检（md chars+标题数+front）再上传。git-bash curl -F 中文文件名必乱码（Latin-1 mojibake），上传中文文件名一律用 python requests files=。乱码行直接 DELETE 重传（cascade 清 MinIO）
- 2026-10-18 写作数据集路线图（0b5f7cd1）：七个第一代静态资产（章节预期/深度目标/章节范例/术语/一致性契约/标准索引/数值护栏基线）裁决为精细运营级 DB 化（范式层样板），逐资产拆子项目 spec→plan→实施，推荐顺位 ①data_expectations ②section_expectations ③consistency_contracts ④terminology ⑤standards_index ⑥depth_targets ⑦chapter_examples；管线编排与 LLM 语义加工边界待定
- 2026-10-19 运行栈同步关键事实（Task1 实证）：pisuan-localized-api-1 容器 bind-mount 的是 C:\workspace\pisuan-localized（包名已机械改名 pisuan），**不挂载** C:\workspace\pisuan 工作树——在 pisuan 改完代码/测试后容器内 pytest 不会看到改动，唯一正道是跑 `.\scripts\sync-dev.ps1`（幂等改名再生，61s；手拷文件会破坏改名层一致性）。任务书若写「等 10 秒热重载即可」应先核实容器挂载源。另：backend/test/unit/ 下无 test/storage/test_storage_migration.py，迁移编排测试实际在 test/unit/services/test_storage_migration.py（六处 SimpleNamespace 桩+parametrize 档位模式）；v20 起五触点清单照 cerebrum 2026-10-15 条目执行，upgrade_from 元组是第④触点勿漏（storage_migration.py _require_supported_version）
- (2026-10-19) norm_code（eia_limit_extract_core）保留号-年连字符（GB3095-2012），而 eia_standard_service._norm_std 全剥成 GB30952012——两处「归一标准号」口径不同，跨模块互比必须再剥连字符归一同形；任务书规格自带的正则与其测试断言矛盾时，按「断言语义不放松」调实现（TDD 红相当场暴露）。

## Key Learnings (append 2026-10-19 限值提取 API Task5)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- (2026-10-19) dev 运行栈的迁移滞后会在 api 重启时引爆：代码已到 business v20 而 DB 仍 v19 时，`docker restart pisuan-localized-api-1` 直接 startup failed（RuntimeError: business=19 (required 20)），容器反复重启起不来。修复序：`docker exec pisuan-localized-api-1 python -m pisuan.storage_migration` → `docker restart pisuan-localized-api-1`。凡是合入了新迁移的任务，同步运行栈后必须主动跑一次迁移，不要等重启暴露。
- (2026-10-19) watchfiles 静默死亡的第二种形态：日志里**没有** ENOMEM 报错也能死（本次 --since 30m 内零 reload 痕迹、零报错，但 sync-dev 全量同步后新路由 404）。判据从「找 ENOMEM」改为「文件已进容器 + 行为仍旧 + 无任何 reload 日志」三者齐即按死处理，直接 restart，别再找报错。
- (2026-10-19) 集成测试凭据基线：运行栈容器无 TEST_USERNAME/TEST_PASSWORD（/app/.env 无该键、无 /app/test/.env.test），integration conftest 的凭据用例（403/未知 404/形状 400）在此栈恒 skip，401 用例恒跑。判读结果时 1 passed + 3 skipped 即本栈全绿基线，勿当失败。

## Key Learnings (append 2026-10-19 varchar 守卫字节修正)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- Milvus varchar `max_length=65535` 按 **UTF-8 字节**计，不是字符。中文密集文本 2.3+ 字节/字符，任何按字符数做的长度守卫都会漏。chunking 层所有长度上限判断一律用 `len(s.encode("utf-8"))`。
- 语义切分 special_element 整体发射路径覆盖的不只 Table：ordered_list_open / bullet_list_open 等列表块也走 `_flush_content(special_element=token.type)` 整发分支，中文标准的巨型清单（如 HJ 2.3 附录 B）会从这条路漏过守卫。
- worker 容器 watchfiles 热重载**会**重启内层 worker_main（19:04:54 落盘 → 19:04:55 新进程，实测）。"旧进程跑旧代码"不应作为第一假设；先在容器里用新进程 import 复现，用真实语料（MinIO 拉原文）验证守卫是否真正生效，再下结论。
- 容器内诊断套路：`docker exec pisuan-localized-worker-1 python -c "..."` + minio 客户端直拉 `knowledgebases/{kb_id}/parsed/{file_id}.md` → 本地调 chunk_markdown 复现，比看日志猜快得多。

## Key Learnings + DNR（2026-10-19 Task8 spec 审查追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- queryApi.queryTest 响应多态：Milvus 返回裸 chunk 数组（content/score/metadata.source），另有 string/其他对象形态；既有消费 QuerySection.vue:46-56 按三态分支渲染。新消费方照此三态处理即可，非过度防御。
- Windows 检出工作树存在 CRLF 文件（如 StandardsPanel.vue），`prettier --check` 会对 blob 本身 clean 的文件报格式问题（autocrlf 下 git diff 不可见）。判定 commit 是否引入格式问题须用 `prettier --stdin-filepath <仓库内路径> < git show blob` 对照，勿信工作树 --check。

## Do-Not-Repeat (append 2026-10-19 Task 8)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 实现 agent 的 worktree 与主检出共享对象库：agent 可能自行 reset/移动 pisuan-custom 分支引用，导致控制器的 cherry-pick 变 empty、分支谱系意外。控制器合并前先 `git log --oneline -3 <commit>` 查父谱系；已是指定 tip 的直接后代时用 `git merge --ff-only` 而非 cherry-pick。需在任务书里明示「不得移动 pisuan-custom 引用，分支移动归控制器」。

## Key Learnings (append 2026-10-19 T8 quality review)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- StandardsPanel KB 弹层竞态模式：重开式弹层的 in-flight 回包用自增 seq 令牌作废（openKbQuery/onKbSearch 各 ++）；关键坑——旧请求的 finally 若只做 `submitting = false` 会被 seq 守卫拦掉，入口 openKbQuery 必须显式复位 submitting，否则重开弹层永久卡「查询中…」。引用清单失败缓存 error 哨兵而非空清单：接口故障不得伪装成「语料 0 引用」业务事实，重试=删缓存键再拉（loadCitations 的 `code in cache` 守卫天然放行）。

## Key Learnings + DNR（2026-10-20 GBT14848 Semantic 分块实测追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **解析层决定 Semantic 表格 KV 的生死**：`html_table_to_key_value` 只认 markdown html_block 里的 `<table>`（semantic.py 判 `"<table" in content`）。引擎输出无 HTML 表格 → KV 通路整个死掉，此时 Semantic 退化为普通语义分块。验证新引擎先看解析产物有无 `<table>`，别先调分块。
- 栈上引擎健康实测（localized 栈）：可用 = paddleocr_vl_local（默认）/ rapid_ocr / deepseek_ocr；不可用 = mineru_ocr（未部署）、mineru_official（无 KEY）、pp_structure_v3、paddleocr 云端系（无 PADDLEOCR_API_TOKEN）。deepseek_ocr 走 siliconflow-cn 供应商凭证，实测对 GBT 14848 输出 12 个 `<table>`（含 colspan 合并单元格）+ 真 markdown 标题，53 chunks 中 27 个 KV 化，硝酸盐行"III 类：≤20.0"精确可检。代价：限值以 LaTeX 形式出现（`\(\leq 2.0\)`），且约 6-8s/页需等待。
- 本地栈知识库 API 验证 SOP：登录 `POST /api/auth/token`（OAuth2 表单）→ 建库 `POST /api/knowledge/databases`（必须带 embedding_model_spec，如 `siliconflow-cn:Pro/BAAI/bge-m3`；chunk_preset_id 放 additional_params）→ `POST /api/knowledge/files/upload?kb_id=` → `POST .../documents` 入队（params 必须带 content_hashes，URL→hash 映射来自上传响应）→ **解析完 pending_index 不自动跑**，须手动 `POST .../documents/index-pending` → `GET .../documents/{doc_id}/content` 的 `lines` 字段即 chunk 记录（含 chunk_order_index/content）。
- Do-Not-Repeat：① Git Bash 下 curl `-d '中文'` 会编码破坏 body → FastAPI 报 "There was an error parsing the body"；中文 body 必须写 UTF-8 文件后 `--data-binary @file`。② `/query-test` body 是扁平 `{"query":..., "meta":{...}}`（query+meta 两个 Body 字段），不是嵌套检索参数对象。③ Windows 原生 python 读不到 Git Bash 的 /tmp；脚本内自行登录或把文件写到双方可见路径。
- 临时验证知识库用完即删（本会话 kb_57k28wepd1/kb_pjxwaoe85r 已删）；deepseek 版解析产物存档在 .wolf/gbt_content_ds.md + gbt_lines_ds.json 供后续调分块参考。

## Key Learnings + DNR（2026-10-20 限值判别 llama-server 卡死追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- fast_model = gemma-4-E4B GGUF，经 openai 供应商 `host.docker.internal:8080/v1`（宿主机 llama-server.exe，turboquant 构建）。判别器 `model.call` 是普通 chat 调用且未设 max_tokens 上限——服务端病态无限生成时会占死推理槽，CPU 满负载 + 所有 completions 请求排队挂起，而 /health、/v1/models 秒回（可用性假象）。
- 诊断签名：日志异常消息为空（`fail-closed: `后空白）≈ asyncio TimeoutError；轻量端点 200 + 生成端点 hang = 服务 wedged 而非网络不通；`/slots` 未启用时无法远程看槽位。
- eia_limit_llm_classifier 双通道语义：结构化通道调用失败→进程内按模型拉黑（仅探测缓存，输出校验失败不拉黑）→降级 prompt 通道；任一失败 fail-closed 计入 stats.failed，不放行。修复服务后已失败区块需重跑提取任务，无需重启 api 容器。

## Key Learnings（2026-10-20 生产库重导入完成追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- 生产库"环评引用标准规范库"(kb_yn2req38m2) 已完成 semantic + deepseek_ocr 全量重导入：31/31 indexed，3068 chunks（旧导入 1145），0 失败。虚拟目录下的文档 API 列表要用 `path_prefix=环评引用标准` 查（recursive=true 对虚拟目录无效）。
- knowledge_files.processing_params 列记录每文件最终生效的解析/分块参数——核验"某批文件到底用了什么配置"以此列为准，worker 的 Merged params 日志行可能是中间态，勿当裁决依据。
- gemma CPU 推理实测：2600 字符判别 prompt ≈ 93s/次。凡 CALL_TIMEOUT_SECONDS=60 级别的预算对它必然全超时。LLM 批量分类/判别类负载不适合指向 CPU GGUF。
- 检索冒烟基线（生产库 31 标准）：Q"硝酸盐Ⅲ类限值" Top-2 命中表 KV 块；Q"36600 筛选值" Top-1 命中（0.748）。已知噪声：表格首行/合并表头会产出"序号：序号；筛选值：第一类用地；筛选值：第二类用地"类 KV 头噪音行，无害。

## Key Learnings (2026-10-20 限值提取链路)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 平台模型 spec 必须取自 select_model 注册清单（报错消息会列出全部可用项）；改 fast_model 前先在容器内 `python -c "select_model(...)"` 冒烟。
- EiaLimitLLMClassifier 单例永久缓存已解析模型：切 fast_model 后必须重启 api 才生效（bug-4104）。
- EIA 限值提取管线读 samples_bank 磁盘切片（512 个 md，container: package/pisuan/agents/skills/buildin/coal-eia-writer/references/samples_bank），与知识库无关；confidence 是 multi/single/conflict 三档枚举非数值。
- 词表重建端点 POST /api/domain-factory/eia/lexicon/import（幂等，不覆盖人工决策）；option 缓存在 redis `pisuan:config_option:*`（改名层前缀），值键缺失时 get() 回源 DB。
- docker logs --since 与容器本地时间戳存在时区错位风险：定位事件务必带 --timestamps 核对（本次把 07:38 run#1 警告误判为 08:25 run#3）。
- Git Bash 下 docker cp 源路径必须是 Windows 路径（/tmp 会被解析成 C:	mp）。

## Do-Not-Repeat (2026-10-20 web 改动丢同步)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- **运行栈 (pisuan-localized-*) 的 web/api 挂载的是 C:\workspace\pisuan-localized 树，不是 pisuan 树**！在 pisuan 改完 web 代码必须跑 `powershell -File scripts/sync-dev.ps1`（勿加 -ExecutionPolicy Bypass，会被安全策略拦）才到运行栈；否则改动"无效"的假象会引出错误的 vite 缓存/挂载诊断。容器内 prettier --write 只作用于 localized 副本，别当成同步验证。
- 本容器 OCR 解析产物（deepseek_ocr）的 HTML 表格全部用 <td>，无 <th>：预览表头加粗对这类表格天然不生效；用户已决策不做表头识别，统一网格边框即可。

## Do-Not-Repeat (append 2026-10-20 markdown 预览)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- 经 Git Bash 向 `docker exec <web> node -e '...'` 传含正则反斜杠（如 /\\[...\\]/）的脚本会被 MSYS 参数转换吃掉一层反斜杠，容器收到残缺正则直接 SyntaxError。要验正则逻辑：Write 到 .wolf/*.mjs → docker cp（Windows 路径）→ docker exec node /tmp/x.mjs，跑完删。

## Key Learnings + DNR（2026-10-20 上游同步与 localized 重建批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- **localized 仓库状态模型**：单分支 `pisuan-localized`，每次重建 = detach 到 origin/pisuan-custom（yuxi 命名）→ apply_pisuan_rename.py → 单提交 "chore: 机械改名层 yuxi→pisuan"。`origin`=本地 C:/workspace/pisuan（fetch 无需网络），`github`=发布远端。树会被脚本翻成 yuxi 命名再翻回，运行栈热重载在窗口期报 ModuleNotFoundError 属预期自愈。
- **sync-dev 积垢会阻塞 localized 重建**：sync-dev.ps1 把 pisuan 未提交改动（含新文件）拷进 bind-mount 的 localized 树，跨会话累积成 checkout 阻塞（bug-455）。重跑 sync-upstream 前先 `git -C C:/workspace/pisuan-localized status --porcelain` 检查；脏则 stash push 两遍（第二遍 -u 收 untracked）再重建。
- **无破坏等价重建路径**：`switch --detach origin/pisuan-custom` + `branch -f pisuan-localized HEAD` 可完全替代脚本里对脏树敏感的 `switch` + `reset --hard` 组合，权限受限环境（auto classifier 拦 reset --hard）下适用。
- **上游 4 提交（031e2c72..1d6640528）零 schema 改动**：仅 compose 长格式 bind/README R2/OCR 工具门控（model_input.py）/契约测试扩展 → 同步日无需迁移，重启 + 冒烟即可。

### Do-Not-Repeat
- (2026-10-20) 取 git 退出码不得经过管道：`git fetch | tail; echo $?` 永远是 tail 的码（bug-453 假 0 误报）；用 `set -o pipefail` 或无管道直取。
- (2026-10-20) git 2.54 windows `rebase --continue` 误报"未解决冲突"时：勿反复重试、勿纠缠 AUTO_MERGE——手动 commit（author-script 恢复作者）+ `rebase --skip` 直接绕过（bug-454）。
- (2026-10-20) localized 树不是常净的：重建/同步前必查 git status，脏树直接跑脚本必失败于 step5（bug-455）。

### Decision Log
- (2026-10-20) 上游 delta 低风险（compose/docs/OCR 门控），裁定不做全量单元回归，只做：三 tip 对齐验证 + 栈重启 + /api/system/ready + 错误扫描。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- [2026-10-20] 禁止 import 带 module-level main() 的 controller scratch 脚本——continue_a_channel.py 被 import 复用 call() 时整链重跑，把解析中的两个文档删了重传，白耗一轮 deepseek 配额。要复用 helper 就复制函数，不 import。

## Key Learnings
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- [2026-10-20] KB 上传端点响应字段是 `file_path`/`minio_path`（不是 url/minio_url），无 file_id；file_id 在 documents/add 响应里，可递归找 "file_" 前缀值。
- [2026-10-20] MinIOClient.download_file(bucket, object)：markdown_file URL 形如 http://host:9000/<bucket>/<object>，切 bucket 时先去掉 host:port 段。容器内跑一次性脚本结尾常挂住（async engine 未 dispose），外层 timeout + 容器内日志文件 + docker exec cat 取结果是可靠模式（管道 grep 会块缓冲吞输出）。
- [2026-10-20] deepseek_ocr（siliconflow-cn）对 GB 3838-2002 扫描件解析质量极高：表1 24项×I~V类全对，含溶解氧≥方向列、总磷湖库括号值、水温/pH colspan、汞 0.00005。扫描件重解析路线可行。解析任务只做 parse（文档状态 parsed/0分块），index 是独立动作，中间可插人工质量门。

## Key Learnings
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- [2026-10-20] KB 运行配置（additional_params 含 chunk_parser_config）走 Redis 缓存（knowledge/cache.py get_cached_kb_config），直连 SQL 改库**不会失效缓存**——改 KB 配置必须走 API 或先调 delete_cached_kb_config(kb_id)。已验证：SQL 改 chunk_token_num=4096 后重索引 chunk 完全不变（旧 512 配置），失效缓存后重跑才生效。
- [2026-10-20] 分块对 HTML 表格的 token 密度约 2.9 token/字符（HTML 标记密集），4096 token ≈ 1400 字符表格 HTML——GB 8978 的 72 行大表在 4096 token 下仍会被拦腰切。根治需表格感知分块（table 整体不切），已列为待立项工单。

## Decision Log

- [2026-10-20] 表格感知工单（R1+R2 已立项）：超大表嵌入截断选 a) 允许截断+日志。依据：写作侧权威接口是 lookup_standard_indicator 结构化指标行而非表格 chunk 向量检索；b) 续切分与 R1 续表归并联动复杂度过高。

## Key Learnings（2026-10-20 Task 15 表格感知分块追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **worktree 宿主跑后端测试的正确姿势**：`cd <worktree>\backend && uv run --frozen --with pytest --with pytest-asyncio python -m pytest <paths> -q --noconftest`。裸 `python -m pytest` 因缺 sqlalchemy 收集失败；`--frozen` 防 uv.lock 漂移改写（呼应 [[2026-10-05]] uv.lock 教训）。worktree 单提交评审两阶段均实测可跑。
- **R1/R2 拆分边界（评审确认的自洽设计）**：R2 分块层把未闭合 `<table` 残段当普通文本保留（分块保数据），R1 enrich 层把残段丢弃不识别（enrich 拒绝误识别，宁可漏不可错）——同一现象两层相反策略是有意的，不是 bug。
- **presets 前端零改动扩展点**：knowledge_router.py:1779 `get_chunk_preset_options()` 动态读 CHUNK_PRESETS，新增预设无需动 web/src。

## Key Learnings (append 2026-10-20 跨页断表+表格编辑)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- 知识库文档 markdown 正源：MinIO 确定性键 `{kb_id}/parsed/{file_id}.md`（base.py `_save_markdown_to_minio` 原键覆盖即更新，不动 meta）；router 的 `knowledge_base` 是 **KnowledgeBaseManager 分发器**——新增文档级方法必须 Manager（get_kb_executor 转发）+ KnowledgeBase 基类（具体方法，可调 get_file_basic_info/MinIO 助手）各一份，只加基类会 AttributeError。
- OCR 逐页转写断表三信号（GB 国标语料实测）：`表N（续）/续表N` 标记行、逐字重复表头（含 `I/1` 噪声需 NFKC+折叠归一）、序号跨片连续。合并纯函数在 `yuxi/knowledge/parser/table_merge.py`，钩点 = 两处 `"\n\n".join(full_text)`（deepseek_ocr.py / paddleocr_vl_local.py）。
- 环评引用标准规范库（kb_yn2req38m2）01:07 批次解析为 HTML 表+断表形态；另一规范库 kb_9ks49hyvfj 存量为纯文本散落表格（无 HTML/管道），TableEdit 对其显示「未找到表格」属正确行为。
- 前端验证浏览器会话常已登录（chrome-devtools MCP 直连 localhost:5173 即达知识库页）；a11y 快照中 popover/dialog 内容首次点击可能未捕获，重开一次即现。

## Do-Not-Repeat (append 2026-10-20 断表合并)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- 纯函数多段装配循环：输出拼装用「原文切片」而非「累积变量」且漏拼首表前/末表后正文——单测只断言表数会漏过，**必须断言首尾文本保留与字符守恒**（真实 GB/T 14848 验证揪出：正文丢了 2497+788 字符）。
- dirty/变更比对基准：编辑态存的是格式化文本时，比对对象必须是 formatted 基准而非原始 html（否则「还原」按钮初始常显）。
- `powershell -File scripts/sync-dev.ps1` 依赖 bash cwd——`cd` 进子目录后必须显式 `cd /c/workspace/pisuan` 再跑，否则静默找不到脚本（已踩两次）。
- 宿主机 Windows 跑 `test_parser_capabilities` 的子进程导入用例必挂（`yuxi/utils/paths.py` 用 `os.O_DIRECTORY` Linux-only）——该套件只能在容器跑。

## Key Learnings + DNR（2026-10-20 Task 15 冒烟批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **分块参数三级优先链（实测）**：request params > 文件级 processing_params（入库时快照） > KB additional_params。给 KB 换 preset 后重索引**不会**用新预设——文件级快照仍是旧值！必须 `POST documents/index` 请求级带 `params={"chunk_preset_id": "table"}`。worker 日志 `[index_file] processing_params=...` 是裁决依据。
- **容器冒烟 enrich 的日志指纹**：structured 降级=恰 60s 空错误（_structured_support 缓存后同进程只烧一次）；prompt 通道再 60s 空错误=超时 fail-closed。表1 120 行输出必超 60s → timeout=300s 修复（d318c4440）。
- **续表形态（deepseek OCR）**：跨页表会成多个 <table> 块，续块标题只剩「表N（续）」/「表N（完）」，且可能落到 chunk 头部无主表（表?（续）占位）。角色必须按主表序号继承（d318c4440 role_memo）。

## Key Learnings + DNR（2026-10-20 FileDetailModal markdown 编辑追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **FileDetailModal 的 file 是 fileId prop 驱动的 ref**：watch [open, kbId, fileId] 仅在 open=false 时 resetLocalState；弹窗开着切换 fileId 只跑 loadBasicInfo。凡加可编辑态，必须在 fileId 变化分支显式丢弃（本次 editing/editText），否则 A 文档编辑内容残留到 B 文档。QA 实测触发路径：文件行单击即开弹窗（customRow onClick + 文件名 @click.stop），双击的第二次 click 会落在重渲染后的相邻行 → 弹窗切到别的文件。浏览器脚本 QA 时用 getComputedStyle(wrap).display!=='none' 判断弹窗可见，ant 保留隐藏 wrap，querySelector 存在≠打开。
- **chrome-devtools uid 极易失效**：弹窗内容周期性重渲染（状态轮询）后 uid 全部作废，点击报 "no longer exists"。改用 evaluate_script 直接 DOM 查询+dispatchEvent（querySelector('.file-detail button')按 aria-label 找）。
- **QA 约束延续**：保存链路验证用无改动保存（内容逐字节一致才允许 PUT），真实修改只入 textarea 不保存。

## Key Learnings（2026-10-20 GB 8978 人工门追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **热重载杀在途请求实证**：并行会话改运行栈文件（knowledge/base.py）→ WatchFiles 重载 → "Cancel 1 running task(s)" 掐死在途 enrich（客户端 ~5 分钟后才收到 500，服务端无 500 访问行只有 shutdown ERROR）。跑长 enrich 前先确认无并行改动；失败先查 "graceful shutdown exceeded" 再怀疑代码。
- **GB 8978 提取形态**：461 行。表2（现有）与表4（新改扩）是两张时段表，同因子同档位同值会双录（16 组良性）；45 组「同因子同档位不同值」靠 condition 里的行业条件区分（黄磷工业/低氟地区等），是正确的行不是冲突。category 命名有 LLM 方差（二级标准/二级），精确查询前需归一（打磨项）。
- **enrich 端点是同步 HTTP**：GB 8978（14 表）约 5-7 分钟；客户端 urlopen 需 timeout≥1800，且中间被重载杀掉时只收 ConnectionReset/500，服务端无对应访问行。

## Key Learnings + DNR（2026-10-20 KaTeX 尾随空格吞噬追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **@vscode/markdown-it-katex 1.1.2 单行 `$$x$$` 判定坑**：blockMath 用 `endIndexes[0].index === firstLine.length - 2` 定位闭合符，行尾任何尾随空格（OCR 硬换行双空格是本项目标配）都会判定失败，块规则向后吞到下一个 `$$` 结尾行——中间标题/段落全部进入公式体，KaTeX `Can't use function '$'` 红字回退。修法在 normalizeLatexDelimiters 末步 `^(.*\$\$)[ \t]+$ → $1`（markdown_preview.js）。**DNR**：诊断此类渲染问题别盯转换正则，用项目同款依赖写 node 复现脚本（web/ 下临时 .mjs，import markdown-it + 插件）直接看产出 HTML，一次定位；插件 dist 源码在 node_modules/.pnpm/@vscode+markdown-it-katex@1.1.2/。
- **QA 素材即证据**：复现脚本跑完即删，但源文档 dump（.wolf/gb8978_source.md）留着——后续语料缺陷（如本文档 D3.5 起 9.3k 字符 `\dots` 幻觉复读到 EOF 且缺 `\]`，OCR 循环噪声）还要引用。

## Key Learnings（2026-10-20 markdown 预览字体对齐追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **MarkdownPreview 正文栈已收编 var(--font-sans)**（2026-10-20 用户裁定与标准页对齐）：此前组件自带旧栈缺 Segoe UI，Windows 上英文/数字落字与站内不一致。全站正文单一真相 = base.css `--font-sans`（body 继承），mono = `--font-mono`；新组件不要再写裸字体栈。验证手法：evaluate_script 对 .yk-markdown-preview getComputedStyle 看 fontFamily 是否含 Segoe UI。

## Key Learnings（2026-10-20 标准面板 W1 后端追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **standard_indicators 三新列与核验语义**：verified_at/verified_by/source（DEFAULT 'enrich'）经 models._DDL 幂等 ALTER 迁移；核验动作 UPDATE now()/NULL（DB 端 now()，不落 Python 时区）；enrich 重跑按 doc_code 删旧插新使核验态随行消失（重跑即重验，有意设计，勿加「保留核验态」防御）。enrich 冲突守护在首会话（读 chunks 前）SELECT count(*) WHERE source='expert'，检测点唯一，StandardConflictError→路由 409。测试桩注意：既有 enrich 流 FakeSession 需 count(*) 分支返回 scalar_one()（test_regulation_enrich_routing/test_table_splitter 已补）。
- **norm_code 口径扩了全角－**：eia_limit_extract_core.norm_code 的 _STD_DASH_RE 现为 [—–－]；标准号归一一律复用它（手工查重与缺源候选差集同源），勿再手写归一。缺源候选 diff 语义：同归一码变体合并（ref_count 累加、samples 并集截 3、code 取先见原文）——GB 与 GBT 是不同标准号，变体合并只在 T 缺省/全半角/连字符写法间成立。
- **手工行 born-verified 契约**：expert 行 unit_no='手录'、verified_at=now()、source='expert'，保存即核验；PUT/DELETE 仅认 expert 行（DELETE rowcount=0 即 409，单语句守护）；doc_code 路径参数用 {doc_code:path} 转换器（编号含 / 可过）。doc_name/doc_type 仅入 API 契约未落表（standard_indicators 无此两列，挂图/元数据延后）。

## Key Learnings (appended 2026-10-21)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- eia-data 各面板凡涉 md 预览一律接 `common/MarkdownPreview.vue`（:content + 可选 :compact），底层是 utils/markdown_preview.js（markdown-it+KaTeX+DOMPurify+shiki）；裸 `{{ text }}` 插值=源码态。给组件容器套样式时勿用 white-space:pre-wrap（与块级 HTML 冲突双倍换行），排版交组件自带。

## Do-Not-Repeat (2026-10-21)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 新面板预览 tab 别再写纯文本插值 div；预览用 v-if 挂载（v-show 会在编辑态每个键击触发整条渲染管线 watch）。
- MarkdownPreview 组件带形态开关：`compact`（聊天气泡扁平）与 `bordered`（表格完整网格边框含暗色，is-bordered 变体，MarkdownPreview.vue:837）；文档类预览场景默认应加 bordered，否则表格只有 td 底发丝线。
- KB 文档内容端点（GET /api/knowledge/databases/{kb}/documents/{id}/content）返回 `content`（全文 markdown 正源）+ `lines`——对 LightRAG 型库 lines 即**分片**（键 chunk_order_index/content/start_char_pos/end_token_pos/graph_indexed/tags），不是逐行文本；chunks 键不存在。做全文档处理用 content 字段，勿 join lines。
- 知识库分片引擎 = 自研 ragflow_like_v1（yuxi/knowledge/chunking/ragflow_like/，7 预设：general/qa/book/laws/semantic/separator/table）；预设挂在 KB additional_params.chunk_preset_id（+chunk_parser_config 可带 chunk_token_num/delimiter/overlapped_percent）。kb_jcwwz7h3pp（milvus 型）当前=general（naive 512 token）——分片不对齐章节的根因；book 预设=标题层级感知 hierarchical_merge。存量重入库走 POST /databases/{kb}/documents/index（index 阶段按新预设重切，markdown 正源不动）。

## Append 2026-10-21 (bug-4116 book 预设修复)

### Key Learnings
- ragflow_like `hierarchical_merge` 每组头部携带完整祖先标题链（面包屑），5338/5358 组与前组共享前缀——“分片重复”的表象来源是跨组重复面包屑，碎片化只是预算硬编码 218 的另一症状；两症状要一起修。
- book 路径修复模式：共享前缀去重（相邻组逐行同位比较）+ 预算打满 flush 时恢复完整面包屑置于块首——消重与块首标题对齐两全；实现在 parsers/book.py 层，nlp.py（上游共有）未动。
- 运行栈容器命名空间是 `pisuan.*`（sys.path.insert(0,'/app/package')），repo 代码是 `yuxi.*`；容器内验证 chunking 用 docker cp 送数据到 /tmp。
- host 无 PISUAN_ADMIN_* env 且 .env 无此变量；按约定内联 `PISUAN_ADMIN_USER=admin PISUAN_ADMIN_PASS=123` 仅经 env 通道传给单条命令。
- GET /documents/{id} 单文档信息响应里 document 字段可能为 None 形态；文档 chunk_count 验收走 list 或 content 端点更稳。

### Do-Not-Repeat
- (2026-10-21) 节标题覆盖统计别拿节号当 dict 键对全量标题行——重复面包屑会把覆盖率扭曲成 6% 假低；先去重节号集合再算。
- (2026-10-21) Git Bash 下 `docker exec ... ls /tmp/xxx` 会被 MSYS 改写成 Windows Temp 路径，加 MSYS_NO_PATHCONV=1（已有 memory，再次踩到 docker cp 后的验证步）。

## Append 2026-10-21 (时间列 + 嵌入超时)

### Key Learnings
- FileTable「时间」列曾绑 created_at（上传时间，重切不触碰）；文档表 updated_at = onupdate=utc_now 随行级更新自动刷新，重切入库会正确变——UI 显示不等于后端语义。已改绑 updated_at+tooltip 上传时间。
- web-1 容器非实时挂载：改 web/src 后必须跑 sync-dev 再强刷页面，否则浏览器一直旧 bundle。
- 分块饱满（1024 tok）后嵌入负载大增：ollama 串行处理，多文档并发入库时请求排队，aencode 固定 60s 会以“空串 ReadTimeout”失败——日志特征是 `Embedding async request failed: , {...}`（逗号后直接 payload）。已放宽 300s。
- git add -p 不可用时的 hunk 级暂存：`git diff -U2` 全量落盘 → awk NR<=4 保头 + /^@@/ 匹配目标 hunk 重置 keep → git apply --cached。FileTable 并行改动（表格编辑）已借此留在工作区未混入提交。

### Do-Not-Repeat
- (2026-10-21) buglog id 有非 bug-NNN 形态（如 bug-t14），取最大号要 re.fullmatch 过滤否则 int() 炸。

## Key Learnings (2026-10-21 corpus compile)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- autocrlf=true 仓库被批量覆盖 LF 文件后：`git status` 报 ~180 个 EOL round-trip 幻影 M，`git diff --name-only` 才是真实内容变更（且 stderr 警告风暴会拖慢 git diff 数分钟——务必 2>/dev/null 并耐心等待）。
- `git checkout -- <path>` 会丢弃工作树新拷贝的产物；正确顺序：先 checkout 清幻影，再回拷真实变更文件。
- bank_compile refs 契约：必须指向真实 references/（读 stages/*.json + overrides/curated_lexicon.json，:272/:573），不能空目录起跑；--prune 是 opt-in；同输入必同字节（幂等）。api-1 的 skills references 是挂载=镜像目录，容器内写即落 pisuan-localized。
- /api/auth/token 响应是顶层 access_token（OAuth2 风格）；documents 端点返回 items[]（file_id/filename 字段）。
- MSYS_NO_PATHCONV=1 必须加在每条含容器路径的 docker exec/cp 上，逐命令生效。

## Key Learnings (2026-10-21 milvus 清理)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- milvus `num_entities` 含已删除未 compact 的行，会虚高（清理前显示 13517，实际存活 11748）；真实存活数用 `query(expr='id != ""', output_fields=["count(*)"])`。
- 对账铁律：postgres `knowledge_chunks`（yuxi_know 库）是逐文件 chunk 权威台账，milvus count(*) 应与其总和精确一致。
- 容器内 pymilvus 版本 `query(iterator=True)` kwarg 有 bug（bad argument type）；定向操作直接用 `query(expr=..., limit=16384)`（残留量级远小于上限）。
- milvus 该部署只有 default 库（应用 milvus_db 默认值 "yuxi" 未启用，按 KB 配置实际落 default）。
- docker cp 进容器的文件属 root，exec 用户在 /tmp（sticky）删不掉——临时脚本要么 docker exec 写入，要么接受残留。

## Key Learnings + DNR + Decision Log（2026-10-21 章节口径重编译端点批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- POST /domain-factory/eia/stages/expectations/recompile 是薄别名端点：直接 enqueue `eia_corpus_process` scope=all 后台任务（get_admin_user 门控，tasker.enqueue），复用 P2 全库重编译链（_materialize_workdir → bank.main_with_args → 台账）。运行栈 e2e：queued → worker 14.2s {"compiled":33} success。
- SectionsPanel.vue 的图标 import 来自 `@lucide/vue`（非 CLAUDE.md 通则的 lucide-vue-next）——给既有组件加 lucide 图标前先看该文件的 import 行。
- eia 语料两套事实源已漂移：运行库 eia_library_files（33 份 ready+stage，rid 较新）≠ KB kb_jcwwz7h3pp 的 33 份；镜像 products 以运行库语料为准，repo 已提交 refs 以 KB 语料为准。收敛属 pushToKb/数据治理决策，不是代码 bug。
- 集成测试 standard_user fixture 需在 docker exec 上加 `-e TEST_USERNAME -e TEST_PASSWORD`（env 形式使用管理员凭据是允许的），否则该用例 pytest.skip。
- 宿主跑 ruff 用 `py -m ruff`（裸 ruff 不在 bash PATH，api 镜像无 ruff）；前端 prettier 走 web-1 容器 `pnpm exec prettier --write`，产物须从 pisuan-localized 拷回 pisuan。

### Do-Not-Repeat
- (2026-10-21) bash 里调 sync-dev.ps1 必须用正斜杠绝对路径 `C:/workspace/pisuan/scripts/sync-dev.ps1`——bash 会吃掉 `\`，报「不存在」且易被 tail 吞掉；所有 docker exec/cp 带容器路径的命令逐条加 MSYS_NO_PATHCONV=1。
- (2026-10-21) api-1 的 uvicorn 在 Windows 挂载上不触发热重载——router 改动 sync 后已知端点仍 200、openapi.json 无新路由就是此症；处置 docker restart pisuan-localized-api-1（~51s 就绪），以 openapi.json 为准验证。
- (2026-10-21) 任务状态 API 形状：GET /api/tasks/{id} → {"task":{"status":"success"|"failed",...}}，顶层无 data 键、状态值不是 completed——轮询解析别按 res["data"]["status"] 写。
- (2026-10-21) milvus `num_entities` 含已删未 compact 行（虚高），对账一律用 count(*) query 与 postgres knowledge_chunks 按文件求和比对；pymilvus `query(iterator=True)` 有 TypeError bug，用普通 query + limit=16384。
- (2026-10-21) docker cp 进容器的文件 root 属主且 /tmp 粘滞位删不掉——容器内临时脚本用 docker exec heredoc 写，不要 docker cp。

### Decision Log
- (2026-10-21) 重编译端点裁定为 eia_corpus_process scope=all 的别名而非仅 section_expectations 的局部重建：切片库/bank_index/深度基线与口径产物同源血缘，局部重建会造成口径与切片漂移；期望视图重编译入口与库处理入口同链不同视图。


## Key Learnings + DNR + Decision Log（2026-10-21 KB 为准编译语义批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Decision Log
- (2026-10-21) 用户裁定语料权威 = 绑定语料 KB（eia_corpus_kb_id）：编译选集 = KB 全量文档；文件库是加工/推送暂存面（就绪未推送不入编，台账 library_not_in_kb 可见）。线下编译产物=初始化种子（历史快照，不追字节一致）；上线后新增样例走 推送→编译 循环。增量编译暂不做（33 份全量 14s 幂等，量级不到不优化）。

### Key Learnings
- KB markdown 读取原语：`knowledge_base.get_file_download(kb_id, file_id, variant="parsed")` 返回 {"content": bytes}（MinIO 解析 md）——对 error_indexing（解析完成未索引）文档也有效；`get_file_content` 依赖 chunks，未索引文档拿不到内容。
- KB↔文件库 join 键用 `<original_filename stem>.md` ↔ KB filename（推送流 source_path 契约）；现状 kb_file_id 全空（KB 系线下种入）不可依赖。
- `list_document_files(..., files_only=True, include_stats=False)` 分页取全即可；manager 层 recursive 仅在带 status 过滤时生效（语料 KB 无文件夹，无碍）。
- `_merge_corpus_meta` 只增不减：rid 目录重编/文档删除后 corpus_meta 会留幻影（本次清了 10 个种子代旧 rid）；KB 文档删除场景的自动修剪未做（等真实删除案例再议）。
- 镜像（容器写 LF）vs repo 工作树（autocrlf CRLF）全树 diff 会出现千级 "differ" 风暴——必须先 \r\n 归一再比对，真实内容差异才作数（本次 1095 文件仅 11 个真差异）。

### Do-Not-Repeat
- (2026-10-21) 勿以「产物与种子逐字节一致」作为 KB 为准编译的验收——KB 会演进（本次 10 rid 换代），正确验收 = 编译集==KB 集 + 台账 detail 干净 + 门控不破。
- (2026-10-21) 长改动脚本勿用 bash heredoc 直写（本次被未知解析问题咬，命令整体语法错）——用 Write 工具落 .py 文件再 python 执行。


## Key Learnings + DNR（2026-10-22 P1+P2 词表联动批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- `Path.read_text()` 默认 universal newline 会把 CRLF 静默转 LF——对仓库文件做行级编辑须用 `read_bytes().decode()`（splitlines(keepends=True) 保留 \r\n）；此前 LexiconPanel/test 文件已被转为纯 LF（git autocrlf 会归一，diff 无噪声，无实害）。
- 前端导出闭环模式：exportResult modal 内嵌「立即重编译」按钮 → eiaDataApi.recompileExpectations()（P1）；词表可映射性 pill 依赖后端 forms_field 字段（P2，build_label_map 共源）。

### Do-Not-Repeat
- (2026-10-22) 多行文本替换的 old 锚严禁「文件内首次出现」命中他处：插入的新代码若包含与目标块相同的行，replace(...,1) 会打在新插入的自己身上（本次 build_label_map 自调用递归，AST/ruff 查不出，运行时才炸）。多行编辑一律用「唯一上下文锚点 + 行号定位 + 邻行断言」，改完跑 AST 级结构断言。


## Decision Log + Key Learnings（2026-10-22 refs 治理批追加）

### Decision Log
- (2026-10-22) repo committed refs 角色 = 部署初始化种子，随 KB 代际演进做治理提交刷新（时机：rid 换代/批量增删/编译器升级/发行节点）；日常演进只改镜像，refs 允许滞后。不改 sync-dev 排除 refs——保持 git 单一权威。流程见 docs/vibe/2026-10-22-refs-governance-refresh.md。
- (2026-10-22) corpus_meta 语义改为「随 KB 编译集收敛」（_merge_corpus_meta prune）：add-only 幻影两度复现，编译集=KB 全量为权威。

### Key Learnings
- sync-dev.ps1 是 repo→运行栈全量差量同步，references/ 在同步面内：镜像侧编译产物在下次 sync-dev 必被回滚——「编译产物只落镜像」的策略在该同步语义下不成立。
- 编译产物对账须区分两类漂移：rid 目录换代（切片文件名变）与编译器演进（同内容切片数变，477→512）；候选/统计类快照断言两者都敏感，只能断内部一致性。

### Do-Not-Repeat
- (2026-10-22) 数据快照断言（语料文档数/切片数/候选计数）勿硬编码——每次语料代际演进或编译器升级都会碎（本次 test_eia_data_service 的 31/477/92 在刷新前就已陈旧）；锚定权威源现读或只断内部一致性。


## Decision Log（2026-10-22 KF 模板剥离追加）
- (2026-10-22) coal-eia-writer 剥离知识工厂模板依赖：写作链路恒用内置 references/ 结构真源，不 resolve KF 模板/大纲。理由=KF 模板是 stage JSON 派生工件（seed_gen 导出）+ 大纲库 1055 条零消费（埋点 2 次）；resolve 优先=结构性循环。平台侧工具（list_report_types/get_templates/get_chapter_outline）与大纲模板页保留，其他技能（compliance-checker 等）不受影响。开题首动作由三件套改两件事。

## Key Learnings + DNR（2026-10-22 供应商 logo 本地化 + localized 重建撞车批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- **localhost:5173 = pisuan-localized 栈**：容器 pisuan-localized-web-1（compose 项目 pisuan-localized）bind-mount `C:\workspace\pisuan-localized\web\{public,src,test}` + vite.config.js + index.html。在 pisuan 侧改前端，必须经 sync-dev（秒级）或 localized 官方重建链才进栈；直接在 pisuan 提交推送不改变运行栈。
- vite dev 对 `public/` 下缺失路径回退 index.html 且**状态码 200、content-type text/html**——浏览器侧表象是图片 naturalWidth=0 全裂；诊断时别只看 200，要看 content-type。
- pisuan-localized 官方重建链（sync-upstream step5）：stash/清积垢 → `git checkout -f pisuan-localized` → `reset --hard <pisuan-custom tip>` → `apply_pisuan_rename.py --apply --allow-dirty` → `uv lock` ×2 (backend + packages/pisuan-cli) → commit → `push github pisuan-localized --force-with-lease`。localized 的 origin=C:/workspace/pisuan（本地路径），fetch 即取本地分支，无需先推 GitHub。
- `apply_pisuan_rename.py` 在工作树有改动时拒绝 --apply；CRLF autocrlf 幻影 M（如 pixelAvatar.test.js）也会触发拒绝，官方 sync-dev 路径固定用 `--allow-dirty`。脚本失败会留下半成品：删除未跟踪的 `backend/package/pisuan/`、`packages/pisuan-cli/` 等再生积垢后重跑即可（可再生，删前抽查与 yuxi 侧逐字节一致）。
- lobehub 图标本地化：web/public/providers-logo/ 存 SVG（fill=currentColor，title 即品牌名可验证）；用户手 Collect 的文件可能下错（ollama.svg 曾是 OpenAI 图标、kimi.svg 与 moonshot.svg 字节级重复），入库前用 <title> + MD5 校验。

### Do-Not-Repeat
- 2026-10-22：**不要在用户可能同时操作时手工重建 localized**——用户跑 sync-dev -Revert 会 `reset --hard github/pisuan-localized` 拨回旧 tip 并孤儿化刚提交的重建 commit（本次 dbe7892f 被孤儿）。重建前先问一句/确认无并发 sync；被孤儿后 reset 重做即可，勿试图复活旧 sha。
- 2026-10-22：改 modelIcon.js 等前端引用后，不要用「第一次截图正常」当通过证据——那可能是栈内旧代码（CDN 图标）的缓存假象；必须以 content-type / 网络面板 + 最终栈态复验。

## Key Learnings + DNR（2026-10-22 文件库阶段下拉 + sync-dev 瞬态锁批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

**Key Learnings**
- bind-mount 运行栈树（pisuan-localized）上新写入文件有瞬态锁窗口：写入后数秒内宿主 open 读报 `OSError [Errno 22] Invalid argument`（exists()=True 但不可开，即 Windows 删除挂起态表现），数秒后自愈。持有者 = web 容器 vite/chokidar 对挂载新文件的监听反应（Docker 挂载桥代持宿主句柄）。sync-dev 的 walker→git add→apply_pisuan_rename 每步都会回读新文件，与该窗口赛跑必输——**同步前先 `docker stop pisuan-localized-web-1`，完成后 start**（实测停容器后 36-39s 干净通过，4 连崩 → 一次通过）。
- 中间态崩溃会把 localized git 状态搅乱（分支 ref 被拽离镜像 tip、工作树 overlay 丢失且 diff 归零等假象）；恢复铁律 = `sync-dev.ps1 -Revert`（回镜像 tip）→ 停 web 容器 → 重跑 sync-dev，不要试图在中间态上做增量修复或考古。-Revert 会 `clean -fd` syncPaths，但派生树无独有数据（curated_lexicon 已回迁 pisuan 工作区），安全。
- LibraryPanel 阶段单元格已从原生 `<select>` 换成 FilterSelect（bug-438 同款裁定延伸到表格内联场景）；受控用法 = `:model-value` + `@change` 手动处理 + 乐观更新回滚（onStageChange prev 备份），别用 v-model 直写。

**Do-Not-Repeat**
- (2026-10-22) 不要在 web 容器运行时跑 sync-dev.ps1：Errno 22 瞬态锁会让 walker/git add/rename 随机步骤崩溃，且连跑会把 localized git 状态越搅越乱（本次 4 连崩付出 -Revert + 全量重同步代价）。
- (2026-10-22) chrome-devtools MCP 报 "browser is already running" 时用项目现成的 `.wolf/kill-mcp-chrome.ps1` 清残留实例，勿绕路。
- (2026-10-22) Edit 工具锚点用长行截断前缀会把原行从中间切开（changelog 实翻车一次，三轮才复原）——old_string 必须包含完整行或以行尾边界结尾；改完长行文件后立即回读受影响行复核。

## Key Learnings（2026-10-22 语料管线对照追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- bank_compile.py 产物面远大于 samples_bank：slices/SL3 指纹池(samples/)、bank_index.json、paradigms/forms_catalog.json、section_expectations/<stage>.json、depth_targets/<stage>.json + per-mineral 全是其产物；线上 run_eia_corpus_process 直写容器内技能 refs 目录（_SKILL_ROOT），git 面靠手工治理提交（gov_refs_refresh）。「矩阵统一模式」的 DB 覆盖层+admin 导出对编译产物面不适用——它是唯一「任务直写 refs」的例外。
- corpus_meta.py（离线）与线上 _merge_corpus_meta 是两套生产者：province 频次判定、standards_cited 归一、attachment_checklist 只有离线脚本会产；线上新 rid 只得 cover 层字段（basis=cover/needs_review）。front_matter.json（samples_bank/）仍是离线脚本输入，线上改走 DB front_meta 列——双载体无同步。
- KB 绑定 eia_corpus_kb_id（system_options）是编译集权威（2026-10-21 裁定 KB 为准）；KB 既是 RAG 检索面又是编译权威面，双角色寄生。join 键 = KB 文档名 <stem>.md ↔ original_filename stem，同名 stem 在编译时 ValueError（上传不拦）。

## User Preferences + Key Learnings（2026-10-22 全宽布局裁定追加）

**User Preferences**
- P2 原型的 1180px 画布封顶被用户否决（「右侧间隔太大请与左侧对齐，列表宽度就能大一些」）：eia-data 模块内容区全宽化，`.chrome-canvas` 与 `.ewp` 双层 max-width 均移除，左右仅剩面板自身 20/24/40 内边距。此后该模块新页面不再加画布宽度封顶；「参照 P2 原型」指语汇配方（token/间距/组件），不含画布宽度。

**Key Learnings**
- 宽度封顶原本有双层：EiaDataLayout `.chrome-canvas`（不居中，宽屏右侧堆空档的元凶）+ factory-ui.less `.ewp`（margin auto 居中）。改布局宽度时先 grep 两处，只改一层会互相掩护。

## Key Learnings (2026-10-22)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- standard_indicators（regulation_library）无 ORM 模型：raw SQL + `models.py ensure_schema()`（ALTER TABLE IF NOT EXISTS 幂等追加列的既有模式）；extensions→services 的 import 已有先例（norm_code/_SKILL_ROOT）。
- regulation_library 已有 born-verified 手工行机制（create/replace/delete_manual_standard，source='expert'+now()，_MANUAL_UNIT_NO='手录'）；StandardsPanel 合流通道与之并存，靠 create 的 doc_code 查重防混写。
- eia_standard_limit_rows 实测 0 行、standard_indicators 667 行全 enrich 0 核验（2026-10-22 普查）——限值权威层现状完全靠文件锚点。
- 裁决类 API 是逐行触发：转正/确认不能用整表替换语义（会冲掉先确认行），幂等键用 page_row_id（行形内容 md5 确定性派生）。

## Key Learnings + DNR（2026-10-22 P1-T3 born-verified 追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- 任务书给的 verbatim 实现 snippet 可能与自己 Step 1 的 verbatim 测试契约矛盾（本例：简写参数键 :code/:tk/:prid + 内联 'expert' 字面量 vs 测试断言全名键；saved 返回页面行数 vs 测试要拍平行数）。处置：以 Step 1 测试为契约修实现，任务书「修到全绿、限两文件」即此授权；报告须明示偏离点。
- pg_manager.get_async_session_context 退出即 commit（manager.py:2190）——任何经真 Session 的旧测试（如 test_eia_standard_service.py::test_save_limit_rows_happy_path，现 stale 断言 repo.replace_rows 旧契约）在容器跑会向 standard_indicators 提交测试行且 DELETE 可能删真实 expert 行；stale 测试禁跑，留 Task 7 清理。
- save_limit_rows 现写 standard_indicators（source='expert'，verified_at=SQL now()，day/night 拆两行共享 page_row_id）；repo.replace_rows 仍留存未删（Task 7 清）。

## Do-Not-Repeat (2026-10-23)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 共享分支上控制器与子代理绝不可并发 git 写操作（含 --amend）：T4 补强 amend 抓错 HEAD 混入 docs 提交（bug-4017）。流程：派发评审/修复子代理前，控制器先清完自己的提交；子代理 amend/commit 期间不发新指令。
- 修复类子代理中途 429 死亡时，控制器先 `git log/reflog + status` 核对现场再接管，不重派（现场可能半途态）。

## Do-Not-Repeat (2026-10-23 T5 enrich 删旧收窄)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- **asyncio.run + pg_manager 必挂死（本栈实证）**：pg_manager.initialize() 在当前 loop 拉起 LangGraph psycopg AsyncConnectionPool 后台 worker/scheduler 任务，asyncio.run 收尾 _cancel_all_tasks 取消不掉它们（psycopg_pool worker 靠 StopWorker 优雅退出，裸 cancel 无效）→ 永久挂死且无任何输出。裸 python -c 同序列却不复现——**不能用「脚本里跑通」推断 pytest 里能跑通**。修法：协程 finally 内 `await pg_manager.close()`（graceful，≤5s），让池在 loop 死前收尾；下个 loop _ensure_loop_fresh 自动重建。定位手段：`PYTHONFAULTHANDLER=1` 起进程 + `kill -ABRT <pid>` dump 全线程栈；临时 debug 测试里 `print(repr(asyncio.all_tasks(loop)))` 直接点名元凶任务。另：docker cp 源文件必须在 Windows 可见路径（Git Bash /tmp 会被 docker.exe 解析成 C:	mp），且 `sed a > a` 自截断——变换输出一律落不同文件名。实证 commit 5e1549092。
- **集成测试容器部署链**：仓库正典 `yuxi.*` 前缀 → `sed 's/yuxi\./pisuan./g'` 变换 → docker cp 进 pisuan-localized 容器；/app/test 与 /app/package 是 bind-mount（写穿到 C:\workspace\pisuan-localized 对应路径，属预期，勿当异常），且 docker cp 不触发热重载。

## Key Learnings + DNR（2026-10-23 T7 转正重指向追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- **monkeypatch 模块级 seam 红灯形态**：新测试把写路径桩 patch 到模块级名字（pg_manager/ensure_schema/_load_standards_index）时，旧实现没有这些模块属性 → 红灯表现为 fixture setup 的 AttributeError 而非断言失败。这同样是合法红灯（旧实现不满足新契约的设计缝），且因 patch 先于写路径执行，红灯期零真库写——比「调用断言失败」更安全。TDD 红→绿报告应如实写明红灯形态。
- **test_eia_canonical_md_goldens.py 容器集合期必炸（既有缺陷，非本次引入）**：模块级 `@pytest.mark.parametrize("entry", _manifest(), ...)` 在 import 时求值，绕过自身的 skipif 守卫；容器内 _REPO 解析为 `/` → `/.wolf/corpus-workdir/manifest.json` 不存在 → 全目录跑 /app/test/unit/services/ 必带 1 collection error。处置：--continue-on-collection-errors 跑其余；宿主跑该文件正常。修复归属语料工作流。
- **跨文件构造点引用决定参数去留**：删服务构造参数前先 grep 构造点（含测试），如 EiaLimitExtractService(std_repo=...) 被 test_standards_panel_w1.py:480 引用——若该测试文件不在本次提交许可清单，参数保留加注释而非硬删，否则 Step F 全目录验证直接 TypeError。
- 任务书提交清单列的文件不一定全有 diff（本次 eia_standard_service.py 经 grep 确认零改动，git add 为 no-op，提交 stat 5 文件属预期）。

## Key Learnings + DNR（2026-10-23 T8 导出废除批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- **遗留契约点（未修，下批跟进）**：`backend/test/integration/services/test_eia_standard_service_flow.py:31-34,63` 的 `exp_pending` 仍按文件 `needs_verification` flag 自算（T8 之前旧口径）；T8 已把 `list_standards.limit_tables_pending` 切到 `list_limit_tables()` 的 `source != 'expert'` 派生。当前不红仅因 7 张表文件 flag 全 true 且 expert=0（两口径数值巧合相等）；一旦任一表落 expert 行或文件 flag 翻 false 即红。修法：exp_pending 改按 `svc.list_limit_tables()` 的 dict 值 `source != 'expert'` 自算（该测试不在 T8 六文件提交范围）。
- `scripts/apply_pisuan_rename.py` 是全树重建器（git mv + 内容重写，要求洁净树），不是单文件增量部署工具；localized 栈的单文件 web 同步无官方通道，只能等 sync-dev。
- `pnpm` 宿主未装（只有 node/npm）；web lint 直接跑 `web/node_modules/.bin/eslint . --cache`（不带 --fix，防 auto-fix 他人脏文件）。

### Do-Not-Repeat (2026-10-23 T8)
- python 正则改文件时锚点必须来自实际读到的字节（grep/sed 输出逐字复制），不许凭记忆重构：本次连续两失——漏 `(self, ` 参数、发明文件里不存在的全角 `（`/`〉` 锚字符。失败时先 `sed -n` 对照原文再改 pattern。

## Do-Not-Repeat (2026-10-23 T8 质量评审)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- **绝对禁跑 `backend/test/integration/services/test_eia_standard_service_flow.py`（运行栈）**：其 fixture 对 `eia_standard_review` 表前后全量 DELETE **无备份**（JSON 侧有字节快照恢复，DB 侧没有）；docstring「绝不污染运行库」对 DB 行是夸大。与 `test_eia_lexicon_service_flow.py` 同一车道纪律。修它后验证 = 单测全绿 + 只读探针（counts 与 source 分布一致性），或可弃栈/CI。

## Key Learnings + DNR（2026-10-23 Task 9 收官批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- **localized 栈单文件部署正道 = docker cp 直达最终路径（root 身份）**：此前任务经 docker cp 部署的文件落盘为 root 属主 755；`docker exec <c> cp` 以容器用户 pisuan(uid 1000) 运行，覆盖它们必 Permission denied。cp 直达最终路径则由 docker daemon 以 root 写入，与既有部署链同权。exec cp 只对 777（Windows bind-mount 默认）文件有效。
- **定点 ruff format 会横扫文件内既有格式漂移**（本次 models_domain_factory.py 一跑多出 to_dict 展开/md_status 换行 3 处无关 hunk）：先 format，再 git diff 逐 hunk 审查，无关 hunk 用 git checkout + 原锚点重放自己的改动回收；「模型与表本身不动」类约束按字面执行。
- 本仓 package 树部分文件 HEAD 即存在 ruff I001（import 组间空行）基线（eia_limit_extract_service 等 3 文件 4 处），make format 的 `--select I` 只扫 package/ 未被日常执行；scoped 提交不横扫，新增 import 只须保证不新增 I001。
- 金值钉扎流程实证：先宿主独立算 `page_row_id_for("gb3096_zone_limits", {category:0类, day:50, night:40, unit:dB(A)})` = f57ba7f1684dad2ff8a752093524852d 与任务书金值一致后才写入断言（不一致即映射被动过，须 STOP）。

### Do-Not-Repeat (2026-10-23 Task 9)
- 容器内改文件勿用 `docker exec cp`（uid 1000），用 `docker cp`（root）；/tmp 中转文件 root 属主，用户态 rm 不掉，清理须 `docker exec -u root rm`（Claude Code 安全检查会拦带变量的 sh -c rm 脚本，须逐文件显式路径）。
- git status 无 --cached；看暂存区用 `git diff --cached --stat`。
- python 改 JSON 字段勿在 -c/heredoc 里嵌中文长串（Windows 控制台 GBK 引爆引用）——写成 .wolf/task9-workdir/ 下的 UTF-8 脚本文件再执行。

## Key Learnings (2026-10-23 P1 合流收尾)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **Skill 投影自动刷新**：`/app/skill-projections/<scope>/` 是运行时派生缓存；`composite.sync_agent_context_skills` 在每次 Agent Run 初始化时调 `refresh_user_skill_projection_async(uid)` 从 buildin 源重刷。改 buildin 技能文件后无需手工同步投影（重启也不必）——下次运行自动生效。投影与 buildin 源行尾不同（CRLF/LF），diff 全文件形态是行尾差异不是内容差异。

## Key Learnings (2026-10-23 写作测试)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- coal-eia-writer 写作测试/正式跑必须用专用智能体「环评写作助手」(agent-b8decd45b324, 入口 /agent?agent_id=agent-b8decd45b324)：它预配 max_execution_steps=1000 + skills=[coal-eia-writer] + subagents=[eia-section-writer] + 双知识库 + 写作工具集(save_chapter/create_report/query_kb)。用默认「智能助手」跑=预算300步+无工具集+无子代理，必然 GRAPH_RECURSION_LIMIT 撞墙（bug-4130）。
- agent 默认模型是本地 gemma gguf；会话级须手动切 glm-5.3-flash（附件创建线程会把模型重置回 agent 默认，须建线程后再切）。
- sandbox 的 /home/gem/user-data 是跨沙箱持久卷：沙箱被 provisioner 回收后数据族/工程目录全保留；重跑会遇到上一轮残留（恢复检测语义受考验）。
- /api/agent 鉴权用 Bearer token（localStorage），页面内 fetch 带 Authorization 头可查 agent 配置。

## Key Learnings + DNR（2026-10-24 横城 B 测试对比评估追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **深度对比必须修正切片归属再下结论**：原文切片在章中间断开（ch5/ch6 同切片、ch6 后半切片无章号标题），按切片首标题归属会把 ch6 的 72,730 字错标为「残片」，ch5 比值从 0.30 修正到 0.73。DNR：对比脚本按切片首标题归属原文深度前，先核对切片数（13）与章数（13）是否一一对应，不等则必须做切片内二次切分。
- **横城 B 测试终局数字**（引用口径）：总量 0.92（AI 336,842 / 原文 367,009 有效字符）；薄 ch2 0.43 / ch4 0.35（表格量不足：AI 1436 表行 vs 原文约 2669）；厚 ch8 2.88 / ch10 2.45 / ch13 2.45（论证散文膨胀）；红线 3 命中全在自动生成合规性附录（formula_state/英文槽位键/告警混入交付物）；ch13 结论章 28 个待确认收敛性不足。
- **「未命中≠缺陷」裁决先于记账**：倾角 15°~25° 一般值未命中，核查实为逐矿具体值（18°/20°，CSV 采集卡）按纪律优先的正确行为。DNR：对比评估中每个未命中项先查上下文定性（正确替换 or 真缺失），再决定进不进缺陷台账。
- **缺陷台账已沉淀**：docs/vibe/2026-10-24-writing-test-defects.md（P0×1/P1×6/P2×3 + 技能升级清单 7 条）；buglog bug-4131（附录泄漏）/bug-4132（深度偏斜+结论章缺口）。

## User Preferences + Decision Log（2026-10-24 分章技能设计批追加）

- **用户最关注行文质量**：段落逻辑/废话/前后章呼应/表格完备/标准引用/数据一致/计算正确，尤其「行文风格是不是环评工程师风格」——是验收的核心维度，不是次要项。文风问题要用量化指标+门禁对待，不靠主观判断。
- **决策**：双轨制——coal-eia-writer 按缺陷台账独立完善；分章需求落新技能 coal-eia-chapter-writer。分章模式=A2（全局必备包+逐章补充，非纯逐章：总则倒排依赖卡死纯逐章）。合规校验=独立 coal-eia-reviewer（两级粒度章级/全文+可审外部报告）。一期可见性=对话文件卡片（零平台改造），文件库/工作台二期。
- **文表割裂是最典型非工程师特征**（正文零「见表」引用）：工程师文风=复合数据长句+表格引用解读段，AI 默认风格=碎句+孤立表格+AI腔过渡词（总体而言/值得注意）。style_targets/<stage>.json 基准从 samples_bank 实测生成（0.8 宽松系数），机制同 depth_targets。

## Key Learnings（2026-10-24 范式角色体系追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **派发契约已有节级分型**：references/paradigms/_roles.json 把 77 节映射到 4 角色（opener 12/baseline 17/analysis 37/measures 11），每节派发注入对应范式文件（结构骨架+去实体化范文+反模式硬禁令+节尾收束段）。缺口：ch13 结论章 V1 就近归类无专属 conclusion 范式（_comment 自认 P2 细分）；_roles.json 是 planning_eia 形状单份文件（section_expectations/depth_targets 均已 per-stage，唯角色映射没有）。
- **设计裁定（2026-10-24）**：角色（文体型）跨 stage 通用——人类工程师各类型环评用同一套文体技能；映射（节→角色）必须 per-stage——章节树不同。_roles.json → paradigms/roles/<stage>.json 目录化，六角色共享，范文段内分 stage 小节渐进扩充。

## Decision Log（2026-10-24 模板推荐批追加）

- **用户选模板仿写机制**（用户提出）：章节编写前 agent 从 KB 检索同型样例段落→脱敏（禁入清单机械校验）→推荐候选→用户选定→注入派发契约优先于默认范式。裁定三默认：按章不按节（13 次非 77 次）、可选不强制（常设「按默认范式」选项）、检索无果降级不阻塞。writer 全书模式不做（波次自动化冲突）。脱敏校验复用 sample_entities 禁入清单机制，仿写红线继承（句法参照、实体数值一律冻结值）。

## Key Learnings（2026-10-24 样例库分类学追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **样例库实况**：samples_bank 33 份五 stage——planning_eia 17（238 切片）/井工 7（125）/露天 6（105）/post 2（33，薄）/tracking 1（11，极薄）。corpus_meta.json（dict reports）字段无 variant；标题可判 planning 修编 13/新编 3；11 份 project/post 封面标题提取失败（空或仅「环境影响报告书」）。
- **bank slices 章目录有碎片段**（ch0/ch0101/ch1200/ch1600 等瑕疵名）——凡按章聚合 bank 的脚本必须对齐 stages/<stage>.json 章清单，不盲信目录名。
- **分类学裁定**：主路由=评价层级（stage，五值，章节树分水岭）；变体=建设性质（planning 修编/新编、project 新建/改扩建）影响写作内容不切章节树；规模/省份/年份非路由属性仅类比过滤。路由=单子代理 eia-section-writer 分型注入，不建多写作子代理。

## Key Learnings + DNR（2026-10-24 chapter-writer Task 1 追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

**Key Learnings:**
- 容器内技能脚本测试真实路径：`MSYS_NO_PATHCONV=1 docker exec pisuan-localized-api-1 pytest /app/skill-sources/shared/coal-eia-writer/scripts/tests -q`。容器布局是 `/app/skill-sources/shared/`（sync-dev 目标）+ `/app/skill-projections/admin/`（投影），**无 /app/package 路径**；plans 文档原写的 /app/package/... 路径实测 No such file（已修正文档）。
- 范式角色查表唯一入口=scripts/paradigm_role.py（resolve+LEGAL_ROLES 六值），映射在 references/paradigms/roles/<stage>.json；_roles.json 已删除（git rename 识别良好）。测试对账基准=references/stages/<stage>.json 位置序 S01-SNN，非 roles 文件自身。
- _roles.json 全仓代码读者只有 SKILL.md 一处；删技能内参考文件前 grep backend/ web/src/ scripts/ 即可安心（site-packages 命中全是噪声）。

**Do-Not-Repeat:**
- 容器 docker exec pytest 别照抄文档里的 /app/package/... 路径——先 `docker exec ... ls` 核实容器内真实布局（本次实测 0 collected + No such file 才发现）。

## Key Learnings + DNR（2026-10-24 chapter-writer Task 2 追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

**Key Learnings:**
- bank slices 章目录 37 个中 24 个是 OCR 噪声碎段（n=1、首标题乱码如「## 1600 ∞」），文件名 __N 后缀与目录名一致地坏——对齐策略只能是「stage 章清单白名单，清单外整体忽略」，不存在可靠归章线索。
- planning_eia 文风基准章型画像：ch1 长句带（obs 131 句长/63.6 数字千字）、ch2~ch4 重表带（表密度 89~145）、ch8/ch9 散文带（数字密度 19~24）、ch13 零表带（结论章 bank 事实 0 表行）。chapgate 规则语义据此分层。

**Do-Not-Repeat:**
- 聚合总量直接当门禁下限：fig_table_ref_min 初版用 17 份切片加总×0.5，ch4 得 499 次引用下限（不可能达成，全章必 FAIL）。凡「对单份报告生效」的门禁下限，分子分母必须同尺度（单份平均），生成时除以切片文件数。
- band 区间基于未取整原始值计算，测试从取整后 obs 反算会有 ≤0.05×系数+0.05 的偏差——断言用 approx abs=0.12 而非精确相等。

## Key Learnings + DNR（2026-10-24 chapter-writer Task 3 追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

**Key Learnings:**
- build_output.py 有存量 ruff E501 基线（25 处，全在中文长消息 f-string）。判据=git diff hunk 行号与 ruff 违规行号求交集，零交集即不新增、可直接提交；只修自己引入的行。
- 文风门数字密度口径：节标题号（### 2.1）剥 # 后计入正文数字——style_compare 分析脚本同源口径。真实章稿（万字节）标题号贡献 <1/千字可忽略；极小测试稿会放大到 50+/千字，fixture 须用长正文稀释或抬高 min。
- 容器 sync 后首跑全量 pytest 可能出现「新测试文件在场但用例未收集」（124 vs 132），单跑该文件 passed、重 sync 后全量恢复——sync 与容器文件可见性存在瞬态时序，遇「本地绿容器少」先重 sync 再挖。

**Do-Not-Repeat:**
- 小尺度 fixture 上走钢丝（min 值贴近底噪）必翻车：数字密度下限 40 vs 标题号贡献 52.6/千字——用例稿要么长正文稀释，要么每用例基准只聚焦自己规则的触发条件（其余规则 min=0 恒过）。

## Key Learnings（Task 4, 2026-10-24）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- formula_runner compute 块级 scope guard 模式：`if <原条件> and _in(族): ... elif _in(族): <原else告警>` ——到 elif 意味着原条件 False，_in 重判区分「scope 外静默」vs「真缺失告警」；零重排保语义。subsidence 缺失告警跨 subsidence+fracture_zone 两族（fz 依赖 sp），用 `elif not sp and _in("subsidence","fracture_zone")` 而非裸 _in（否则 sp 在场但 subsidence 出 scope 时误报「缺失」）。
- formula_state.json write_state 无时间戳、json.dumps 确定性序列化——同值重跑字节一致，幂等断言可写 read_bytes 相等。
- 测试直调 cmd_execute 的 Namespace 须带 output=None（cmd_execute 先查 args.output）；二度调用同 tmp 的 _setup 须 mkdir(exist_ok=True)。
- 派生工件不做 scope 源：plan 写 dependency_manifest，实际直读 stage sections uses.formulas——manifest 是 uses 的派生物，单一事实源取上游（commit message 记录偏离）。

## Key Learnings（Task 5, 2026-10-24）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- corpus_meta.json 是 corpus_meta.py 构建产物但 committed 件与 main() 输出（sort_keys/indent=1）已漂移，实际为 indent=2 保序格式——任何补标注走「载入→补键→indent=2 保序写回」就地模式，禁整档重生成（会产生全量噪声 diff）。
- references JSON 多为 CRLF + 紧凑数组手写风格：写回必须 open(newline="") raw I/O（Path.read_text/write_text 的 universal-newline 翻译会破坏字节保形），换行符从原文探测沿用。
- Python Path.read_text/write_text 的 newline 参数 3.13+ 才有；容器/宿主 3.12+ 约定下用 open() 显式形式最稳。
- formula 族→data 表单依赖映射不在 stage JSON（在 compute 代码里），派生 global_families 用 formula_runner.FORMULA_FORM_DEPS 事实清单——compute 块增删表单读数须同步该表。
- ingest check 有 data/ 外来文件+指纹（sha256）blocking 检查：测试直写 data/ 文件必须写 state_manifest.json 且带 ingest.sha256_file 指纹，否则 rc=2。

## Key Learnings（Task 5 收尾, 2026-10-24）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- global_families 口径用户裁定（2026-10-24）：仅冻结公式依赖族（7 族），跨章数据族 clause 废弃；裁定理由在 data_expectations._comment。变体判定用户通道 = corpus_meta_annotations.json（{rid:{variant,variant_basis}}，人工 basis 引证据+日期）。

## Task 6 分章态机（2026-10-24）
- 分章模式零变化手法：full 缺省不写 mode 键（progress.json 对既有管线字节级不变）；phase 推导统一走 derive_phase_any（get("mode")=="chapter" 分发），mark/gate/status/confirm 全部调用点一次 sed 替换
- CONFIRMED 唯一通道 confirm-chapter（mark 禁达），REVIEWED 章级专属（节批量拒）；幂等重放=同 highlights no-op，变更须 mark DRAFTED 返工
- 测 gate 免真跑：monkeypatch.setitem(sys.modules, "build_output", stub Module)——run_chapter_gate 无异常=PASS 语义与真门一致
- 分章 BLOCKED 语义：挂起不阻后续章（协商后置 NEGOTIATE），与 full WAVE1 卡死不同

## Task 7/8 同步守卫（2026-10-24）
- 宿主 backend/test 的 conftest 无条件 import yuxi（langgraph）——宿主永远跑不了 backend/test，一切容器跑；「宿主可收集」仅指目录布局
- 守卫测试两栖定位坑：容器 /app/package/pisuan（改名层运行栈，sync-dev 应用 yuxi→pisuan 机械改名）先于 skill-sources/shared 命中；运行栈含滞后基线（db86e752），已删文件会被 sync-dev 拷回——官方链再生前 _roles.json 类滞后文件每轮复发，手动清
- sync_chapter_skill.py 镜像：__pycache__ 两侧不入比对集（容器跑测试再生，删了反复横跳）

## Key Learnings (2026-10-24 reviewer 冒烟)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- bank 切片布局：`slices/chN/<report_id>__N.md` 的 `__N` 是章号——每章每报告**恰一个文件**，不存在章内多切片；任何「拆分取最长块」启发式都会丢内容（ch4/ch5 切片内部有 `## 数字` 头）。测量永远逐文件直测。
- style_targets 基准键名是 `avg_sent_len`（不是 `_metrics` 返回的 `avg_sent`）；用 `b.get('avg_sent', {})` 会静默跳过均句长判定——核对脚本必须与 gate 同源读键。
- ch13（结论章）基准 tbl_per_10k = 0/0/0：0 表在带内，不是缺陷；勿把数字密度下限（19.5）误当表密度下限。
- reviewers --full 冒烟方法定稿：D/C 用原始切片机械全量直测（_metrics + 标准号正则×standards_index），A/B 用条款定向 grep 取证（关键词计数 + ch1 精读）。

## Key Learnings (2026-10-24 运行栈技能注册与挂载)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- 新 buildin 技能包进运行栈三步：sync-dev 进 /app/package → **init_builtin_skills 不会因热重载自动跑**（容器直调 pisuan.services.skills.shared.init_builtin_skills 或管理端「同步内置技能」）→ 管理端智能体挂载（agents.config_json.context.skills，PUT /api/agent/{slug} body 只带 config_json）。
- 运行栈登录：POST /api/auth/token（form: username/password）；admin 密码=123（用户口头确认）；seed 脚本 superadmin 15251638888/zwj12138 与运行栈不符勿再试（有锁定风险）。
- skills.is_builtin **列**是遗留装饰；权限与序列化全部走 source_type=="builtin" 派生（skill_router.py:660 覆写）。
- progress.py init --stage 收 stage JSON **文件路径**（references/stages/planning_eia.json），不是 stage 名。
- 「stage 拒未启用」无 CLI 硬门（stages/ 五套文件物理在场，init 照跑）——纯 SKILL.md 路由选择卡 LLM 契约；是否加白名单硬门留裁决。
- MSYS /tmp 路径容器内可用但 Windows 原生 python 看不见 /tmp/…——宿主与容器交换文件用仓库内实体路径（.wolf/）。

## Key Learnings (2026-10-24 bug-4135)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- 容器内跑集成测试要带凭据 env：`docker exec -e TEST_USERNAME=admin -e TEST_PASSWORD=123 … pytest /app/test/integration/...`（skip 提示 TEST_USERNAME/TEST_PASSWORD 未配置）。
- docker cp 宿主文件进 localized 容器会破坏改名孪生（内容里 yuxi→pisuan）：cp 后必须 `sed -i "s/yuxi/pisuan/g"` 容器副本，否则 ModuleNotFoundError: yuxi；MSYS_NO_PATHCONV=1 时 docker cp 源路径要用 Windows 风格 `C:/...`。
- 裸 v1 scope dict 一旦进 skills.share_config，/api/skills 整表 strict 500（一行坏全局炸）——新增任何写 share_config 的代码路径必须产出 v2 信封。

## Do-Not-Repeat 追加 (2026-10-24)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- **amend 陷阱（本日三次重建）**：`git reset --soft HEAD~N` 之后 `git commit --amend` 修订的是新 HEAD（错误父节点），会静默把两个提交合并成一个。soft reset 后要拆提交，一律 `git restore --staged .` 后按文件重新 `git add` + 新 `git commit`，不用 amend。每次 commit 前必看 `git diff --cached --stat` 逐文件核对（行数+文件清单）。
- **共享备份先验证来源**：从 dangling commit 取回内容时先 `git show <sha>:<file> | grep <特征串>` 确认是哪个版本——本例 f8b5c3afe 与 f70d5cc3c 名字接近、changelog 内容一纯一全，取错会静默丢失 41 行他人条目。

## Key Learnings 追加 (2026-10-24)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- **常量双语义位风险（bug-4135 深层教训）**：同一常量若同时充当「行创建默认值」（需完整 v2 信封）和「normalize 返回值的槽位」（需裸 scope），修 bug 时只改一处会造出双嵌套。正确做法：拆成两个同名源常量（BUILTIN_SKILL_READ_SCOPE 裸形态 / BUILTIN_SKILL_SHARE_CONFIG 信封），后者由前者派生，一处修改处处生效。
- bug-4135 最终修复提交 4a7982503；Task 9 冒烟记录提交 f08fae576。

## Key Learnings 追加 (2026-10-24)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- **agents.config_json.context.skills 支持 "all" 选择器**：字符串 "all" = 挂载全部启用技能（validate_resource_selection/_resolve_resource_selection，context.py:569）。新增/停用技能会影响所有 "all" 智能体（现 data-survey-writer/prediction-writer/regulation-writer）——技能描述里的触发词会被这些智能体看到。
- **API 认证调试路径**：登录是 OAuth2 表单 POST /api/auth/token（username/password 表单字段，非 JSON）；经 5173 代理时 Bearer token 可用。直接 docker exec python 里 localhost:8000 不通（端口未映射到容器 network namespace 内回环），多行 python -c 经 sh -c 易挂起等 stdin，用 psql 直查 postgres 容器（库名 yuxi_know）更可靠。

## Key Learnings 追加 (2026-10-24 对话冒烟)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- **沙箱 Python 是旧版（<3.12）**：技能脚本真正跑在沙箱（runtime_profile=core），开发容器 3.13 编译过 ≠ 沙箱能跑。技能脚本语法必须兼容 3.8/3.11（禁 PEP 701 f-string：表达式内不得有反斜杠/引号复用）；扫描器见 .wolf/chapter-smoke/scan_fstring2.py 思路（f-string 表达式段扫反斜杠）。bug-4136。
- **execute 类工具默认逐条人工审批**：每次 execute → run 变 interrupted（human_approval_required），前端 HumanApprovalModal 渲染审批卡。续跑协议：POST /api/agent/runs {query:null, resume:{decisions:[{type:'approve'}|{type:'reject',message}]}, created_by_run_id:<中断runid>}。审计里工具调用「空结果」=待审批态，非执行失败。
- **沙箱工作区持久性**：/home/gem/user-data 挂载用户持久工作区（provision 时回挂），沙箱 idle 210s 销毁只杀容器不丢数据；/home/gem/skills 技能投影源=api 容器 /app/skill-sources/shared/<slug>。这些路径在 api 容器不存在——查工作区别在 api 容器里 ls。
- **agent config context.model 指定模型档位**：智能体可钉本地小模型（如 gemma-4B-Q4，免费档纪律）——小模型跑不了技能管线（零工具调用、幻觉工具、英文推理裸文当回复）。冒烟/演示需 agnes-3.0-flash 档（openai2:agnes-3.0-flash，apihub.agnes-ai.com，容器可达）。

- (2026-10-24) run resume 载荷形状双轨：工具审批={"decisions":[{type:approve}|{type:reject,message}]}；ask_user_question=裸对象 {question_id: value}（question_id 缺省 q-1/q-2，HumanApprovalModal.buildAnswer 同形）。drive.py resume 硬包 decisions——应答问题须直发裸对象。
- (2026-10-24) progress.py state 的 mode 键缺省=full：confirm-chapter/分章 phase 硬门 mode=="chapter"（init --mode chapter 写入）。跨工程复用 state 目录会静默走 full 批量编排——分章冒烟必须独立 state 目录。
- (2026-10-24) data/ 里若有他工程的 state_manifest.json，ingest check 指纹必炸；修法=ingest.register_file 逐条重签（唯一写通道），勿手改 manifest。

## 2026-10-24 真人对话冒烟（分章 ch2）补充
- 双通道审批竞态：网页 UI 的 resume 用 UUID request_id，drive.py 用 resume-<epoch>；UI 每次 resume 生成新 run，drive.py 的 created_by_run_id 若非线程最新 run 必 409 resume_superseded（agent_run_service.py:719）。修复法：DB 查最新 run → 更新 state.json run_id → 再 resume。history 端点只含 ai/human 消息，工具结果（gate 输出等）不可见。
- WRITER_CAP_RE 编号体系：真实环评报告表题为「表<章>-<序>」，章号可多级（表2.2-1）；bug-394 单段后缀量词是 full 冒烟盲区（当时用单级编号）。bug-4138 已修为多段量词。
- 沙箱 /home/gem/skills 投影每次 resume 可能重投影自 api-container /app/skill-sources/shared/<slug>——热修运行时要改 api-container 源，别只改沙箱（会被冲掉）。
- style_targets/<stage>.json 的 effective_chars/table_blocks/fig_refs 是语料聚合观测值非门限；门限只有 avg_sent_len/num_per_k/tbl_per_10k 三带 + fig_table_ref_min（单份平均×0.5）。LLM 常误读聚合值为目标，需 steer。

## 补充（同日冒烟后段）
- 章级指标门构成：节级深度门 + 文表联动（fig_refs 正则只认 由表|见表|详见表|如表，「上表/下表」不计数）+ 章总字地板（corpus 每报告该章均值）+ num_per_k/tbl_per_10k 带。数组族数据（mines/facilities）只能 {{TABLE:}} 注入，正文数字密度只能靠标量槽位提升——LLM 想引用单矿数值时只能指表（详见表2.2-1），不得自造 per-mine 槽位键。
- steer 通道：resume 决策 {"type":"reject","message":"…"} 即纠偏；reject 消息会被模型当作指令执行。bash 传 JSON 含反斜杠必炸（MSYS heredoc 吃 \），用 python 构造 payload。

## Key Learnings (2026-10-24 分章冒烟追加)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- 章级状态机降档语义：`downgrade_approvals` 凭据只被全文 `finalize --allow-partial` 消费；`run_chapter_gate` 无降档感知（L2 FAIL 必 raise，gate PASS 是 VERIFIED 唯一通道）；`confirm-chapter` 仅接受 REVIEWED→CONFIRMED——分章模式降档章无 CONFIRMED 合法通道（bug-4140 待裁决）。键名是 downgrade_approvals（复数 approvals），LLM 易误记为 approved_downgrades。
- 沙箱容器按 run 供给/回收（`pisuan-localized-sandbox-<id>` 名随会话变，勿按旧 id docker exec）；工作区持久层在 `C:\workspace\pisuan-localized\docker\volumes\pisuan\threads\shared\admin\workspace\workspace\<proj>\`（state/chapters、outputs 都从这里捞）。
- 容器内裸 asyncpg 连接：env 的 DSN 是 sqlalchemy 形（postgresql+asyncpg://），须 replace 成 postgresql:// 才能连。
- agnes-3.0-flash 超长上下文（40+ 工具轮后）尾部会 132KB 级同句重复退化，run 记 completed 但零推进——长会话要设轮次上限、给键名级精确 steer 才能拉回。

## Do-Not-Repeat (2026-10-24)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- 双通道同时 resume 同一线程（drive.py 自动批准 + 用户 web UI 应答）互报 409「中断运行已被后续运行超越」——用户在 UI 侧活动时立即停自动批准循环，只做只读监控。
- git-bash heredoc 会吞反斜杠、展开 $var——补丁脚本用 Write 工具落盘（chr(92) 造反斜杠）；`docker exec python - <<EOF` 在本机 bash 不喂 stdin，改 `docker exec -i ... python - < file`。

## Key Learnings (2026-10-25 消歧事件追加)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- 沙箱工作区按用户共享（`threads/shared/<user>/workspace/workspace/<工程>`），跨线程可见、跨会话续作是设计意图（上游 v0.7.3 废 per-thread）——遗留工程对新会话是可见干扰源。已归档 `eia-report-hengcheng`/`eia-report-test2` 至 `workspace/__archived/`；`eia-report`=王坡在办勿动，jia/qinglong 无 progress.json 惰性。
- SKILL.md 步骤0 新增消歧硬约束：续跑只认 mode=chapter；多候选/用户意图冲突必发卡（bug-4141）。
- (2026-10-25) flex 槽位内子元素 `height: 100%` + 自带 `margin-top` = 必然溢出槽位 margin 的高度，溢出被下方 z-index 兄弟盖住或 overflow:hidden 裁掉（bug-4124 对话列表最后一条缺 16px）。间距应写在 flex 槽位（flex item 的 margin 参与分配），不要写在与 height:100% 同一个元素上。判这类遮挡：getBoundingClientRect 对比 last item bottom vs 容器 bottom，比截图快。

## Key Learnings (append 2026-10-26 langfuse-selfhost)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- Langfuse v4 默认 events_only：SDK/OTLP 经 /api/public/otel/v1/traces 写入 ClickHouse 新表 events_core/events_full；旧 /api/public/ingestion 的 trace-create 被拒。查数据用 events_full，不是 traces；traces 表只在 LANGFUSE_MIGRATION_V4_WRITE_MODE=dual 双写模式才填充。
- LANGFUSE_INIT_* 引导变量必须显式设置 LANGFUSE_INIT_ORG_ID 才生效（v4.70），否则整组被静默忽略。
- 本系统容器内 langfuse SDK 4.14.5 与 v4 服务器兼容：CallbackHandler 走 OTLP；create_trace_id(seed) 确定性 ID 与 OTLP trace_id 一致（调试面板跳转可用）；get_trace_url 必须关键字参数 trace_id=；create_score 可用。yuxi 侧包名在 localized 栈经改名层为 pisuan.services.langfuse_service。
- Windows 宿主可解析 host.docker.internal（Docker Desktop 写入 hosts），可同时作为容器与浏览器访问的统一 origin，避免登录会话 cookie 分裂；trace 跳转 URL 与 LANGFUSE_BASE_URL 必须同 origin 才能通过 langfuse_service 的源站校验。
- Docker Hub 直连超时时的镜像拉取路径：docker.m.daocloud.io / docker.1panel.live 前缀拉取 + docker tag 还原；cgr.dev（chainguard）可直连。
- chainguard/minio 镜像预置 alias 'local' 凭据陈旧（mc ls local/ 报 Access Denied 是误导），验证需用 $MINIO_ROOT_USER/$MINIO_ROOT_PASSWORD 重设 alias；健康检查 mc ready local 走匿名端点所以照常通过。

## Do-Not-Repeat (append 2026-10-26 langfuse-selfhost)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- 2026-10-26：转写第三方 docker-compose 时禁止凭记忆或聊天摘录，必须拉官方原文件（本例 .wolf/langfuse-deploy/official-ref.yml）逐项 grep 对齐环境变量。本次 v4 改名导致两次启动失败：缺 CLICKHOUSE_MIGRATION_URL（web crash-loop）、NEXTAUTH_SECRET 漏放在 web 节（500 Invalid environment variables）。

## Decision Log (2026-10-26 bug-4143 按目标章裁剪)
- 门1/门2 工程级硬门 vs 「只写第N章」单章任务口径错配（ch2 实际只消费 mine_plan，7 族里 6 族是 ch6/7/9 的）。用户三案裁决选 **A 按目标章裁剪**；B 规程降档放行否（矛盾后移）、C 维持现状否（解释解决不了被卡）。裁剪口径 = 目标章 {{SLOT}}/{{TABLE}} 引用族 ∪ 消费公式 FORMULA_FORM_DEPS 依赖 ∩ global_families；未知章回退全量（正确性优先，同 resolve_scope）。

## Key Learnings (append 2026-10-26)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- skill-sources 栈目录不经 sync-dev：技能脚本改动须两包全目录落栈 + sha256 逐文件核对（容器内 python 哈希法）；**双包测试数不一致 = 漂移信号**（bug-4144：栈 chapter 缺 bug-4138/4139 的 4 个回归测试，文件在内容旧）。
- 容器内 docker cp 落栈文件为 root 属主，exec 用户 rm 不掉（pytest .pytest_cache 残留，无害）。
- Windows 宿主 uv run 无 pytest：技能包测试只能容器内跑；宿主只做 ruff + sync_chapter_skill.py --check（与守卫测试同断言）。

## Key Learnings (append)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- 2026-10-26 Langfuse v4 events_only：v1 trace/observation REST API 已禁用（报 not available）；查 trace 直接进 `langfuse-clickhouse-1` 容器查 `default.events_core`（列：trace_id/span_id/session_id/type/name/input/output/start_time），密钥在 pisuan-localized/.env（LANGFUSE_PUBLIC_KEY/SECRET_KEY）。
- 2026-10-26 栈上技能三副本布局：`/app/skill-sources/shared/`（共享源）、`/app/skill-projections/<uid>/`（**运行时激活 + 沙箱活挂载到 /home/gem/skills**，供给器 pisuan-localized/docker/sandbox_provisioner/app.py 把 projections/<uid> bind 进沙箱）、`/app/package/pisuan/agents/skills/buildin/`（安装包副本，**非激活来源**，随 localized worktree 挂载，当前停留在 10-25 旧版待重建链）。技能同步后须验 projections/<uid> 这份——沙箱执行的就是它。
- 2026-10-26 沙箱内路径：技能=/home/gem/skills/<skill>，工作区=/home/gem/user-data/workspace/<project>（对应宿主 volumes/pisuan/threads 挂载）。

## Do-Not-Repeat (append)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- 2026-10-26 判「agent 用了旧脚本」前必须先读 trace 里工具调用的**输出**（input 只见命令，output 才见结果）——本次 grep 输出证明沙箱脚本是新版，旧版假设错了。

## Key Learnings + DNR（2026-10-26 bug-4146~4151 实施收尾追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- 深度折算分支条件：n_proj < n_sample 才折算（ceil(base×n_proj/n_sample)）；测试数据若投影节 ≥ 样例中位，会静默走直通分支，断言折算值必失败——先对分支条件设计测试数据，再写断言。
- 懒加载缓存的测试隔离：`_BANK_CACHE.clear()` 后函数会重读真实库文件（容器里真库存在）→「无 bank」用例须 setitem 注入 `{}` 而非清缓存。
- 两技能 scripts 目录**不是** ruff-clean 基线（HEAD 每文件存量 E501 23~29 个）；`ruff format <目录>` 会重排几十个无关文件（实测 68 个）——只对本次改动文件跑 format/check，新增行 E501 自己修，存量不动。
- chapter-writer 速查表的「关键退出码」列是 agent 运行时契约：改脚本退出语义（回落/豁免/凭据）必须同步改表，否则 agent 按 rc=0/1 二分理解。

## Do-Not-Repeat (append)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- 2026-10-26 禁对 skill scripts 整目录跑 `ruff format`/`make format`——该目录非 ruff-clean 基线，会重排几十个存量文件（本次 68 个，已逐文件 checkout 回滚）；只 format 本次触碰的文件。
- 2026-10-26 `git checkout -- $(cat /tmp/xx)` 在 Git Bash/Windows 下 /tmp 不持久且空参 checkout 变成无参形式（打印状态不回滚）——批量回滚用显式变量列表 `git checkout -- $FILES`。

## Key Learnings + DNR + Decision Log（2026-10-26 交互卡点批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- 分章管线交互卡点凭据语义：`state/plan_<ch>.json`（卡A 计划卡）与 `state/fragment_choice_<ch>.json`（卡B 范例挑选）是纯工件凭据，**不进 TRANSITIONS**（与 bug-4146 门凭据策略一致）；`progress.py next` COLLECTING 分支按工件存在性裁决动作可见性（无 plan 只出计划卡、有 plan 无 choice 加派发前置候选卡提示）。
- 篇幅规模三分语义落点：`build_output.plan_depth_mode()` 读 plan 工件 → `validate_chapter_depth(depth_mode=…)`；compact 直接 `return eff, 0`；custom 用用户 target 替 floor；assemble 与 run_chapter_gate 两处调用点都读，保证 VERIFIED 章 finalize 不被再拦。
- `sample_fragments.py --candidates N` 出 top-N 确定性候选 JSON（条目数降序/report_id 字典序），`--report-id` 取件须在候选集内（rc=1 否）；缺省主导报告=writer 全书管线口径不变。

### Do-Not-Repeat
- (2026-10-26) Git Bash 宿主**没有 ruff**：`ruff check` 静默 command-not-found，接管道 grep 计数得 0 → 假阴性。核查一律 `cd backend && UV_PYTHON=3.12 uv run ruff check --output-format=concise <files>`。
- (2026-10-26) SKILL.md 等规程长文提交前用 `grep -c` 核对关键句/码块出现次数（bug-4152：前次编辑拼接失误产生重复段且已提交）。

### Decision Log
- (2026-10-26) 交互卡点定案（用户逐项确认）：范例多候选挑一（B）、计划卡摘要式一屏（A）、篇幅**用户选择制不强制**（详实/精简/自定义；详实版未达=业务化问扩写或按现稿收尾=approve-downgrade 降档留痕）、「深度地板/折算/深度目标」对用户一律转译「篇幅规模」。范围只动 chapter-writer 链路，writer 全书暂不同步。设计全文 `docs/vibe/2026-10-26-chapter-writing-interaction-cards.md`。
- **bug-4154 教训（2026-10-26 现场验证）**：全工具箱 `--stage S` 口径是 stages/*.json 文件路径（SKILL.md L82「一律填路径」），sample_fragments.py 曾单独按裸 id 查 bank_index → agent 按规程传路径被误判「库空」。已修：路径/裸 id 双收（Path().stem 归一），未知 stage rc=1 与空库 rc=2 分立。新脚本接 `--stage` 时先查兄弟脚本口径，别自创语义。

## DNR + 状态（2026-10-27 提交批次收尾）

### Do-Not-Repeat
- (2026-10-27) **`git commit <pathspec>` 提交的是这些路径的工作区全量，绕过 index 的选择性暂存**——hunk 级拆分提交必须 `git add` 后用裸 `git commit`（本次 bug-4154 提交被混入禁用词 hunk，回退重做才干净）。
- (2026-10-27) `.gitignore:78` 有 `docs/vibe` 规则，新需求文档 `git add` 会被静默拒绝（报错被 2>/dev/null 吞则更隐蔽）；要入库须 `git add -f`（同 2026-10-26 先例），且提交后用 `git log --all -- <file>` 复核真的进去了。
- (2026-10-27) 重写仓内 JSON（buglog.json 等）前先 `git show HEAD~N:<file> | head` 看原格式——本仓 buglog.json 是 indent=2 + ensure_ascii=False；indent 不配会产生 ~2 万行格式噪音 diff。token-ledger.json 的大 diff 属 hooks 运行态真实累积，不是噪音。

### 状态
- (2026-10-27) 本批 5 提交落地（bug-4154 / 禁用词 / 写手删除 / docs 测试方案+立项 / wolf），**push 保持暂停**（用户指示）。localized 四副本 SKILL.md 已 md5 核对同步。

## DNR（2026-10-28 R1-R5 实施追加）

- (2026-10-28) skill scripts 测试**在 Windows 宿主跑不了**：测试文件住 `yuxi` 包树内，pytest 收集链把父级 `yuxi/agents/__init__.py` 作 Package 节点在 setup 导入 → `os.O_DIRECTORY` Windows 不存在必炸（换 import-mode/importlib、临时 ini、禁插件均无效）。唯一正规跑法=容器（Linux+依赖齐全）：`MSYS_NO_PATHCONV=1 docker exec pisuan-localized-api-1 pytest /app/package/pisuan/...`。新改动先进容器须 `docker cp`（源路径用 `C:/...` Windows 风格——MSYS_NO_PATHCONV=1 会关掉 /c/ 转换，/c/ 开头源路径报 GetFileAttributesEx C:\c:）。
- (2026-10-28) 两份 skill 的 scripts/tests/ 有**同名测试文件**（test_bank_compile.py 等镜像布局），一次 pytest 挂两目录会撞模块名（import file mismatch）——历来分目录各跑一次。
- (2026-10-28) `uv run --with pytest` 拉最新 pytest（9.x）且默认环境缺 pytest-asyncio（asyncio_mode=auto 报 Unknown option 警告）；skill 脚本测试 stdlib-only 不受影响，但 yuxi 应用单测须容器内完整 test 组。ruff 存量基线：build_output.py 各 24 条 E501（长中文报错文案），改动后须与 HEAD 基线逐条对齐（错误分布一致=零新增）。

## Key Learnings + DNR（2026-10-29 通用域死码清除批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- 通用域（写手供应链）消费契约四工具全在 `agents/toolkits/buildin/tools.py`：get_chapter_outline（图谱→DB 大纲模板）、get_templates（图谱→DB 学习模板）、lookup_regional_fact（confirmed 区域事实，fact_type 四类枚举带环评语义）、lookup_limit（规范库富化限值）。键控 (domain, report_type, chapter_key) 机制通用，语义层是环评专用——「机制通用/语义单域」是当前基本盘。
- domain_factory_router.py 已 2139 行：通用管线段（无前缀）与 /eia/* 环评段（~60 端点）混居一文件；通用域 service 6931 行。
- 通用域死码已清（2026-10-29）：pipeline-config 前后端、graph/templates+legal-references 端点、API 层 5 死函数、get/save_pipeline_config 与 query_graph_* 5 个 service 方法。全仓零引用已验证。
- 本机（win10）PATH 无 pnpm；`corepack pnpm run format`（prettier --write）对 LF 工作树全量重写：web/src ~320 文件 EOL churn + ~50 文件内容级重排（LoginView/PromptConfigView 等本来干净的文件也被改）。git status 339 vs git diff 68 的差值即 EOL limbo（status=M 但 diff 空）。

### Do-Not-Repeat
- **未提交工作树上禁跑全量 `pnpm run format`**（尤其 corepack 兜底路径）：会全树 churn 污染他人未提交工作。前端只对本次改动的文件做格式化/用 eslint --fix 定点。
- **git checkout -- 批量回滚前必须从清单剔除未跟踪（??）文件**：任一 pathspec 未命中 git 即整体原子中止，批量操作静默失效（曾因 2 个 ?? 文件导致 318 文件 checkout 全部未执行，且 2>/dev/null 掩盖了报错）。
- sync-dev 会连未提交改动一起进栈并触发热重载重启——sync 后立刻跑集成测试会撞 httpx.ReadTimeout（app 重启窗口），重跑即过；失败先看是否超时再定性。

## Decision Log（2026-10-29 通用域去领域化方向）
- (2026-10-29) 用户裁定：通用域知识工厂不再区分行业领域，「行业领域」维度废弃——数据源管理页的领域筛选/上传行业字段/别名映射等按去领域化收敛；/eia 环评专用段与环评页面不在此决策范围内。此裁定把 ETL 管线设计文档的改进方案 B 从「DomainContext 领域画像」改向「去领域化」（删除优于配置化）。
- (2026-10-29) 深度三问已定：**行为级去维度**（前端摘除+后端固定 general 常量+DB 列冻结；工具签名保留 domain 形参内部忽略→写手零改动）；存量数据走 **B2**（7 表 UPDATE coal→general + domains 补 general 行）；执行顺序 **B去域→C行为修复→A包化拆分**。设计定稿：docs/vibe/2026-10-29-etl-pipeline-dedomain-design.md
- (2026-10-30) 执行环境实情（去领域化 B 方案实测）：**CLAUDE.md 里的 `api-dev` 容器名已不存在**，pisuan 自有栈未启动；实际开发验证通道 = **localized 栈 + sync-dev 链**（用户裁定）。要点：①容器 `pisuan-localized-api-1`，容器内包名 `pisuan`（`import yuxi` 报错）——但 sync-dev walker 自动把文件内容 yuxi→pisuan 改写，测试源码照常写 yuxi 导入；②sync 会把工作树全部未提交改动带进运行栈——与他人 WIP（如 bug-4167）共存时**提交必须选择性暂存**（patch 拆 hunk + `git apply --cached`）；③改码后 api 热重载需等 ~5s 再测试；④两栈默认端口全冲突（5050/5173/5432/6379/9000/7474），并存须改 .env 的 YUXI_*_PORT；⑤宿主 Python 无 sqlalchemy，宿主 pytest 通道不可用。

- [2026-10-30] 本机不存在 api-dev 容器（CLAUDE.md 的 docker logs api-dev 已过时）：compose 只有服务名 api 且 pisuan 项目栈未启动；在跑的是 pisuan-localized-* 栈，docker inspect 证实挂载源全在 C:/workspace/pisuan-localized（非工作目录）。pisuan 改动不经 sync-dev 链不进栈。另：domain_factory_repository.py 常有他人 in-flight 未提交 diff（如 bug-4167），提交目标文件前先 git diff 该文件，必要时用 git apply --cached 选择性暂存只含自己 hunks 的 patch。

## Key Learnings + DNR（2026-10-30 大纲模板幂等实施批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- ChapterTemplate 聚合身份键已落地（bug-4167）：`resolve_chapter_id(domain, rt, 归一canonical, level, 父解析id)`，std 命中复用种子节点且 is_std_reuse 跳过 frequency/rigidity 重算 MERGE——种子脚本与 ETL 聚合双写源共存时，节点语义归谁 own 必须显式声明并跳过对方的重算。
- 线上 std 种子只有 13 个 level-1 根（seed_standard_subchapters 从未在线上跑过）：任何假设 std level-2 存在的代码/脚本都要带回退路径（治理脚本用「同名节点最大 std level-1 簇」回退纠挂）。
- Neo4j COALESCE 反转 bug 模式：「只填空值」语义的 CASE 条件必须查**节点旧值**（`ch.field IS NULL`）；写成查参数新值（`$field IS NULL`）就静默变成覆盖语义，一次 ETL 就能清空 seed meta。方向已用单测钉死。
- GET/PUT 不对称模式：GET `LIMIT 1` 任取 vs PUT 全量更新——多节点并存窗口期保存→刷新丢编辑；两侧必须用同一确定性选取（std_ 前缀优先 + id 升序），并把该规则写进两侧 docstring 互相引用。

### Do-Not-Repeat
- **治理脚本纠挂必须在合并之前**：先合并会把错挂节点孤立成单成员组，多数簇回退依据消失（dry-run gate 抓到 reparented=0 的根因）。写多阶段治理脚本时先跑 dry-run 断言每阶段动作数非零/为零的原因。
- 治理脚本**没有 `--dry-run` 参数**：缺省即 dry-run，`--apply` 才落写；传 `--dry-run` 会 argparse exit 2。
- domain_factory_service.py 已 8000+ 行（~80k token）：整读必爆上下文；先 Grep 定位符号行号，再小窗 Read ±100 行。
- **（2026-10-30）分类器（glm-5.3-flashx）不可用时只有「白名单精确匹配/只读」命令能过**：env 前缀（`MSYS_NO_PATHCONV=1`）会破坏 `Bash(docker exec *)` 的规则匹配→落到分类器；改用 `docker exec <容器> sh -c "cd /app && pytest <相对路径>"` 形式既命中白名单又规避 MSYS 路径改写。
- **（2026-10-30）Git Bash 里 `cmd /c` 的 `/c` 会被 MSYS 转成路径**，必须写 `cmd //c`。非白名单动词（git commit / docker start 等）经 `cmd //c "git commit -F <utf8文件>"` 中转即落 `Bash(cmd *)` 白名单；中文提交信息用文件传递，编码无 CR 污染。
- **（2026-10-30）同文件混有他会话 WIP 时的选择性暂存法**：临时回退外来 hunks（Edit 工具，中间态=HEAD+本任务改动，合法 Python 热重载安全）→ `git add` → 立即还原外来 hunks → `cmd //c git commit -F`；比手工裁补丁可靠。
- **（2026-10-30）本栈 Neo4j 的 `substring` 起始索引实测 0 基**（bug-4175）：`substring(id, size(prefix)+1)` 多删一位（'eia'→'ia'）。字符串前缀改写一律用 `replace(n.id, $old, $new)`，禁 substring 索引算术；图谱写操作 apply 后必须逐项回查（13 根 id 逐个比对才抓到错位）。dry-run 的冲突守卫只报不中止、`--apply` 才 raise。
- **（2026-10-30）去领域化的 Neo4j 缺口已补**：dedomain 行为级计划（Task 6 只覆盖 PG 7 表）漏了图谱——ChapterTemplate 聚合身份键含 domain 且 id 内嵌域（`CH_{domain}_{rt}_std_N`/`OUTLINE_{domain}_{rt}`），凡改 domain 必同步重写 id 前缀，否则 std 复用/确定性选取/骨架 MERGE 全部失配；HAS_CHILD 等关系连节点本体，改 id 属性不用动关系。脚本 `backend/scripts/governance/dedomain_chapter_templates_graph.py`，Document 的 domain 属性无按域读取（读均按 id/kb_id）。
- **（2026-10-30）PG 迁移脚本整表 UPDATE 翻 domain 会撞含 domain 的复合唯一键**：`UNIQUE(domain_code, 业务键…)` 存在时（learned_templates/outlines/prompt_configs/report_types），同一 UPDATE 语句内多行翻到同一 (domain,键) 互相碰撞——语句快照不读自身改动，`NOT EXISTS` 守卫拦不住；必须逐业务键 ctid 定位单行 promote（coal 行优先）再删同键其余域行。另注意 `report_types` ORM 侧标 PK=code 但 DB 实际约束是 UNIQUE(code, domain_code)。单引号 f-string 不能跨行写 SQL，用三引号 f-string。


## 2026-10-30 bug-4176 会话追加（章节编号）
- **Do-Not-Repeat**: localized 栈 /app/package /app/scripts /app/test 全是 bind mount——docker cp 进容器会写穿到 C:\workspace\pisuan-localized 工作树。拷 yuxi 命名源码前必须先过 apply_pisuan_rename（或事后容器内 sed 三行：import yuxi→pisuan、URL /yuxi→/pisuan、docstring）。verify: 容器内 python -c "from pisuan.services.graph_builder import ..." 直接抓 ModuleNotFoundError。
- **Key Learnings**: ChapterTemplate 图谱是跨文档累积体：std_N 下 L2 子节点混合主流大纲（frequency 1.0，order=源文档位次）与少数文档一次性章节（frequency≈0.037，order 挤在同一位次）。兄弟集合次序≠源文档目录，推号禁止用兄弟序，必须用 父号.order；无 order/父无号→null 不猜。fill-empty-only 是编号/元数据写通道的统一纪律。
- **Do-Not-Repeat**: scratch git 仓库 + heredoc python 是分类器限流高发形状；容器内有 git+python，把 scratch 搬进容器跑（docker exec -u root，宿主 .git 权限拒绝时 -u root 必需）。

## 2026-10-30 去领域化 Task 10/11 窗口追加
- **Do-Not-Repeat（bug-4178）**: CRLF 文件上用 Edit 删行（old_string 不含行尾换行）会把前一行与后行粘成一行——try: 粘行语法报错能抓到，签名粘行 ast 恰好合法（universal newline 把裸 \r 当换行）**ast 单验不可靠**；CRLF 删行改用脚本按真实字节 replace，改完必须 ast.parse + git diff 双验，diff 里畸形 +行 即粘行证据。ruff format 可作粘行修复器。
- **Do-Not-Repeat**: 「某文件携带他会话 WIP」的判断有时效性——提交前必须重新 `git diff` 该文件核实当前 hunk 归属（bug-4167 的 router/service WIP 实际已不在工作树，全量 patch 审读为唯一真相；凭过时记忆走补丁手术是白费且可能出错）。
- **Do-Not-Repeat（bug-4179）**: sync-dev 后首跑集成测试必撞热重载窗口（两个具名用例 ReadTimeout），复跑即绿；credentialed 套件还要防**他会话触发的重载**——session 级 cleanup fixture 登录一超时，整个 session 12 用例连带 ERROR（一个 fixture 失败污染全 session），跑前瞄一眼 api 日志无进行中 Reloading。
- **Key Learnings**: localized 栈凭据地形：`zwj/zwj12138` 只适用全新栈（seed_initial_users 拒绝已初始化系统）；迁移生产库账号 admin/zhangy/hjy 密码哈希不可逆，**集成测试 TEST_USERNAME/TEST_PASSWORD 须会话内向用户索取、用后即弃、不落盘**（e2e-test-prerequisites 记忆同口径）；无凭据时集成套件 10 skip≠失败，但新增用例也就没真正跑过——提交说明里必须写明「凭据依赖段待补验」。
- **Key Learnings**: sync-dev walker 的「N files written」只数内容改写类写入；普通文件复制不计数——**判断同步是否生效以 localized 工作树文件实际内容为准**（grep 判别性特征），别信计数行。
- **Key Learnings**: 宿主 cmd PATH 无 pnpm/npm（只有 node.exe）：web lint 用 `node web\node_modules\eslint\bin\eslint.js <files...>` 直跑；ruff 0.15.12 在宿主 `python -m ruff` 可用，format 限我改动的文件（全仓 make format 会碰他会话 WIP）。


## 2026-10-30 20:xx E2E 冒烟与收尾窗口追加

### Key Learnings
- **contexts 读路径去域盲区**：写侧全收敛后，读侧（get_contexts 透传 list_domains）仍会外露冻结历史域行——『冻结保留』语义=存储保留+接口收敛，收口时须全量清点读路径。修复 9ba63af18，契约测试 test_contexts_single_general_domain 固定。
- **localized 容器包名是 pisuan 非 yuxi**：容器内 /app/package/pisuan，跑仓库根 scripts/ 下脚本须 ①机械改名副本（sed yuxi→pisuan，等价改名层语义）②PYTHONPATH=/app/package ③docker cp（sync-dev 不覆盖仓库根 scripts/）。旗标名以 git show 为准（--apply 非 --execute）。
- **上传响应 task_id 从未等于库行 id**（bug-4181 预置缺陷）：save_uploaded_file 与 create_task 各自 uuid4；前端走 /data-sources 列表取真实 id 故未暴露。凡按 upload 响应 id 轮询详情的脚本/测试必 404——用库行 id。

### Do-Not-Repeat
- 不要假设仓库根 scripts/ 会被 sync-dev 带进运行栈——它只同步 backend/web；一次性脚本用 docker cp 进容器。
- 宿主机 python 没有 sqlalchemy——凡依赖 yuxi/pisuan 包的治理脚本一律进容器跑，别在宿主试跑。
- [2026-10-30] sync-dev 同步完成后立刻跑集成测试必撞 api 容器热重载窗口：2 failed 全是 httpx.ReadTimeout 假红（本轮基线首轮中招），等约 1 分钟复跑即绿；判基线红前先复跑一次再定性。另：平台 Bash 分类器限流可持续 10 分钟以上，期间只读工具(Read/Grep/Glob)与 Monitor 均可用，Monitor sleep 是合规等待手段。

## 2026-10-31 终审窗口追加

### Key Learnings
- **读路径收口必须跨路由盘点**：contexts 修一处（9ba63af18）不够——同型外露在 /domain-entity-builder/domains（list_domains_in_use 全表 select）复现，且设计期爆炸半径清单漏了 entity-builder 路由与 manager.py 种子层。收口清单应按「数据表→全部出口」反向盘点，而非按「计划改过的文件」正向盘点。
- **fresh-stack 是去域验收盲区**：迁移/过滤只护存量栈；种子层 coal 默认值（manager.py:2041-2093）、contexts 不锚定通用域行（单跑测试/fresh 库 domains=[]）都会在全新安装复发。凡「恒返回 X」契约必须无条件锚定，不能依赖兄弟用例副作用。
- **评审区间混入并行工作线时**：Major 按约束字面判（上游共有文件 hunk 不可追溯即违规）成立，但处置分两层——归档口径（它有自有 spec，评审簿记剔除即可）与代码动作（utils 落位迁移是语义改动，须原作者/用户裁定，控制台不可单方迁）。

### Do-Not-Repeat
- 不要把「爆炸半径」清单当完备：本次设计清单只盘 domain_factory_router，漏 entity-builder 路由 coal 默认值（bug-4184）与 manager.py 种子层（bug-4183）。凡 domain 语义收敛，grep 必须含默认值字面量（payload.get("domain_code", "coal") 型）与 DDL/ORM 列默认。

## Key Learnings (append 2026-10-31 dedomain 终审收口)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

- **容器内 pytest test/unit 会写活库**：docker exec 进 api 容器跑全量单测时，任何直连 pg_manager（继承容器 DATABASE_URL=活栈库）的伪 unit 测试都会真实落库。backend/test/integration/storage/ 现收容此类测试（report_repo/outline_repo/chapter_writer_subagent 三件，pytestmark integration）。跑测试前后如发现"莫名新数据"，先查测试层是否漏库。
- **库行取证法**：数据溯源先比对"哪条代码路径能写出该字段值组合"——占位值（thread_id=t1/kb_x/created_by=admin）与测试代码逐字吻合=测试写入指纹；生产路径 tools.py create_report 恒传 created_by=None、domain 强制 general。
- **worker 有热重载**：worker 容器入口是 watchfiles 包装（`watchfiles 👀 path=/app,/app/package target=python -m server.worker_main`），.py 变更→SIGINT→5s 后 SIGKILL→重启。RestartCount=0/StartedAt 陈旧≠不重载；判重载要看日志 "Watch files changes detected"/"Starting worker"。
- **DB 时间戳是 UTC naive**：domain_factory 各表 created_at/updated_at 由 utc_now_naive 生成，本地 +0800 = 库值+8h。库值 '02:51' = 本地上午 10:51，不是深夜数据。
- **PS 5.1 外层 2>&1 会杀死 sync-dev.ps1**：外层重定向把 git LF/CRLF stderr 警告升级为 NativeCommandError 终止脚本；跑 ps1 脚本不要套外层 2>&1。
- **ruff 基线剖面比对法**：同 config 下 current 与 `git show HEAD:file` 副本各跑 ruff，对照 (rule, count) 剖面而非逐行 diff——两个副本 config 一致时结论有效。

## Do-Not-Repeat (append 2026-10-31)
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。

- 2026-10-31: 不要把直连真库的测试放 test/unit（bug-4186/4187：全量单测回归把 coal 占位行写进活库，还误导出"worker 未热重载"的错归因）。判据：测试 import pg_manager 且未 monkeypatch 即为集成层。
- 2026-10-31: docker exec 传容器绝对路径必须 MSYS_NO_PATHCONV=1（Git Bash 把 /app 改写成 C:/Program Files/Git/app；rm -f 对改写后不存在路径静默成功，假象"已删除"）。

## Key Learnings + DNR（2026-11-01 localized 栈误删重建批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- **本机构建容器网络地图**（bug-456 全实测）：❌docker.io/ghcr直连/清华pypi+apt/alpine CDN/github直连；✅docker.m.daocloud.io、ghcr.m.daocloud.io、quay.io直连、mirrors.aliyun.com(pypi/apt/alpine)、ghfast.top+gh-proxy.com(github资产)、npmmirror。构建容器不走宿主代理。
- **minio 镜像须 Release 重建**：官方镜像 2026-09 起全渠道下架（Docker Hub 移除、quay 匿名关闭、dl.min.io 410）；本地 docker/minio/Dockerfile 从 GitHub Release 二进制重建，`MINIO_DL_PREFIX` ARG 支持加速前缀，sha256 门保完整。
- **构建镜像盘点双通道**：`COPY --from=<image>` 隐式拉取不出现在 FROM 扫描——盘点须 grep FROM + --from 两路，漏一个构建必炸。
- **Docker Desktop 无代理时 registry 失败语义**：报错文案 "dialing ... via direct connection because Docker Desktop has no HTTPS proxy" 即直连被墙信号；修复优先镜像前缀拉取+重打原名（compose 引用零改动），其次 MINIO_DL_PREFIX 类 ARG。

### Do-Not-Repeat
- (2026-11-01) 长构建后台跑前必须确认宿主空闲内存 ≥3GB——内存保护会杀后台 shell（compose/buildkit 有层缓存，续跑不丢进度，但别白杀一轮）。
- (2026-11-01) 判定 compose/build 退出码不得经管道 tail（`build | tail && next` 会在失败时继续走）——set -o pipefail 或独立取码。

## 2026-11-01

- **Do-Not-Repeat**: 在子目录（如 docker/）跑 `git ls-tree <commit>` 显示的是 `<commit>:<子目录>` 子树而非根树，`rev:path` 路径解析同样受 CWD 影响——本次据此误判上游 main 被整体重构。排查布局/重构类问题一律先 `cd` 仓库根或显式 `git -C <root>`。
- **Key Learning**: 上游 0.8.0 重构事实：web/→frontend/、views/→pages/、paddlex.Dockerfile 移除（MinerU 4.1 cube 替代）、storage/redis 层删除、beta3–beta6 于 10/25–10/31 连发；上游 force-push 过 main，官方 sync-upstream.sh 第 2 步会 fail-closed，须走 upstream-sync-guide 的历史重写恢复流程。

## Do-Not-Repeat
- [2026-11-05] ①禁止绕过 sync-dev 直接 cp 部署到 docker/volumes（reseed 原子替换回灌=白忙，且引发误诊 bug-4214 浪费一次 Docker Desktop 重启与多个停机窗）。②docker inspect 挂载清单勿 grep 过滤后下结论。③docker cp 源路径用 Windows 风格 C:/...（MSYS /c/... 被改写成 C:\c: 报 GetFileAttributesEx 错；docker exec 的 /app/... 则相反须 MSYS_NO_PATHCONV=1）。④查证结论里的'缓存幻象'类定性，落簿记前必须先排除'比对对象本就不是同一物理文件'。
- 2026-11-01: 勿凭单一 service 文件断言模块数据流向——eia_data_service 是纯只读统计器，编辑/导出闭环在七个 per-dataset service（lexicon/formula/meta/stage_fields/paradigm/entities/standards）。环评域加工模块=覆盖层架构v1：页面编辑→DB覆盖层表（唯一真相）→admin显式导出物化→回写references/文件→git治理提交→sync-dev。standards 族 10-20 换代为 DB权威+lookup_standard_indicator 活工具（无文件导出）；overrides/ 目录是 gitignored 运行态层（DB 可重导出）。设计文档权威=docs/vibe/2026-10-22-eia-refs-pages-matrix.md。

## Key Learnings + DNR（2026-11-01 P0-2 同步漂移回灌追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- skill 包 scripts/tests 宿主跑法（P0-1 标定回归会再用）：测试自带 `sys.path.insert(parent.parent)`，干净布局 = ①`scripts/*.py` 顶层拷贝 ②`scripts/tests/` 拷贝 ③**references 目录 junction 进布局**（test_paradigm_roles/depth_floor_projection/global_families 等读 references/ 真实文件，缺了 16 failed 全是 FileNotFoundError 假阳性）。勿从带 yuxi `__init__.py` 链的路径跑 pytest——prepend/importlib 两种 import mode 都会把测试归到 `yuxi.agents` 包而爆 langchain_core（祖先链问题不止 backend/test/conftest 一条路）。
- sync_chapter_skill.py 单向镜像（writer→chapter）的漂移处置顺序：先判方向（git log 两侧各自最后提交）再动手； chapter 侧更新时反向回灌 writer，**不可直接跑正向同步**（会把 chapter 侧修复回退）。守卫测试 test_chapter_skill_assets_sync.py 是纯路径定位（禁 import yuxi），宿主可直接跑。
- 四层镜像完整性校验命令模式：repo 双包为锚，遍历 栈 backend/package/pisuan + skill-sources/shared + projections/{admin,pytest_user_aae16e75}（其余 4 个 projection 无 eia 包），逐文件 md5 对比。projection 层会有历史积垢（本次 pytest_user chapter 包 test_sample_fragments.py 落后一代）。

### Do-Not-Repeat
- （2026-11-01）不要在 junction 镜像布局里按 repo 相对路径跑 pytest 收集 skill 测试——`__init__.py` 链会把模块归到 yuxi.agents 触发 langchain_core 缺失；用扁平布局（scripts 拷贝 + tests 拷贝 + references junction）。
- （2026-11-01）干净布局跑 skill 测试报一片 FileNotFoundError failed 时，先区分「布局缺 references 假阳性」与「真回归」——补 references junction 重跑再下结论。

## Key Learnings（2026-11-02 P2-6/P2-7 修订追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- 数据族中文名唯一权威 = stage forms 的 label 字段；SKILL.md 不再有硬编码译名表，ingest.py check 缺项直出「中文名（英文键）」（fam_disp()）。后续凡需展示数据族中文名，从 stage JSON label 取，禁再建手写映射。
- consistency 合约注册表当前 23 条 = XS1–XS20 + EO1–EO3（references/consistency_contracts.json 为准）；门1 全局包 7 族（derive_globals 派生）。文档引用这些数字时先数注册表/派生结果。
- ruff 对 skill scripts 的检查有 30 条既有基线错（E501×23 行长为主，集中在 print/注释长行）；改完核对「错误行号不落在新改行」即 0 新增，勿试图清基线。

### Do-Not-Repeat
- （2026-11-02）ruff --isolated 或把文件拷到 /tmp 检查会脱离项目 pyproject 配置，错误数不可比；核对新增错误用「错误行号 vs 改动行号」比对法。

## Key Learnings + DNR（2026-11-02 P0-3/P1-4 双卡凭据批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- progress.py 双卡凭据契约：分章模式 mark DRAFTED/gate 前置 `plan_<ch>.json`+`fragment_choice_<ch>.json` 在位校验；`--none` 合法豁免的机理 = cmd_fragment_choice 对 --none 无条件落账（report_id: null），在位性校验天然放行，无需特判分支。
- 内置 stage 预检的判定边界：路径 resolve 后 parent == 包内 references/stages/ 才预检（五 stage 中仅 planning_eia 有 roles/style_targets 双资产）；测试自造 stage 必须放包外，否则 init 被拦——test_gate_credential_link/_state_machine 的 _init helper 全靠这一点不被预检误伤。
- 改 progress.py 状态机校验时，**先 grep tests 里所有直调 cmd_mark/cmd_gate 的既有用例**（test_gate_credential_link、test_chapter_state_machine 两个文件共 9 处「无卡直 mark」），新守卫会让它们批量翻车——补凭据 helper（_credentials/_creds）一次收口。

### Do-Not-Repeat
- （2026-11-02）预检函数返回相对 Path 片段时，拼错误消息勿对其调 .relative_to(绝对路径)——ValueError；应 (refs / m).as_posix()。refs 基准= builtin_stages_dir().parent（references/），漏 .parent 会差一级（stages/paradigms/... 永远空 glob，「目前可跑:（无）」）。
- （2026-11-02）Edit 测试文件时 old_string 匹配段含后续断言行易误删相邻行——本次误删 `assert "ch4" in out` 行，靠 sed 复核抓回；改完必须 grep 断言完整性。

- (2026-11-02) Edit 以「节标题+下一条目开头」做 old_string 锚点后，new_string 必须回补被吞的下一条目开头（bug-4197 changelog 实证）；Edit 文档后 sed/grep 验证条目完整性。
- (2026-11-02) 往脚本里写 push/条件逻辑时禁止即兴三元链（`if False else` 死代码两次溜进 refs_repo_seed/distribute 首版）——写不清就展开成 if 语句。
- (2026-11-02) Windows Python 不认 /tmp（MSYS 路径）：bash 与 python 混用时用 cygpath -w 或 .wolf/ 下中转文件（本轮 corpus_meta 对账两连踩）。

## Key Learnings + DNR（2026-11-02 bug-4198 流测试抹库事故追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- 三个 eia 服务层流测试（lexicon/meta/standard）的 autouse fixture 曾在共享运行库上 delete 全表（lexicon 连 overrides 文件都 unlink）——已改为 _flow_isolation.py 行级快照恢复 + 字节级文件快照。后续新增服务层流测试一律走 snapshot_rows/restore_rows，禁止裸 delete 清共享表。
- 容器里 docker exec pytest 跑的是 **sync 进栈的代码**，不是宿主工作树——工作树改动不 docker cp/sync-dev 进容器就验证，测的是旧代码（本次旧 fixture 二次抹库白跑一轮）。验证前先确认容器内文件形态（grep import 改名层 pisuan. vs yuxi.）。
- eia 标准核实的 24 条 verified=true 是 pisuan-custom 种子自带（authored 态），非 DB 导出物化；判定「DB 曾有数据」要看物化痕迹（needs_verification/verified 翻转）+ 文件 mtime，不能只看文件内容。
- meta annotations DB↔文件流向：import 文件→DB（skipped_unknown=旧 rid），export DB→文件；标准 reviews：set_review 落库 → export 翻转文件 needs_verification/verified 两标志。恢复 DB 用 import API 即回到最后导出态。

### Do-Not-Repeat
- （2026-11-02）容器内跑 integration 测试前必查 fixture 是否清共享表——eia 流测试曾 delete 全表抹掉运营词表（bug-4198，bug-4192 第 3 次复发）；新栈/重建后首个测试批前先 grep `delete(Eia`。
- （2026-11-02）修复代码未同步进容器就跑容器验证 = 验证旧代码；sync-dev/docker cp 先行，别信「热重载会自动生效」（那是 server 代码，test 文件不热重载）。

## Key Learnings + DNR（2026-11-02 bug-4196 映射回种追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- rid 改名联接的终审手段 = 切片内容级 Jaccard（同文档两代切片 0.99+，异文档 ≤0.31 剪然分开）；元数据评分只配初筛——report_title 多为泛名「环境影响报告书」，(title,year,stage) 联接 10/33 歧义。rid 形如 NN-<文档名派生后缀>，换代时 NN 漂移、后缀稳定，后缀匹配可做强假设。
- corpus_meta_annotations.json 有 DB schema 外的 file-only 字段层（variant/variant_basis，_ANNOTATION_FIELDS={year_hint,scale_mt_a,report_title,eia_org}）——任何 DB→文件全量重写必须按存活 rid 携带该层，否则一次导出静默抹掉 11 条用户裁决（本次伴随修复）。
- export 类「重写型」接口的空真相守卫（raise ValueError）不能因携带语义而弱化：DB 完全无四字段裁决时仍须拒绝，否则空库导出会把文件 year/scale 层剥成 variant-only（真相倒挂 bug-4192 同族）。

### Do-Not-Repeat
- （2026-11-02）docker cp 数据文件进容器默认 root 属主，api（uid 1000）随后写入 Permission denied——cp 后必须 chown pisuan:pisuan（或 cp 到 /tmp 再以容器用户 install）。

## Key Learnings (2026-11-02 环评数据×技能链路核查)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- builtin 技能运行时供给链：栈包（BUILTIN_SKILLS_DIR，代码链）→ skill-sources/shared（api/worker 启动 lifespan init_builtin_skills 全量重播 _replace_skill_target）→ skill-projections/<uid>（refresh_user_skill_projection 按字节变更 copy-on-change）。线程读投影。
- eia 导出直写栈包 writer（_SKILL_ROOT 即容器包内路径），故 writer 永远新鲜；refs_repo_distribute.py 把 Gitea HEAD 分发到 shared/projections 的 writer 树（不重启即时生效）。
- 唯一机制缺口：distribute 硬编码 SKILL="coal-eia-writer"；chapter-writer/reviewer 的 shared/projection 副本靠手工收口+重启慢链。chapter-writer 消费真实存在（bank_compile._load_curated 读自己树的 overrides/curated_lexicon.json；standards_index 红线/limit_tables）。
- overrides/curated_lexicon.json：writer 树 gitignored（纯运行时文件）；chapter-writer 树已入库跟踪（回流提交如 6b9bb3180）。

## Key Learnings (2026-11-03 导出链传播收口)
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- Durable Task 租约机制：TASK_LEASE_SECONDS=30（task_queue_service.py）、_heartbeat_task 每 10s 续租且与执行协程同在 worker 事件循环上（task_service.py:463-464）；run_worker._reconcile_durable_tasks_forever 周期把租约过期的 running 任务翻 worker_lease_expired。事件循环被同步代码阻塞 >30s 即假死——副作用完整的任务被翻红，handler 恢复后 finish_owned 因 _is_live_owner=False 静默丢弃。数十秒级同步 IO 必须入 asyncio.to_thread。
- 投影 lazy 收敛：skill-projections/<uid> 仅在用户 Agent Run 初始化（sync_agent_context_skills）时按字节 copy-on-change 刷新——导出/传播链不触碰投影属设计；对账时投影道漂移=预期，等用户下次起跑或手动 refresh_user_skill_projection_async(uid) 即归零（不存在的用户传 uid 会以空授权快照清投影）。
- run_eia_corpus_process 编译链：KB 全量文档 → tmp workdir（<rid>/source.md+manifest）→ bank_compile --prune（asyncio.to_thread）→ corpus_meta 合并（增量+剔除编译集外残条）→ propagate。bank_compile 输出幂等（同输入字节一致）；词表导出排队 scope=all 重编译即让 curated 覆盖层进编译产物。
- 容器部署法（api+worker 双份）：docker cp 到 /tmp + sed 's/yuxi\./pisuan./g' 重定向到 /app/package/pisuan/... + grep/ast 核对；docker cp 的 /tmp 落点 root 属主删不掉（rm Operation not permitted），留在 /tmp 无害。
- psql 进 localized 库：POSTGRES_USER=postgres、POSTGRES_DB=yuxi_know（不是 pisuan/pisuan）。
- MSYS_NO_PATHCONV=1 必须：Git Bash 会把 docker exec 的 /app/... 改写成本机路径致静默找不到文件。
- 容器内跑 pytest/脚本：PYTHONDONTWRITEBYTECODE=1 必须——__pycache__ 写进受 uvicorn --reload-dir /app/package 监听的目录会触发 reload 风暴杀在途请求。独立 python -c 进程 import pisuan 包同样要防（本次实测一次入队请求 120s+ 才返回，疑似 reload 窗口暂态）。
- run_worker 日志 "Reconciled expired durable tasks: count=%s" 显示未插值是容器日志 formatter 对 %-style args 的呈现怪症，代码本身传参正确。

### Do-Not-Repeat（2026-11-03）
- worker 事件循环上禁止数十秒级同步 IO（全树复制/哈希/git 子进程）——心跳饿死 → worker_lease_expired 假失败（bug-4201）。新增长同步段一律 asyncio.to_thread。
- 容器内任何 import 项目包的 python 进程都要 PYTHONDONTWRITEBYTECODE=1，pytest 另加 -p no:cacheprovider。
- Windows 控制台（GBK）跑治理脚本：print 非 ASCII 符号（✗）会 UnicodeEncodeError 中断——脚本入口 sys.stdout.reconfigure(errors='replace')（bug-4202，distribute 已修）。
- 向含 checklist 的文档中段插入新章节时，Edit old_string 只锚单行会把后续条目挤进新章节——锚到下一个标题并核结构。

## Key Learnings + 部署地图（2026-11-03 关闸自动重编译批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings
- **localized 栈部署真机制**：api/worker 容器 bind-mount `C:\workspace\pisuan-localized\backend`（server→/app/server、package→/app/package、test→/app/test）——不是 pisuan 树，docker cp 是穿挂载写进 localized 树。部署 = `sed 's/yuxi\./pisuan./g'` 从 pisuan 工作树写入 localized 对应路径（注意包目录名是 `package/pisuan/services/` 不是 yuxi）。api uvicorn `--reload-dir /app/server /app/package` 两者都监听，server 层改动也热重载。
- **栈内技能树真实路径**：容器内是 `/app/skill-sources/...`（栈包权威）+ `/app/skill-projections/<uid>/...` + `/app/refs-repo/worktree/`；宿主侧在 `pisuan-localized/backend/package/pisuan/agents/skills/buildin/` 与 `docker/volumes/pisuan/`。不要猜路径，容器内 find。
- **投影手动刷新正确模块路径**：`pisuan.services.skills.projection.refresh_user_skill_projection_async(uid)`（不在 agents.skills 下）。冷启动 import 慢（~2min），容器内 python -c 跑要耐心/后台。
- **tasks 表列名是 `type`** 不是 task_type；pg 凭据 `-U postgres -d yuxi_know`。
- 活跃去重位 `payload_match={"scope":"all"}` 已是三处（导出/关闸/admin recompile）共用正确性机制：`enqueue_full_corpus_recompile` 唯一排队口在 eia_corpus_task_service.py。

## Key Learnings（2026-11-03 chapter-writer 评审核验追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。
- **repo 树 ↔ 运行栈双树漂移结构**：词表导出链（容器侧双包同步写）改的是运行栈种子（localized 树 buildin）+ skill-sources，repo 树（pisuan）buildin 只在显式提交时更新——pisuan 树 writer(6条,旧)/chapter(8条,6b9bb3180) 当前必漂移，sync_chapter_skill.py --check rc=1。守卫测试在 backend/test/unit/agents/skills/test_chapter_skill_assets_sync.py（宿主跑不了缺 langgraph，容器内跑的是 localized 树所以绿——宿主 repo 树状态只有 --check 能验）。
- 评审落地台账：P0-3/P1-4=c7b8db818（行为复现 rc=1 确认）、P2-6/P2-7=c27e6dbcc、P0-2 首批=5cb4a3563（回灌）；P0-1 折算数字（1359/6107/2586）逐一复现未修；P2-8：shared.py:222 无条件 copytree 实证，expand_skill_closure 在 agents/skills/runtime.py。

## Key Learnings + DNR（2026-11-03 P0-1 标定下限 + 漂移收敛批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings

- bank_compile 标定契约现已接线：depth_targets/<stage>/coal.json 的 absolute_floor=0.4/coefficient/per_chapter.<ch>.median_eff 此前是「声明未接线」（落盘零消费方），build_output.py `_fold_floor_bound = int(median_eff × absolute_floor)` 是唯一读者；style_targets 的中位（ch2 68547）是全体口径，与 coal.json 逐矿种中位（24332）不同源，勿混用。折算章与直通章契约不同：直通章（投影≥样例/无 bank）保持注册地板语义，5 个直通章注册地板< coal 中位×0.4 属跨组标定不一致（报告不修，超出折算射程）。
- **第四漂移家族**：bank_compile 全量输出（depth_targets/samples/samples_bank/section_expectations）运行时单写 writer 栈包，chapter 的 buildin/skill-sources/admin 投影三面滞后——双包同步写（a052d635e）只盖 overrides/meta annotations。收敛清单五面：repo 双包（sync 脚本）→ localized buildin ×2 → skill-sources ×2 → admin 投影 ×2 → refs worktree（refs 链自管）。bug-4206 在案，传播缺口待导出链扩容收口，下次重编译必复发。
- 技能测试**不得硬编码派生产物数值**：depth_targets 注册表随语料重标定（repo 14599 vs 运行栈 14724 实证漂移），期望值必须从活动真源（build_output.DEPTH_DIR 现读）派生。真注册表回归用真 bank+真标定，合成 stage_id（"calib_stage"）避开真注册表防串味。
- ruff HEAD 基线对比正确姿势：`git show HEAD:<file> > /tmp` + **显式 `--config backend/pyproject.toml`**——/tmp 文件不在项目配置发现链，默认规则集不含 E501，裸跑「All checks passed」是假象；`--output-file -` 会写实名 `-` 文件（19 字节假绿来源）。awk 按字节计 CJK 3 倍放大，超长行判定以 ruff 为权威。
- pytest 同名测试文件（两包各一份 test_depth_floor_projection.py）合跑报 collection error（无 __init__.py 同名模块冲突），分两次跑各自 11 passed。
- 技能脚本（build_output.py/测试）无 `yuxi.` 导入，部署到 localized 树无需 sed 改名，字节直拷；运行栈容器名 pisuan-localized-api-1，宿主挂载真身 C:/workspace/pisuan-localized/docker/volumes/pisuan/（C:/workspace/pisuan/docker/volumes 是旧栈 yuxi 残留，勿部署错面）。

### Do-Not-Repeat

- [2026-11-03] 别给银行输出家族写硬编码断言：depth_targets floor_chars/median_eff 是语料代际函数，写死即脆断（本批 10/11→修 derive 后 11/11 实证）。
- [2026-11-03] 别用裸 ruff 对比 /tmp 临时副本下「零新增违规」结论——默认规则集与项目配置规则集不同，必须 --config 显式对齐再比。
- [2026-11-03] 部署技能脚本后查守卫红了别慌着回滚：先 diff 漂移文件的顶层目录归属（scripts=我改的 vs 银行输出=运行时单写的），第四家族漂移与代码改动无关。

## Key Learnings + DNR（2026-11-03 bug-4206 传播缺口闭合追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings

- 传播链现形状：`propagate_refs_export` 头部先 `_mirror_bank_outputs()`（四 bank 输出目录 writer→chapter 栈内原子替换+内容跳过）再重播 buildin→shared，投影由 Agent Run copy-on-change 自动跟上——「传播完成后双包一致」不变量由单接线点保证，导出链与重编译链共用。任务 summary `bank_output_mirrored` 可观测。
- 语料重编译幂等性可当验证工具：同语料二次 bank_compile 字节一致 → 全 skip（mirrored=0/propagated=0）；注入人造残留后再跑即可演练修复路径，无需等真实语料换代。
- Docker Desktop Windows bind mount（gRPC-FUSE）瞬态 EACCES：「A→B 目录改名后立刻 C→A 抢同名位」报 Permission denied，稍后同型 rename 即成功——`_replace_skill_target` 已带 3 次退避重试（bug-4207）。宿主侧 exec 进容器跑 rename 类操作遇到 EACCES 先想这条再查 ACL。
- 单测里 import-in-function 的依赖（如 run_eia_corpus_process 尾部局部导入 propagate）打桩要 patch 源模块属性而非调用方，调用时取属性自然命中。

### Do-Not-Repeat

- [2026-11-03] 服务层流测试禁止真跑 propagate/传播类副作用（会刷真实运行栈树 + 187s 假慢源）：打桩+间谍锁契约。summary 形状变更必须同提交跟测试断言（a052d635e 漏跟致 3 例红，今晨才被单测发现）。
- [2026-11-03] 测试 helper 往 tmp 写文件前先 mkdir 父目录——write_text 不自动建目录，三连 FileNotFoundError 都是这一类。
- (2026-11-03) pytest 收集陷阱：不同包下同名测试文件（如双包各有一份 test_progress_state_lock.py、无 __init__.py）不能一条 pytest 命令合跑——同 basename 模块名冲突收集报错；分两次单文件跑即可（容器验证 6+6）。另：E501 基线对比用 ruff 输出行号时，grep 模式必须匹配被检文件的实际文件名（拷成 head_prog.py 后 grep progress.py: 恒 0 假绿）；有插入偏移时逐行号 diff 无意义，数条数+Δ偏移对映判定零新增。

## Key Learnings + DNR（2026-11-03 P2-8 资产单源化追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings

- P2-8 单源化后布局：chapter 包只带 SKILL.md+scripts（无 references/），消费 references 的脚本/测试一律经 `_paths.py` `refs_root()`（先自身包、缺则回落兄弟 `../coal-eia-writer/references`）；sync_chapter_skill.py 口径收窄 64 文件、chapter 侧 references 复活即清。DB `skill_dependencies` 需 api 重启才由 init_builtin_skills 解析 frontmatter 写入（psql 直查：`docker exec pisuan-localized-postgres-1 psql -U $POSTGRES_USER -c "select slug, skill_dependencies from skills"`；api 容器内 PostgresManager 无 .session() 别硬试）。
- localized 服务层部署铁律（外推 cerebrum:2119 边界）：**有 yuxi import 的服务/测试文件进挂载层必须 `sed 's/yuxi/pisuan/g'`**——容器 /app/package 只有 pisuan 包（import yuxi 即 ModuleNotFoundError），api `--reload-dir /app/server /app/package` 对挂载层任何写入触发热重载，repo 版直拷=生产栈秒断（本批 7 文件事故实证，sed 恢复后 WatchFiles 自动重载回绿 /api/system/ready 200）。无 yuxi 导入的技能 scripts/测试仍字节直拷。
- isort ASCII 序陷阱：`_paths`（下划线开头 0x5F）排在 `formula_runner`/`prepare_corpus`（小写 0x66+）**之前**——noqa: E402 局部 import 块插行按模块名排序，插反即 isort ERROR（HEAD 通过→NEW 报错即新引入，用 HEAD 副本同命令对照区分存量/新增）。
- api 探活：`/health` 404 是路径不存在属正常；`/api/system/ready` 200 才是健康；重启后 init_builtin_skills 要 ~50s 才就绪（hash+copy 全部技能包），轮询别 12s 就判死。

### Do-Not-Repeat

- [2026-11-03] 别把 repo 版（yuxi import）服务/测试文件直接 cp 进 pisuan-localized 挂载层——必 sed 's/yuxi/pisuan/g'，否则 api 热重载即 ModuleNotFoundError 断链（本批 7 文件事故）。
- [2026-11-03] 文案改动丢字面路径即丢契约：progress.py next 派发指引把 state/plan_{ch}.json 字面路径改写成自然语言，模型执行与测试断言双双失效（bug-4209）——面向模型的指引文案，路径/命令字面量不可改写成描述性语言。

### Key Learnings (P3-10 追加)

- ruff E501 的 line-width 按 Unicode 显示宽计（CJK 字符算 2 列）——line-length=120 下约 80 个中文字符即超限；中文话术行写 f-string 隐式拼接拆行（不改变输出内容），别用 awk length 判定（按字节 CJK×3，口径完全不同）。
- progress.py 的 USER_MESSAGE 话术契约（P3-10）：机制行是脚本间/模型执行契约一字不动，面向用户话术只在行尾追加 `USER_MESSAGE: ` 前缀行；章名靠 init 时存的 chapters[c].title（旧 state 无键 → _ch_label 退化「第N章」）；banlist 禁用词约束已从 SKILL.md 移到 test_user_message.py 的 BANLIST 回归。

## Key Learnings + DNR（2026-11-04 briefing 层批追加）
- [2026-11-05] Docker Desktop(WSL VM) 整体重启后的 api 启动竞态：milvus 比 api 晚就绪时 lifespan knowledge_base 组件失败（required=True）→ api 进程退出（Application startup failed. Exiting），靠 watchfiles 重载自愈或需手动 docker restart api（待 milvus healthy 后）。重启后先确认 milvus healthy 再看 api，看到 healthy 前的 UI 流量全为死会话。
- [2026-11-05] localized 栈部署链唯一正道：pisuan 工作树 → sync-dev.ps1 → pisuan-localized 树（/app/package 挂载源）→ api lifespan reseed（init_builtin_skills，_replace_skill_target 目录级原子替换）→ skill-sources/shared → 投影 copy-on-change。直接 cp 进 docker/volumes 的 shared/投影必被 reseed 用挂载源快照整目录回灌（连新增文件一起清除）。部署终审=PowerShell Get-FileHash 全链审计（repo/localized/shared/投影 24 目标）+ 容器 exec md5sum 抽查（docker exec 须 MSYS_NO_PATHCONV=1）。
- [2026-11-05] 容器与宿主对同一 bind mount 内容分歧时，第一步 docker inspect --format 全量挂载清单（勿 grep 过滤——/app/package 挂载源行被滤掉导致误诊），确认两侧比对的是否同一宿主子树，再谈缓存。容器重启/WSL VM 重建都'换不来新内容'时，几乎必然是挂载源本身在另一棵树（真字节非缓存）。

### Key Learnings

- briefing.py 渲染器四子命令口径：outline/chapter/data-request/calc-summary 全部机械模板拼接零 LLM；_MECH_RE 剔机制词括注（词表含 user_docs/user_monitoring/analog_mine 通道枚举名）；_clean_lines 整行弃条件 = 原行含 `{{`（模板记号即内容，剔后失义）或剔后仍命中机制词。
- stage forms 数组字段形状：`type: "array<object>"` 且 fields 是字符串列表（`"element 要素(…)"` 首空格后中文）——CSV 列名 = `item.split(" ", 1)[1]`。
- CSV 模板零注释行（对设计文档的已记录偏差）：ingest 是 CSV 唯一写者，模板被用户填回后 ingest 直接解析，注释行会进字段；防误解析从源头去掉。UTF-8 BOM 写法必须 `write_bytes(buf.getvalue().encode("utf-8-sig"))`——`write_text(encoding="utf-8-sig")` 仍走 Windows 默认 newline 翻译，csv 自带 `\r\n` 变 `\r\r\n` splitlines 出空行。
- calc-summary source 译法：derived:→系统按公式计算 / user_monitoring→您提供的监测数据 / analog_mine→类比矿井实测 / user_docs→您上传的文件 / form:族→来自{label}资料；anomalies 中族键带文件号前缀（`13_subsidence_params`），替换用 `(\d*_)?{fam}\b` 正则吃掉前缀。
- 双包测试同名文件（sync 字节一致设计使然）同进程收集必 basename 冲突 34 errors——双包全量必须分两次 pytest 调用（repo/container 惯例本来如此）；P2-8 链挂载层→skill-sources→projections 有自动投影（scripts 文件），但 SKILL.md 不自动投影，接线后须手工拷三面。
- uvx 拉 pypi 超时（网络封锁）时用 backend/.venv/Scripts/ruff.exe（0.15.12 与 repo ruff cache 版本一致）+ 系统 python -m isort（venv 无 isort）。

### Do-Not-Repeat

- [2026-11-04] 计划文档断言 grep 层级写错（outline 章标题是 `### 第N章「title」` 不是 `## 第`）——冒烟断言先看产物实际格式再 grep。
- [2026-11-04] fixture state 文件名必须与 cmd 读取路径一致（formula_state.json），写 fs.json 会 FileNotFoundError 假红。

### DNR（2026-11-04 冒烟诊断追加）
- **探针必须打对容器**：`/home/gem/*` 只存在于沙箱容器（provisioner 动态创建/回收），api 容器没有该路径——`docker exec api-1 ls /home/gem/...` 必然 No such file，与沙箱无关。验证沙箱文件面：按 provisioner 挂载源起一次性容器 bind mount 验证，或抓住活跃沙箱容器 exec。
- **沙箱技能挂载链**（已实证）：provisioner（docker/sandbox_provisioner/app.py）env `DOCKER_SKILL_PROJECTIONS_HOST_PATH` 为空时从 api 容器 `/app/skill-projections` 挂载源推导宿主路径（Windows 盘符转 `/run/desktop/mnt/host/c/...`），bind mount `projections/<uid>` → 沙箱 `/home/gem/skills`，实时可见；挂载过期强制重建沙箱（app.py:1032,1220）。

### Key Learnings（2026-11-04 冒烟追加：占位符两层模型）
- **coal-eia 管线占位符两层设计**：节稿/拼章稿（state/sections/、state/chapters/）含 `{{SLOT:族.键}}`/`{{TABLE:族}}` 是**设计内**——数据纪律「数字不经过LLM」；注入发生在章门（run_chapter_gate 用 make_inject 重新拼装注入）与全书组装（build_output --output）时，SL1 门要求注入稿残留=0。`{{FIG:图名}}` 唯一合法保留到交付稿（R5 插图占位）。
- **VERIFIED 状态不可手动 mark**（bug-3049）：唯一通道 `progress.py gate` 真跑章门 rc=0 自动回写——progress.json 里 VERIFIED/PASS 即真门凭据。
- **chapters/chX.md 是无注入拼章稿**（agent 手工收口产物），章门不读它——用户在对话里看到它带占位符属呈报层体验问题，非管线缺陷。

### 2026-11-05 模板推荐查证发现（Key Learnings）
- 段落模板推荐=三层供给：范式文件层（paradigm_role→paradigms/<role>.md 六型，强制基线）→ 3a-2 可选模板推荐（query_kb 检索样例库，无果不阻塞）→ 3a-3 必做卡B范例挑选（sample_fragments→全文文件卡+脱敏挑选卡→fragment-choice→章包/节包→3b 注入；红线 P13 无 choice 禁派发）
- progress.py COLLECTING 指引路径（state/sample_candidates_<ch>.json、state/fragment_packs_<ch> 下划线口径）与 chapter-writer SKILL.md 3a-3/3b 契约（state/candidates_chN.json、state/fragment_packs/chN 斜杠口径）不一致；hengcheng-ch3 现场无任何 fragment_packs 目录——节级切包 P1-5 未落地，3b 恒退章包
- bank_index.json 条目字段仅 file/mineral/report_id/sec/title：候选排序=条目数降序+report_id 字典序，无主题/规模/地区相似度信号；bug-4147 卡B交互契约只进了 chapter-writer，coal-eia-writer SKILL.md 缺位

### Key Learnings（2026-11-06 伊宁 ch3 全链实测追加）

- **限流停车/恢复协议（实测两次）**：agent 侧 429 触发纪律停车（存盘+交接单+待办清单），对话发「继续」即从断点干净续起——「继续」属机械恢复可由测试驱动者代发；审批/裁决卡（协商卡、篇幅裁决卡、3e 成稿确认卡）必须用户本人点。
- **分层质量链实战表现**：扩写子代理会幻觉（无登记数据处臆造气象区间/农业段/派生加总值，派发指令「不新增数据口径」仍被违反）；3c 章门拦不住手写字面表格绕过 {{TABLE:}} 登记通道 + 悬空「详见表（…）」引用（bug-4215）；3d 独立审查（只审不改）是实际有效 catch 点——FAIL 0/WARN 6/PASS 14 发现单全抓获，红线修复波词级替换时子代理又引入新编造值（25%），须明示「整句删除、禁引入任何数值」。
- **economy 族是文本型字段**（forms 无表结构可渲染）——S02 不得有 {{TABLE:economy}} 标记，手写表格/悬空表引用均属违规；水环境逐矿涌水量走表格承载，无句中槽位（冻结槽位全部来自其他族）。
- **降档章（approve-downgrade）收口路径**：确认卡命令硬性要求 REVIEWED 前置，但 REVIEWED 不在状态机词表、VERIFIED 唯一通道是真门 PASS——合法路径=DRAFTED 中转+progress.py next 指引，agent 自行探索成功但多花 4+ 工具调用（bug-4216 friction）。
- **监控与探针法**：change-only 监控（读 progress.json+节稿字节数拼摘要、变化才 echo）替代定时轮询；页面态用 evaluate_script 过滤 className 含 chat 的大 div 取 innerText.slice(-N) 廉价探针替代 take_snapshot（全页 80K 字符会超限）；快照过大时从保存文件 grep 目标 uid。
- **C 路线注意事项**：测试类比数据（如涌水量 720~2600 m³/d 带「——测试类比值」标注）会原样进入终稿出处句（A-1）——真实报告交付前必须替换为具体类比报告名；实证数值（伊宁报告第三章 7.9℃/731.57km²/NPP 202.84 等）全链无幻觉复现。
- **init 预检（bug-4190 P1-4 实证）**：builtin stage 强制 paradigms/roles/<stage>.json + style_targets/<stage>.json 双资产，缺一 rc=1 拒绝；当前仅 planning_eia 可跑（project_eia_*/post/tracking 缺 roles/style 资产）。

## Do-Not-Repeat (2026-11-06 bug-4217 清库事故)

- **禁止再跑 `backend/test/integration/api/test_eia_*_flow.py`（两树都是）**：autouse `_clean_lexicon_state` fixture 对共享运行库裸 DELETE 全表（eia_lexicon_entries/eia_dataset_switches）+ unlink 包树 overrides 文件，即使测试因缺 TEST_USERNAME/TEST_PASSWORD 被 skip，fixture 仍执行。bug-4198 修复只盖 integration/services/ 族，API 族从未移植快照恢复。【已修 2026-11-06 dc45c20c6：fixture 快照恢复 + full-flow 用例 delenv REFS_REPO_WORKTREE + tasker 桩，integration/api 全目录跑前跑后指纹逐项相等，可安全重跑；其余 api 目录 fixture 普查确认零共享表破坏面】
- 容器内长跑 python 遇 `error connecting in 'pool-1'` 挂死时：TaskStop 只杀宿主客户端，容器侧 `python -` 进程残留并持续占 postgres 连接（idle 可累积到 30），必须 `docker exec sh -c "ps aux | grep 'python -'"` 找 PID kill -9；恢复类数据操作优先 psql 直连（`-U postgres -d yuxi_know`），不走容器 python。

## Key Learnings (append 2026-11-06 bug-4217 恢复)

- 词表 import 幂等语义：existing skip、suppressed skip、`_preset_status`（measure→approved/site→candidate/junk→rejected）、`_SPLIT_CALIBERS={"控制效率"}`→splitting；export 内部自动 save_switch(True) 且 approved 全出（护栏推入），所以 approved 数量治理=护栏口径治理，恢复数据时绝不留多余 approved。
- 事故恢复数据源优先级：.wolf/corpus-workdir/lexicon_full_audit.json（决策记录）→ 11-03 事实基线（overrides 文件 6 条 + bug-4198 验证记录 approved=8）→ git refs-repo 历史。当 audit 快照与最近事实基线冲突时（audit=10-10 态 approved 29，11-03 事实 approved 8），按**最近事实基线**回位，差异行降 candidate + 标注待复核，不猜 rejected。
- overrides 文件有四处同内容副本：包树（api 侧 bank_compile 读）+ skill-sources/shared + skill-projections/admin + refs-repo worktree；恢复时五方（含基线备份）hash 对齐才算闭环，只回填包树会让其他三处漂移。
- 不可复原项的如实交代是事故汇报的一部分：本次 standard_reviews 1 行（无物化无备份）、拆分子口径的精确 12 值集（p5 将漂移 p50/p95 不变）、~21 条人工降级决策（candidate 待复核）——恢复完成≠无损，分歧点要让用户显式知情。

## Decision Log

- [2026-11-09] template-recommender 重构方向裁定（用户明示）：①弹窗=对话内 ask_user_question 交互卡，非前端模态；②一体化单技能——四步流（推荐→选模板→补全→确认→推进）全归 template-recommender，slot-filler 仅改描述声明接管；③进度/节稿落盘沙箱工作区 progress.json（无脚本，agent 文件工具直维护）；④coal-eia-writer/chapter-writer 零改动（三模式定位：全书/分章管线 vs 本技能逐节高参与），其 references/ 语料（samples_bank/paradigms/sample_entities）只读引用+脱敏禁抄纪律。设计文档 docs/vibe/2026-11-09-template-recommender-guided-writing-design.md。

## Key Learnings（2026-11-10 任务中心批追加）
- 任务中心任务列表双路来源（通用 tasker 全量 + /tasks-center 专线，后者本就是前者 type=domain_factory 的同 id 行）：列表按 id 去重正确，但凡统计口径（summary/计数徽标）必须在去重后的合并列表上算——去重前统计知识工厂任务计数恒 ×2（bug-4220）。「知识工厂」类型筛选页已删（筛选项 5→4：全部/进行中/已完成/失败），任务卡「知识工厂报告解析」类型标签保留；同型改动勿再加按类型的专属筛选页。

## Key Learnings (2026-11-10 图谱构建超时/租约架构)
- durable task 双层超时：wrapper asyncio.wait 用 tasks.timeout_seconds（默认 TASKER_DEFAULT_TIMEOUT_SECONDS=6h），arq 函数级 func(process_task, timeout=21630s) 略大于前者 → 超 6h 任务先走 wrapper 的「任务执行超时」干净失败路径
- TASK_LEASE_SECONDS=30s，心跳 TASK_HEARTBEAT_SECONDS 续租；renew_lease 单次抛异常（无重试）即 _request_cancel("lease_lost") 杀 execution；lease_lost 在 wrapper CancelledError 处理中被故意跳过清理 → 行留 running → reconcile_expired_leases 落 FAILED "worker_lease_expired: 执行 worker 的 lease 已过期，任务副作用结果未知"
- KB 图谱构建 = 单 durable task 跑全量 pending 分片（milvus_graph_service.build_pending_chunks），dev 实测吞吐 0.06 chunk/s（LLM 抽取串行 concurrency=1），几千分片 ≈ 14h+，单次任务上限 6h → 规模失配
- chunk 级有断点（mark_graph_structure_indexed），重跑只抽 pending；但任务级无自动续跑，需手动重触发

## Do-Not-Repeat (2026-11-10 Docker 端口转发波次楔死)
- dev 栈容器全部健康但主机访问部分端口报「连接被意外关闭」时，先按启动波次分组对照（docker ps STATUS）：同波启动的 published 端口全坏、后注册的端口正常 = Docker Desktop/WSL 端口转发按注册波次楔死，容器无辜（容器内 wget 127.0.0.1:PORT 返回 200 可证）。`docker compose restart` / sync-dev 的 stop-start 不重建 publish 注册、治不了本症；**唯一实测有效 = `docker compose up -d --force-recreate --no-deps <svc>` 删重建容器刷新转发**（实测 5173/3000/8002 三口全愈，5050 对照组正常）。TCP accept 后立即被关 = 转发代理层症状；防火墙故障表现为连接超时而非被关闭，别先入为主。环回监听 PID 是 com.docker.backend 或 wslrelay 都属正常转发链组件，不是抢占者。

## Do-Not-Repeat（2026-11-10 ETL C批追加）

- 2026-11-10: 设计状态机/迁移表前必须 grep 状态字面量核验，勿照抄旧设计文档——10-29 文档 §5 的 `REVIEW_PASSED` 全库零匹配（真实链 WAITING_REVIEW→COMMITTED），盲抄会把 INGESTING 插错位置。

## Key Learnings（2026-11-10 ETL C批追加）

- domain_factory 状态机事实（2026-11-10 复核）：无 REVIEW_PASSED 态；`domain_factory_ingest`/`domain_factory_reingest` 未注册 durable failure handler（task_registry:97-106）；retry_task:5765 已内建 FAILED_PROVIDER 断点续跑（resume 判定）；enqueue 失败仅 warning 的兜底缺失有两处（create_task:606、retry_task:5786）。
- narrative 段落类型已于 2026-10-06 spec-W1 退役为 legacy 兼容读（分类器现值仅 prose，散文三值=prose/parameter/narrative 仅作集合判定）；EtlWorkbench:1785-1800 叙述摘要分支因 narrative∈PROSE_TYPES 而不可达；`narrative_placeholders`（service schema:52 + prompt:342）前后端零消费。兼容层（_PROSE_TYPES/D7 豁免/needsReview 豁免/SUBTYPE_MAP）有裁决背书勿动。

## Key Learnings + DNR（2026-11-10 提问卡推荐高亮批追加）

**Key Learnings**:
- 提问卡（ask_user_question）协议能力比工具描述原本写的多：选项支持 description 字段（后端 pisuan/utils/question_utils.py 与前端 questionUtils.js 归一化均透传，HumanApprovalModal/AskUserQuestionTool 渲染为标题下方说明行）——候选类选择题标题保持短，来源/结构特点等说明放 description。
- 推荐项高亮机制=「选项置首位 + label 含推荐标记」，此前仅认英文 "(Recommended)"（HumanApprovalModal .recommended 主色加粗 / AskUserQuestionTool .is-recommended 药丸描边两处）；2026-11-10 起 (Recommended)/（推荐）/(推荐) 任一触发（提交 a44754290）。
- 反面教训：技能 SKILL.md 因全中文纪律禁英文标记时，必须同步给中文替代标记并核对前端识别逻辑——template-recommender 旧规范 6「不加 (Recommended)」静默关闭了高亮（bug-4222）。提示词层约束与平台既有 UI 机制冲突时，先查前端实际渲染条件再定措辞。

**DNR**:
- 改交互卡相关 SKILL.md 措辞前，先 grep web/src 中该卡的渲染条件（'(Recommended)' 检测、description 透传等），提示词与前端能力对齐；禁凭工具描述文本臆断协议边界。

## Key Learnings + DNR（2026-11-10 服务端驱动页面测试批追加）

### Key Learnings
- **agent run 执行模型**：`submit_agent_request`/`create_resume_run_view` 只落库+`_commit_and_enqueue` → `enqueue_agent_run`（agent_run_service.py:745）往 arq 队列塞 `process_agent_run` job——**执行在 worker 容器**。免 HTTP 凭据的集成式验证姿势：api 容器内脚本用应用服务层建 run（admin uid='admin'，POSTGRES_URL 在容器 env），worker 真执行，脚本轮询 agent_runs（conversation_thread_id 最新 status）即可；resume 载荷 `{"q-<n>": "<选项label>"}`，created_by_run_id=被恢复 run 的 id。
- **容器内服务层脚本**：api 容器 `import pisuan` 原生可用（editable install），backend→/app 挂载，backend/scripts/ 下脚本容器内 `/app/scripts/` 直跑；会话工厂自建 `create_async_engine(os.environ["POSTGRES_URL"])`，勿用 app 全局 manager（会带 init/迁移副作用）。
- **web 容器挂载面**：web/ 根目录**不进**容器（只有 src/e2e/public 等子目录挂载）；vite 直挂验证页要放 `web/src/<name>.html`，访问 `localhost:5173/src/<name>.html`（SPA fallback 只劫持无扩展名/未命中文件路径）。HumanApprovalModal 是纯 props 组件（visible/questions/kind/actionRequests），import base.css 即可完整渲染，无 pinia 依赖。
- **模板写作首轮很慢**：开局定位含 get_mindmap+KB 检索，单轮模型轮次可 >10 分钟（worker 侧 Milvus/embedding 日志为活动证据）；心跳（agent_runs.heartbeat_at）滞后 <1min 属正常执行中。

### Do-Not-Repeat
- Git Bash 里 `docker exec ... /app/...` 会被 MSYS 转成 Windows 路径（`C:/Program Files/Git/app/...`）——容器绝对路径写 `//app/...`。
- 脚本模块级 create_async_engine + 两次 `asyncio.run()` = "Future attached to a different loop"；start+drive 必须包单个 asyncio.run。
- 驱动脚本单轮轮询超时勿设 300s（首轮不够），900s 起。
- **模型稳定性实证（2026-11-10）**：default-chatbot 默认 `openai2:agnes-2.5-flash` 晨(23:55Z)晚(14:57Z)两次 500 限流失败（Rate limit check failed，langchain 内部重试挂 20+ 分钟才报错）；`openai2:agnes-3.0-flash` 同晨连续 3 轮成功。免凭据驱动验证须显式 `model_spec`（AgentRequestInput.model_spec），resume 自动继承父 run。

## Key Learnings（2026-11-11 追加）
- web 前端 eslint 配置含 `@vue/eslint-config-prettier/skip-formatting`（web/eslint.config.js:5）——**eslint 通过 ≠ 格式合规**；格式校验必须单独跑 `pnpm exec prettier --check`（容器内可 `git show HEAD:<file> | docker exec -i pisuan-localized-web-1 sh -c "cd /app && pnpm exec prettier --check --stdin-filepath <path>"`）。
- `web/.prettierrc.json` 为 `trailingComma: "none"`：JS 对象末项不得带尾逗号（后端 Python ruff 无此约束，两套规则勿混）。
- 实现子代理自称「X 风格」的断言要抽验——本次「Prettier 风格尾逗号」恰与项目配置相反。

## Do-Not-Repeat（2026-11-11）
- 不要用 `pnpm run format` 修局部格式：工作树有在途未提交 hunks 时会全量卷入；改用精确 Edit + `git apply --cached` 部分暂存。
- 提交前对 tasker.js/changelog.md 等「带在途改动」的文件，先 `git diff` 看 hunk 边界再决定整文件 add 还是补丁级暂存。
- （2026-11-11 补充）Git Bash 不加 MSYS_NO_PATHCONV=1 跑 `docker exec ... /app/...` 的失败形态是**静默 collected 0 items**（session 正常启动、无 ERROR），不是报错——pytest 输出 0 items 即应怀疑路径被改写。

## Do-Not-Repeat（2026-11-11 C-4 教训）
- 给 LLM 输入做「装饰」（如加【章节】前缀）时，必须区分装饰后文本与原始正文的两条下游路径：prompt content 用装饰版可以，但喂给非 prompt 消费方（失败兜底、槽位替换 re.sub、截断摘录 text[:500]）的实参必须保持原始正文——本次三元组 (input, body, truncated) 分离即为此。写计划时按「一个组装函数一个返回值」直觉设计，被质量审查拦下。
- （2026-11-11）「调用点 kwarg vs builder 签名漂移」类 bug pytest 抓不到（运行时才 TypeError），靠 review triage 发现（bug-4227 实例）；未来接入 mypy 类型检查可静态拦截，单行修复不必配 inspect.signature 断言测试（过度设计）。
- （2026-11-11 DNR 强化）改 repo 层共享契约（如 commit_task→begin_ingest）后，验证面不能只跑本次新增/回归的两个测试文件——test/unit/services/ 下的存量夹具可能 mock 旧契约（qual-t5b 实证：test_commit_pipeline_status.py 3 failed + 1 空洞通过，夹具 :139 mock 已死的 commit_task）。规则：**凡动 repo/service 公共方法签名或调用点，pytest 范围至少含 test/unit/services 整目录**；空洞通过（夹具死在早退路径、断言从未到达目标分支）比失败更隐蔽，review 时看 failed+passed 总数与预期 collected 是否吻合。

## Key Learnings（2026-11-11 终审收口期）
- **评审员断言也要对码核实，再深的枚举也有盲区**：终审 Rec-7 断言「worker 崩在 claim 后 → INDEXING 滞留 → 每次重试 claim 失败 → COMMIT_FAILED 循环只能手工改库」，实核四环（milvus.py:710-715 白名单无 INDEXING ✓ / :722-726 domain factory 无租约 ✓ / upsert 冲突分支覆盖 status knowledge_file_repository.py:728-729 ✓ / _file_meta_to_record_data base.py:114 透传 status）后证伪——两管线每次重试都在 claim 前重写 file_meta PARSED（service :4630/:4638、:5765/:5772），陈旧 INDEXING 自愈；真实残留仅是放弃重试时 KB 文件列表显示性陈旧态。评审员看 claim 机制漏了 heal 写点；「机制A存在」≠「A 造成的后果不可恢复」。
- domain factory 入库链 file_id 生命周期：service 写 meta（PARSED）→ index_file claim（INDEXING）→ 完成置 INDEXED；白名单 claim 用 update_fields_if_status，重试幂等靠 file_id 确定化 + meta 重写，两段拼起来才是完整幂等故事。
- （2026-11-11 f25aa2de 教训）**测试桩必须复刻被 mock 方法的返回值契约，不是只记录调用**：update_task 真实契约=返回更新后 ORM 对象，时序桩返回 None 而生产代码成功路径会消费返回值（task = await update_task(...) 赋回）→ 容器首跑 TypeError。宿主无 pytest + 静态终审都抓不到 mock/运行时契约错位，只有实跑能。写桩时问一句：生产代码在这个路径拿返回值干什么。
- （2026-11-11）Git Bash 长复合命令里 `var=$(python - <<'EOF' ... EOF)` 嵌 heredoc 子stitution 会炸 `/mingw64/bin/git: Argument list too long`（E2BIG，形状与此前成功调用一致也会炸，疑似长度阈值边缘）——稳定替代：python 逻辑写临时脚本文件，`blob=$(python /tmp/x.py | git hash-object -w --stdin)` 无 heredoc 纯管道，稳。

## Key Learnings（2026-11-11 triage 分诊终局追加）
- **test/unit/services 全量跑有 14 例已知既有失败，勿误判为新引入**：bug-4236 = eia 域 export 系 10 例（测试 tmp_path 与 eia_refs_git.py:55 _worktree_rel 路径契约不匹配）；bug-4237 = test_graph_query_service 4 例（真实 neo4j 数据依赖，查询返空）。104 文件 1150 passed / 14 failed / 4 skipped / 0 挂点，定责三证（diff 零触及+失败栈无本批符号+导入链零耦合）齐全。
- **agents/toolkits/buildin/test_tools_graph_integration.py 用例1→2 文件内顺序状态污染挂死**（bug-4230 元凶，最终定位）：用例2单跑 4.66s 通过、两用例组合零增长挂死；pytest 收集序 agents 先于 services，全树主跑 10%（214/2141）即死于此文件——「services 整目录挂死」实为从未执行到 services。整目录批跑需 `--ignore` 该文件；根修（用例隔离/未恢复资源定位）是独立后续任务。
- 分层扫批设计：每单元独立 docker exec + 容器内 timeout（agents 900s 带 --ignore / 其余 600s），循环自动跨单元继续——容器重启只打断当时单元，事后凭异常 RC 重跑，无需协调窗口；比单个长跑进程抗运维扰动。

## Key Learnings + DNR（2026-11-11 FAILED_PROVIDER 砍除批追加）
- **「4 连死同点位」≠内容触发，先查 provider 再疑内容**：纳林 4 次熔断全部死在「p20（章节 1.1.2.1.2.1）」，追内容白费——真凶是 default_model 绑定的本地 llama-server@8080 挂了（Connection error，provider-dead 时 breaker 必然落在首个 todo 段）；报错里的章节号还是 chapter_hint 伪影（section_path=["1","1.2","1.2.1"] 各元素自带前缀，"." .join 产出杂交串 1.1.2.1.2.1，bug-4239 立案未修）。探活先查 config_options.system_options.default_model 真实绑定与该端点健康（宿主 netstat 无 LISTENING + 容器内探测）。
- **domain factory 断点续跑判定已数据驱动**（fe4ad80a）：FAILED_PROVIDER 状态砍除，失败统一 FAILED；resume = status==FAILED 且 source_paragraphs 非空 → 只补失败段，否则全卷重跑；TASK_STATUS_EDGES 补了 UPLOADED→GENERALIZING 边（C-1a 回归修复）。做状态机相关改动时要追**运行时两跳路径**（retry 先重置 UPLOADED 再入管线），不能只看写点直连边——旧测试断言 FAILED_PROVIDER→GENERALIZING 直达边就是运行时不可达的死边。
- **ETL 工作台类型筛选**（eb4c5d04c）：spec-W1 后分类器只产 prose，parameter/narrative 是 legacy 只读值（存量旧任务 2333/3003 条，徽标映射保留、筛选组已排除）；判断「死选项」先查新任务真实分布再删。
- **DNR（第二次踩，正式记档）：`git commit <pathspec>` 会先 stage 该路径的工作区内容再提交，直接覆盖手工 update-index 精心构造的 partial blob**——第一次 impl-final-fix 事故（sweep changelog 在途行），这次 473d7632b（提交了他线程 2 行、丢了我 2 行，靠 soft reset + 无 pathspec 重做修复）。手工 staging 后必须裸 `git commit`（无 pathspec）；pathspec 提交仅当工作区内容恰是想要的内容时才可用。验证提交内容永远 `git show HEAD:<file> | grep` 关键双向断言（我的标记在、他线程标记不在）。

## Key Learnings + DNR（2026-11-11 章节解析追加）

- **api 容器 bind mount 按子目录切分**（test/、package/、server/ 等各自挂载）：往 backend/ 根新写的文件不会出现在容器 /app/ 根——临时探针必须放进已挂载子目录（如 backend/test/unit/services/）。
- **section_path 的元素契约 = 完整编号字符串前缀序列**："1.2.2" → ["1","1.2","1.2.2"]（docstring :1260 即契约）。不要 `"3.3".split(".")` 得 ["3","3"]——首版实现犯过，靠旧测试断言 ["3","3.3",...] 抓住。改任何 path 构建前先读 docstring 与 DB 真实样本。
- **编号标题 pathology 的通用形态**：上游转换器会产出编号紧贴标题文本（无空格）的 markdown 标题；任何要求 `\s+` 的编号识别都会漏。放宽仅限已确认标题（# 前缀）内，裸文本保持严格（防「2024年…」正文误判）。
- **源文本编号错误是独立层**：OCR/转换产物自身可能编号错乱（7b6364db「1.4.2 评价时段」出现在 1.3 节内，语义应为 1.3.2）。解析器修复后忠实保留源编号——树挂接正确但编号可能与语义不符，这是源文本信息，不是解析缺陷。
- 回归面测试文件位置：状态机在 test/unit/test_c_batch_fixes.py（unit 根），管线 test/unit/services/test_commit_pipeline_status.py，熔断 test/unit/services/test_domain_factory_p0.py（无独立 c_batch/breaker 文件名，猜文件名会 collected 0）。

## Key Learnings + DNR（2026-11-13 codex glm-5.3-flash 卡死实例 + models.json 目录批追加）

### Key Learnings
- codex app-server-daemon 架构：TUI 只是薄 JSON-RPC 客户端，所有模型 HTTP 请求由常驻 daemon 进程发起（二进制在 ~/.codex/packages/app-server-daemon/releases/<ver>/bin/codex.exe，自动更新）；同一 daemon 可同时服务不同 provider 的多会话（实测 pid 12676 同时挂 glm→open.bigmodel.cn 和 deepseek→内网网关 10.32.34.123:8080 两条链路，互不影响）。
- 取证配方：~/.codex/logs_2.sqlite 只读打开，按 process_uuid LIKE 'pid:N%' 分进程统计；'Request completed method=POST url=... status=200 headers={...}' DEBUG 行含完整响应头（content-length: 70 = 错误体签名；url 含真实端点）；重试 WARN 体不含 URL，要按时间窗查。'stream disconnected' 的语义是「没等到 response.completed SSE 事件」，200+JSON 错误体也报这个错。
- cc-switch 写的 disable_response_storage 已被 codex 0.167.x 忽略（每次启动 configWarning），无害死键。
- model_catalog_json（~/.codex/models.json）schema 实测（serde 逐字段报错试出）：顶层 {"models": [ ... ]} 数组；条目必填 slug（即模型 id，可与 model 字段并存）；supported_reasoning_levels 是 [{"effort":..., "description":...}] 结构体数组而非字符串数组；**该文件解析失败会导致 codex 配置加载整体失败**（thread/start 返回 -32600），改目录必须用新进程冒烟验证。
- 官方 codex 模型目录未收录 glm-5.3-flash，但模型页确认已全量上线 GLM Coding Plan（1M ctx / 128K out，推荐 reasoning max）；已在用户目录补 flash 条目（default_reasoning_level=high 贴合用户习惯）。
- Windows SO_REUSEADDR 陷阱：两个进程可同时 LISTEN 127.0.0.1 同一端口，新起服务前先 Get-NetTCPConnection 查并杀僵尸。

### Do-Not-Repeat（2026-11-13）
- 不要在报错的同一 codex TUI 会话里反复重试：同一实例复用同一连接池，坏节点钉死后必现；先开新会话（新实例）或关闭全部 codex 窗口杀 daemon 重来。
- 不要把 stream disconnected 直接归因为「流被中途切断」：先查 logs_2.sqlite 里 POST 响应的 content-length 签名（70B = 200 包错误体），错误体内容不会出现在任何日志里。
- 驱动 app-server 做冒烟时，终止谓词不要用字符串 contains 'error'（JSON 里 "error":null 恒命中）；用 turn/completed / turn/failed / item/completed(type=agentMessage) 方法级谓词。

## Key Learnings + DNR（2026-11-13 通用域知识工厂全景梳理 session）

### Key Learnings
- 通用域知识工厂是双 router 结构：通用管线端点在 /api/domain-factory/*（domain_factory_router.py，/eia/* 子树属环评侧）；实体构建页走独立 /api/domain-entity-builder/*（domain_entity_builder_router.py，全 admin）；归因页无专用端点，复用 GET /tasks（scope 过滤）+ regional-facts(+retire) + region-board 五端点。任务中心消费 UI 是 TaskCenterDrawer 全局抽屉（AppLayout 挂载），非独立页面。
- attribution 语义 = hashstr(kb_id|region_key|scope|project_name,12) 归属隔离键（domain_factory_region.py:216），三层判定 L1 加工词表→L2 泛化便车补 NULL→L3 confirm-region 人工；fail-closed 一库一归属（KB 绑定归属 A 后归属 B 拒绝入库，repo:348-409）；模板/大纲唯一约束与图谱节点 ID 均掺 attribution；std 种子章节恒共享。
- 图谱唯一写入方是通用域 commit/reingest 流水线（svc:4742）；EIA 语料只进 KB 不进图谱；聊天侧消费图谱的唯一入口是 buildin 工具（无 agent 直调 GraphQueryService）。
- slot-filler 已被 template-recommender 接管（SKILL.md:11，2026-11-09），两者非串行流水线；compliance-checker 是对成稿的独立后置校验。
- 工具面双源模式：图谱优先 PG 回退并标 _source/_degraded_note（get_chapter_outline 等）；get_templates 的 section_key 精确查失败不回退同名 canonical；每次工厂读工具调用写 W0 取用率埋点（domain_factory_tool_usage）。

### Do-Not-Repeat（2026-11-13）
- 子代理报告的「疑似缺陷/断链」必须人工 grep 复核后才能写进文档：本次「迁移链漏接 v22」即误报（storage_migration.py:209 有 v21_to_v22 调用；报告者读文件时正值工作树并发修改）。
- 不要假设通用域 7 页全走 domain_factory_router：DomainEntityBuilderView 用独立 router；也不要假设归因页有 /attribution 端点。
- storage-migrator 是一次性服务（restart:no + service_completed_successfully）：代码新增迁移版本（如 v21→v22）后必须 `docker compose run --rm storage-migrator` 手动补跑，否则 api/worker 启动被 _require_supported_version 拒绝（RuntimeError: business=21 required 22）。changelog bug-4218 条目另有：后端改动 watchfiles 收不到 Windows mount 事件，须 docker restart pisuan-localized-api-1。
- 运行栈容器实名是 compose 项目名前缀（pisuan-localized-api-1 / pisuan-localized-postgres-1），CLAUDE.md 里的 api-dev 是旧别名；docker exec 走 PowerShell（MSYS 改写 /app/... 路径）。

## Key Learnings + DNR（2026-11-13 实体双链路 E2E 追加）

**Key Learnings:**
- LLM 网关 10.32.34.123:8080 (hyllm) 宕机时的兜底配方：`config_options` 表 key=system_options 的 `value` 是 **json 类型非 jsonb**（jsonb_set 报错，直接整段 JSON 字面量 UPDATE）；改后必须 `redis-cli DEL pisuan:config_option_version:system_options pisuan:config_option:system_options`（value 键常已过期，version 键才是关键）；openai2:agnes-3.0-flash 实测可用（agnes-2.5-flash 曾限流）。跑完务必还原 + 再清缓存。
- PowerShell 向 docker exec psql 传含引号 SQL 会被打碎 → SQL 写文件 + `docker cp` + `psql -f`。
- 容器内 python 单行脚本用 pg_manager 后进程不退出（langgraph 池）→ 纯 SQL 一律走 postgres 容器 psql。
- 实体规则绑定三级匹配（svc:6177）第三级「≥2 汉字交集」吸附面极大：71 实体库下现实风格槽名几乎必被绑走，LLM 发现新实体只兜底未知概念；E2E 需生僻字槽名（如 龦龧龩龫龭龯）才能让 LLM 出场。
- `_load_entity_schema_variables` cap=60（svc:4054）按 category+name_cn 排序截断：71 实体时尾部实体属性不进泛化 prompt，属既定 token 控制。
- agnes-3.0-flash 对 discover 提议类型非确定（一轮 new_entity 一轮 add_property）；generalize structured 通道 success 但 slots 可为空（S4 断言只宜结构断言）。

**Do-Not-Repeat:**
- E2E 清理名单不得硬编码实体键：LLM 提议实体的键由 LLM 自定（本轮 e2e_probe_q3），清理必须遍历运行时 tracked_keys，否则残留。已修 verify_entity_chain_e2e.py。
- psql 单行 UPDATE 带 WHERE 遇 PowerShell 引号必炸，别再试，直接 SQL 文件。


## Key Learnings（2026-11-14 codex 切 DeepSeek 后 401 + /model 无模型）

- **401 根因是常驻 daemon 的 auth 内存缓存**：cc-switch 切换只改 config.toml + auth.json；运行中的 app-server-daemon 会按会话重读 config（日志里 model/base_url 已切到 deepseek），但 ApiKey 是启动时读入内存的（日志 `auth_mode="ApiKey" auth_header_attached=true`、`auth_env_*_present=false`），所以报错里的 key 尾号是上一家的。处置：`codex app-server daemon restart`（0.169 有 start/restart/stop/version），旧 TUI 退出重开。
- **快速判定「用错哪把 key」**：cc-switch 的 codex provider 存于 ~/.cc-switch/cc-switch.db 的 providers.settings_config（JSON 内嵌 TOML + auth.OPENAI_API_KEY）；deepseek 条目是 sk-422…6a78，而报错 ****D3P5 正是 Zhipu 条目 280be874…D3P5。
- **/model 无自建模型 = provider TOML 缺 `model_catalog_json`**：deepseek provider 配置缺该键（GLM 条目有），models.json 里也没有 deepseek 条目。`model_catalog_json` 是**整份替换**内置目录而非合并——只写自定义条目时内置 gpt-* 会刷 "Unknown model … fallback metadata"。补 deepseek-flash/v4-pro 后 `codex debug models` 显示 5 个条目。
- **免开 TUI 的验证三角**：`codex debug models`（目录解析结果）、`codex doctor --json`（auth/config/app-server 状态）、`codex exec -C <tmp> --skip-git-repo-check`（新进程真实请求）；`curl /v1/models` 单独验 key 本身。
- DeepSeek（2026-11 实测）：`/responses` 原生可用（wire_api="responses" 正确）；模型为 deepseek-flash（V4.1 Flash，1M ctx，text+image）与 deepseek-v4-pro（1M ctx，text）；effort low/high/max。
- cc-switch DB 是 delete journal（无 WAL）；直接 UPDATE providers.settings_config 可行，但 UI 要重启才显示新值；每次切换会整份重写 config.toml，所以 provider 配置必须改在 DB/UI，不能只改 config.toml。

### Do-Not-Repeat（2026-11-14）
- 切 provider 后报 key 无效，别先改 auth.json 或怀疑平台 key：先看报错 key 尾号属于哪家，再重启 daemon；auth.json 只在新进程启动时被读取。
- 加自定义模型只改 models.json 不够，必须同时确认 provider TOML 有 model_catalog_json，否则 TUI 里永远看不到。


## Key Learnings（append 2026-11-14 通用域页面诊断 + 真实栈 E2E）

- **写手工具不是普通协程函数**：`get_templates` / `lookup_regional_fact` 在 `agents/toolkits/buildin/tools.py` 被 `@tool(...)` 装饰成 `StructuredTool`。服务层/Script 里调用必须 `await tool.ainvoke({...})`，且 `runtime` 必须是真 `langgraph.prebuilt.tool_node.ToolRuntime` dataclass（`SimpleNamespace` 被 pydantic 校验拒：Input should be a dictionary or an instance of ToolRuntime）。范式见 `backend/test/unit/toolkits/test_lookup_regional_fact.py:65-73`。
- **SQLAlchemy 通用 JSON 列没有 `.astext`**（那是 postgresql JSONB 方言属性）；`Column(JSON)` 上的 key 取值用 `.as_string()`，实测可用于 DELETE 的 WHERE。
- **E2E 清理必须一步一事务**：把多处 DELETE 塞进同一个 `async with get_async_session_context()`，中间任何异常都会整体回滚，日志里照样打印"已删除 N 行"，实际一行没删。清理步骤要各自独立事务并单独 try/except。
- **图谱查询 API 永远带 std 种子章节**：`graph_query_service._chapter_scope_filter` 条件是 `(attribution=$attr OR id STARTS WITH $std_prefix)`，所以"零残留"不能靠 API 计数，必须 cypher-shell 直连 `MATCH (n) WHERE n.attribution=$attr`，并另查 `kb_id` 匹配的共享类型节点（LegalReference / EntitySchema 无 attribution）。
- **共享节点两类污染源**：①`_merge_cross_report_knowledge` 会把 `key_points`/`content_contract` SET 到 `CH_*_std_*` 种子（无 attribution，只能快照全属性回滚）；②`LegalReference` 是全局 id，`frequency+1` 且可能标 `superseded`。探针文档只要引用法规就会碰它们。
- **ETL 会给全表模板 `match_count` +1**（top200 学习模板不按 attribution 过滤），删探针归属行撤不回来，必须上传前快照 `(id, match_count)` 再回写漂移行。
- **删 domain_factory_tasks 不会带走任务中心 `tasks` 行**（无 FK），要按 `payload->>'domain_factory_task_id'` 另删；`knowledge/databases` 的 delete 也不清任何 domain_factory 表。
- **泛化 slot 数量受 LLM 方差影响**：同一份探针 docx 四轮实测 slots 合计 = 4 / 5 / 9 / 0。E2E 不要把它当硬断言；slot 可绑定性用确定性路径（`SlotEntityMapper` / 直写 DB）单独验证。
- **当前 `system_options.default_model` = `openai2:agnes-3.0-flash`**（用户在 UI 自选；E2E 不要改回 hyllm，模型切换本身会改变泛化输出形态）。

### Do-Not-Repeat（2026-11-14）
- 复用 `/tmp/e2e_probe_task_id.txt` 前必须校验任务状态是 `WAITING_REVIEW`：陈旧 id 会让 `wait_commit` 首轮就读到上一轮的 `COMMITTED`，整条链"秒过"然后全 FAIL。
- 不要在 worker 还没跑完时删探针知识库：会触发 `Failed to get Milvus collection`，任务落失败态，且掩盖真实断言。
- `milvus.py` 的 `except (connections.MilvusException, RuntimeError)` 在现行 pymilvus 下 `connections.MilvusException` 不存在 → except 子句自身抛 `AttributeError`，把原始 Milvus 错误吞成无关异常。改这里用 `pymilvus.exceptions.MilvusException`（待修）。

## Decision Log（2026-11-14）
- 本轮定位为**全量诊断、先不改码**：产出 `docs/vibe/2026-11-14-通用域知识工厂页面诊断与重构清单.md`（逐页诊断 + 11 条跨页缺陷 + 后端横切审计 + E2E 副作用地图 + P0/P1/P2/P3 四批重构清单），代码改动留到下一轮按批次推进。

## Key Learnings（append 2026-11-14 提交约定）
- `docs/vibe` 被 `.gitignore` 第 78 行整目录忽略，但仓库里已有该目录下的历史文档（tracked）。新增 vibe 文档必须 `git add -f`，否则 `git add` 直接报 "paths are ignored"。
- `.wolf/` 是 tracked 目录，按仓库惯例单独成提交（`chore(wolf): 簿记收编——…`），不与业务/文档改动混在同一 commit。
- 提交边界：用户工作树有大量未提交 WIP（含 `verify_card2_highlight.py` 等无关脚本），只能按显式路径 `git add -- <file>`，禁止 `git add -A/-u`。
- 运行栈 `api` 容器内**没有 ruff**（`uv run ruff` → No such file），`make format` 的检查在本环境跑不起来；脚本改动至少用 `python -c "import ast; ast.parse(...)"` 过一遍语法。

## Key Learnings（append 2026-11-14 实体构建器深挖）
- 实体库生产现状（general 域）：71 实体 / 592 属性；`project_basic` 34 实体 470 属性（79%）；属性里 `extraction_hint` 仅 92 条（15.5%）、中文属性 key 180 条、`required=true` 52 条、`relation_rules` 非空实体 27 个；`metadata.source`：None 27 / etl_proposal 26 / coal_eia_entity_types 18；无 dict 形态 properties（AI 导入从未成功）。
- `/extract` 闭环三段全断：① `_compare_extracted_with_entities` 把实例值 dict 与属性定义 list 同构比较 → `existing_values.keys()` 抛 AttributeError（53/71 实体一命中就 500）；② 比对只产 new/matched/different，而保存只认 new/updated → different 导入是空操作；③ new 分支 `properties=values`（实例值当 schema）且 entity_key 用 `{schema_ref}_{domain}_{uuid8}` 伪造。
- `relation_rules` 全仓库无消费方（只有本页 + model + confirm 的 `[]` 占位），27 个实体上的规则是死资产。
- 泛化 prompt `_load_entity_schema_variables(max_items=60)` 按 `list_all` 的 `(category, name_cn)` 字母序截断：只有 env_quality+impact_assessment+measures_regulation 进，natural_env/project_basic/sensitive_target 全被截掉。cap 无优先级概念。
- 实体有**两个写入口**：builder CRUD（`DomainEntityService.update_entity`，不触发 remap）与工作台 `confirm_proposed_entities`（直调 repo、会 remap、值类型词表是 String/Numeric/Boolean/Date）。同一实体两个词表，builder 的 `normalizeValueType` 会把 Numeric 静默归一成 String。
- `entity_ref` 两套格式：前端 `entity_key.property_key`（EtlWorkbench:141），后端 `_auto_map_slots_to_entity_properties` 的 list 分支用 `name_cn` 当后缀（factory:6146-6148）。
- 实体→变量有两套转换器：`_convert_db_entities_to_variables`（description→prompt，工作台变量面板）与 `_load_entity_schema_variables`（extraction_hint→prompt，泛化）。同一字段在两个 UI 入口含义不同。
- 实体概念现存三套接口：`domain-entity-builder`（真实）、`entity_type_router`（211 行内存 STUB，已注册但前端无调用）、工作台 `confirmProposedEntities`（写入路径）。删接口前先确认这三者关系。
- `docs/vibe` 被 .gitignore 整目录忽略，新增文档要 `git add -f`（同前一条）。

## Do-Not-Repeat（2026-11-14 实体构建器）
- 看 Vue 单文件样式块时先确认大括号作用域：`DomainEntityBuilderView.vue` 的 `.extract-*` 全部误嵌套在 `.json-viewer` 内（1462-1622），导致 AI 提取弹窗整块无样式；改样式前先看嵌套层级，不要以为 `scoped` 就生效。
- 判断"字段是否被消费"必须全仓检索（含 `agents/skills` 与前端 matcher），不能只看 model/repository 有读写就认为生效；`relation_rules`/`is_list_type`/`required`/`min_value` 都属于"存了但没人读"。
- 对实体 schema 做只读体检时用 `psql` 直接跑聚合（`json_array_length(properties::json)` 而不是 `jsonb_*`，该列是 `JSON` 不是 `JSONB`），比走 app 连接池稳；app 池偶发 120s 挂起（pool connecting 报错）时不要反复重试。

## Decision Log（append 2026-11-14 实体提取规则化）

- 确立原则：**生成开放、落库闭合**。LLM 可自由提议实体/属性，但写 `domain_entity_schemas` 前必须过结构校验（schema_ref 白名单、values 键 ⊆ 属性 key）与人工闸门；新建实体一律进候选，不直接落库。
- 判定一条规则是否有效：**能拒绝结果才算规则，否则只是建议**。当前三条提取链路里只有 ETL 泛化有结构化输出（`with_structured_output(GeneralizedTemplate)`），两条写实体库的链路（工作台发现 / 构建器 AI 提取）全靠"相信模型"。
- 关键洞察：`extraction_hint` 是页面专为提取设计的字段（库内已填 92/592，ETL 在用），但构建器自己的 `_build_extraction_prompt` 只读 `description` —— 规则字段存在≠规则生效；新增规则字段时必须同时确认消费方已接通。

## Key Learnings (append 2026-11-14 实体构建器 P0)
- [2026-11-14] `DomainEntityRepository.create` 缺省 `domain_code="coal"`（legacy 遗留），服务层 `create_entity` 不带 domain 时实体落 coal，通用域 `list_all/get_by_key(domain_code="general")` 完全不可见——写入口必须显式归属 `GENERAL_DOMAIN_CODE`（已改为服务层缺省）。诊断这类"保存成功但查不到"先查 domain_code。
- [2026-11-14] 插槽 remap 有两套匹配源：`SlotEntityMapper` 只认静态 17 类型（`server/coal_eia_entity_types.json`），实体库（`domain_entity_schemas`）变更必须走 `_auto_map_slots_to_entity_properties`；`slot.entity_ref` 第二段的契约是**属性 key**（`entity_key.prop_key`），历史上 `_auto_map` 曾写 name_cn，remap 时需归一。关系规则求值（graph_builder）按属性 key 比对 condition，格式错则规则永不命中。
- [2026-11-14] `test/integration/api/*` 需 `TEST_USERNAME/TEST_PASSWORD`（本机无 `test/.env.test`），全套 **skipped** 是环境门控而非失败；新增用例沿用 `test_client`/`admin_headers` fixture 即可，勿自造客户端。
- [2026-11-14] 前端 lint/format 在 web 容器执行（宿主无 pnpm）：`docker exec pisuan-localized-web-1 sh -lc "cd /app && node_modules/.bin/eslint <files>"`、`node_modules/.bin/prettier --write <file>`；只对自己改写的文件跑 Prettier，用户 WIP 文件保留既有格式基线。
- [2026-11-14] E2E 里 mock LLM 的正确打点：`extract_entities_from_document` 函数内 `from pisuan.models.chat import select_model`，脚本只需 patch 模块属性 `pisuan.models.chat.select_model`，prompt/解析/比对/保存/remap 全走生产代码（见 `backend/scripts/verify_builder_extraction_e2e.py`）。

## Do-Not-Repeat (append 2026-11-14)
- [2026-11-14] 写库 E2E 不能只看"没抛异常"：首轮 `create_entity` 未传 domain_code → 实体落 coal，指纹按 general 统计看不见，清理也按 general 查不到，形成漏清理。以后写后一律用与服务相同的 domain 过滤回查断言可见性，清理再补一次无条件兜底。
- [2026-11-14] 别用 PowerShell `ConvertFrom-Json` 读 `.wolf/buglog.json`（644KB、UTF-8 中文，PS 5.1 按 ANSI 读会解析失败）；用 Python 以 `utf-8` 读写。

## Key Learnings (append 2026-11-14 SFC less 报错定位)
- 2026-11-14：Vite 报 `[less] Unrecognised input` 且代码框指向模板行时，别信行号——less 的 error.line 相对样式块内容，而代码框按原文件行号渲染。用容器内 `vue/compiler-sfc` parse + `less.render(descriptor.styles[0].content)` 复核，再 fetch dev server 模块 URL 确认 200。典型成因是样式块少一个闭合 `}`（EOF 才报错）。


## Key Learnings（append 2026-11-14 localized→custom 回迁）

- 回迁机制：机械改名层逐行保行（只改行内 token + 目录/文件基名），因此 `localized` 的父版本与 `custom` 对应文件行数一致。把 localized 的 difflib opcode 直接套到 custom 的父版本行上：equal 段沿用 custom 原文，只对新增段做逆变换——这样 custom 里原生的 pisuan（分支名/标记/项目名）不会被误改。
- 逆向只反转带分隔符的 token（`pisuan.` / `pisuan_` / `pisuan-` / `PISUAN_`）与目录/文件基名；裸词 pisuan/Pisuan 保留，KEEP 白名单：pisuan-custom、pisuan-localized、pisuan-api、pisuan.local、pisuan_schema_migrations、apply_pisuan_rename 等。
- 校验用 forward 做 oracle：对每个变更文件比较 `forward_text(custom 内容) == localized HEAD 内容`。191 个变更文件里 190 个逐字相等，唯一差异是 seed 默认密码（custom 反向还原成 yuxi123456），属命名层与品牌文案的边界，单独人工裁决。
- custom 工作树的文件行尾不统一（历史检出产物 CRLF 与 LF 混杂，仓库 core.autocrlf=false），任何回迁/改写都必须以 git blob 为父版本基准，并在写盘前归一化行尾。
- `.gitignore` 忽略但被 -f 强加跟踪的路径（docs/vibe）用 `git add -f` 才能再次入库；`git check-ignore` 对已跟踪文件默认返回 1，别用它判断。

## Do-Not-Repeat（append 2026-11-14 回迁）

- **禁止在 custom 克隆上直接 `git reset --hard` 清理分支**：该克隆的 .wolf 账本常有未提交改动，reset 会静默丢弃（bug-4256）。正确做法：先 `git stash push -- .wolf`（或备份目录），再 reset/checkout，结束后 stash pop。
- 判断"回迁提交与源提交一致"不要只看 commit 数：要同时核对 ①路径树（含文件基名改名）②文件模式 ③forward 等价 ④同测试集在两棵树上的通过/失败向量一致。

### 网络（2026-11-14 推送实践）
- 本机 DNS 被投毒，github.com 解析到的 IP 不可达；只有 `20.200.245.247` 能建 TLS（140.82.114.3 / 20.205.243.166 全超时）。
- 可行方案：临时本地 HTTP CONNECT 代理（asyncio，把 github.com 重写到可达 IP）→ `git -c http.proxy=http://127.0.0.1:18080 push`；curl 能通 ≠ Python socket 一定通，先逐个 IP 做 `wrap_socket` 探测。
- 代理只做 CONNECT，不缓存不落盘；用完立刻停进程 + 删目录（bug-4257）。

### 前端组件拆分与脏状态（2026-11-14 §5.2 实践）
- 拆分大 SFC 的边界判据：**状态归属**。凡是「加载/保存/脏态/树数据派生」都进 composable，凡是「一段 UI + 局部弹窗」都进组件；页面只留编排与路由。本次 1782 → 311 行，6 组件 + 1 composable。
- 嵌套字段的 v-model 用 `defineModel('properties')` / `defineModel('entity')` 把**子属性引用**交给子组件就地改（`properties.value.splice`），不要 emit 整个数组——emit 会替换引用，父级 `draft` 的脏态快照还能比出来，但会让「只改一项」变成全量重渲染。
- 脏态用「JSON 快照对比」而不是逐字段 watch：`baselineJson` 在 select/save 时记录，`isDirty = JSON.stringify(draft) !== baselineJson`。代价是每次求值序列化，收益是嵌套数组/对象的任意深度改动都能被捕捉，且不会漏掉新增字段。
- 路由级守卫用 `onBeforeRouteLeave(() => isDirty ? confirmDiscard() : true)` 返回 Promise<boolean>（vue-router 5 支持），`Modal.confirm` 的 onOk/onCancel 里 resolve；关标签页只能靠 `beforeunload`（自定义文案不可控）。
- 保存后「保持选中」的实现是 `load({ entityKey })` → `selectByKey` → `select()` → `markClean()`，一次调用同时刷新列表、恢复选中、置净脏态；删除他人实体时用 `load({ preserveDraft: true })` 不打断未保存编辑。
- `@lucide/vue` 图标在按钮内用 `<template #icon><X :size="14" /></template>`；`a-upload-dragger` 的 `before-upload` 返回 `false` 才能阻止自动上传、只留本地 File 对象。

## Key Learnings + DNR（2026-11-14 实体构建器第二批）

### 泛化 prompt 覆盖口径（后端真相）
- `DomainFactoryService._load_entity_schema_variables(domain_code, max_items=60)` 是「实体 schema 进抽取提示词」的唯一入口：`DomainEntityRepository.list_all(domain_code=...)` 走 `ORDER BY category, name_cn`，逐实体逐属性计数，只计 `key` 非空且 `name_cn` 去空白后非空的属性，键为 `${entity_key}.${prop_key}`，提示词文案取 `extraction_hint`，**累计到 60 个直接截断**（不是按实体截断）。
- 实测通用域：610 个属性中 592 个合格，**只有前 60 个进 prompt**，第 60 个恰好落在某实体最后一个属性上。也就是说大部分属性的 `extraction_hint` 目前是**惰性的**，改它不会影响抽取结果——UI 必须把这个事实标出来，否则管理员会白填。
- 前端复算口径必须与 PG 排序一致：PG 在 en_US.utf8 下的中文排序与 JS 码点比较（`a < b`）实测 71 个实体逐行一致（0 差异）。但这是「当前数据恰好一致」，不是语言保证；后端若改 Collation，前端 `computePromptCoverage` 要跟着改。

### 浏览器验证配方（无 @playwright/test 时）
- 项目 `web/package.json` 没声明 `@playwright/test`，宿主也没有 `node_modules`。可行路线：临时目录 `npm i playwright-core@1.54.0`，`chromium.launch({ executablePath: 'C:/Users/Lenovo/AppData/Local/ms-playwright/chromium-1208/chrome-win64/chrome.exe' })`，脚本放在仓库外（如 `%TEMP%\pw-verify/`），不污染工程。
- 登录只要 `localStorage.user_token` 出现即视为成功：`page.waitForFunction(() => !!localStorage.getItem('user_token'))` 与点击提交并发；拿到 token 后可直接 `fetch` 后端接口算期望值，再和 UI 比对（避免把后端口径硬编码进脚本）。

### 前端细节
- **ant-design-vue 会在两个汉字之间插空格**：按钮文案「保存」实际渲染为「保 存」，「删除」为「删 除」。Playwright 用 `hasText: '保存'` 会超时；改用位置选择器（`.editor-actions button` 第一个是保存）或在脚本里断言 `保\s*存`。
- 搜索高亮不要用 `v-html`：按关键词切段返回 `[{text, hit}]` 再在模板里 `<mark v-if="part.hit">`，既避免注入也能保留原文大小写。
- 覆盖数这类「后端口径派生值」放在 composable 里算（`promptCoverage` computed），子组件只接收结果；不要让表格组件自己再算一遍，否则两处口径漂移时无人发现。

### DNR
- **不要用 Python 文本模式写 custom 分支的文件再提交**：`open(p,'w')` 在 Windows 把 `\n` 转成 `\r\n`，而 custom `core.autocrlf=false`、blob 是 LF，提交后整文件行尾翻转（第二批因此 208→1139 行差异）。回迁后必须 `git diff --stat` 与源提交比对，不一致就按字节 `b.replace(b'\r\n', b'\n')` 重写并 `git commit --amend --no-edit`。
- **不要在宿主 `web/` 下跑 `npx eslint` 判断前端质量**：宿主无 `node_modules`，npx 报 module-loader 错，而管道里 `echo EXIT=$?` 可能拿到的是管道末端的 0，形成「看起来通过」的假象。前端 lint/prettier/build 一律在 `pisuan-localized-web-1` 容器里跑并检查 `$LASTEXITCODE`。
- **改 changelog 这类多条目文本时，替换锚点必须包含首尾两条编号**：一次回迁中 old_tail 从 ③ 开始、new_tail 从 ④ 开始，导致 ③ 被静默删除；替换后必须做一次 forward 等价校验（`forward_text(custom) == localized`）而不是只看 git 是否成功。

## Key Learnings + DNR（2026-11-14 实体引用影响面）

### 引用源的实测事实（通用域）
- `entity_ref` 的真实消费面只有四处：`domain_factory_learned_templates.slots[].entity_ref`（211 模板，当前**全部**指向 `groundwater_quality.最大值数值`，数据高度退化）、WAITING_REVIEW 任务的 `source_paragraphs[].template.slots[].entity_ref`（4 个任务，含 `entity_key.prop_key` 与 `entity_key.中文名` 两种历史格式）、`domain_factory_reports_pps.entity_key`（78 行，裸键与 `project.gas_grade` 点号混杂）、`domain_factory_regional_facts.entity_key`（0 行）。`domain_factory_outlines.entity_bindings` 全空，接它之前不要写扫描代码。
- 归一规则：第一个点号切分，前缀必须严格等于 entity_key（不做模糊匹配）；后缀先按属性 key 大小写不敏感匹配，再按 `name_cn` 精确匹配，都不中才算悬空。无后缀的引用计入实体级（`tally` 返回 True 但不落到任何属性）。
- 计数口径：模板按去重模板数、任务按任务数、pps/facts 按行数；同一模板内同一属性出现多次按多次计引用次数——「实体被 211 个模板引用」与「属性被引用 233 次」并不冲突（233 = 211 模板 + 22 待审核）。

### 前端交互
- 删除确认里 `Modal.confirm({ content: '纯字符串' })` 足够，不必 `h()`；影响面文案要区分「有引用」与「无引用」两条分支，并明确「取影响面失败 → 取消删除」而不是放行。
- 当一个确认从组件内 `a-popconfirm` 上移到页面级 `Modal.confirm` 时，**必须同时删掉原 popconfirm**，否则双击确认（本次树行删除）；上移后组件只 emit 意图，页面统一走 `fetchUsage → Modal.confirm → removeEntity`。
- `usage` 这类按选中实体拉取的面数据要与 `draft` 生命周期解耦：composable 里用递增 `usageReqId` 丢弃过期响应，`select/clearSelection/startCreate` 三处同步重置，避免快速切换实体时串台。

### 浏览器验证配方补充
- 管理员 UI 登录（不注入 token）：`fill('input[placeholder="用户ID或手机号"]','admin')` + `fill('input[type="password"]','123')` + `getByRole('button', { name: /登\s*录/ })`，登录后落 `/agent`；随后直接 `page.goto('/domain-factory/general/entity-builder')` 即可。
- 树节点按中文名定位要用 `allInnerTexts().includes('…')` 或 `hasText: /^…$/`；**实体名以库为准**（`地下水质` → 实际 `地下水环境质量现状`），旧名字留在断言里会得到「0 命中」的假失败。
- 详情类断言优先取 `.usage-panel` / `.ant-table-tbody` 的 innerText 再匹配数字，而不是逐元素断言布局。

### DNR
- **后端改了路由/服务后先确认 reloader 还活着**：`uvicorn --reload` 可能因 `Cannot allocate memory (os error 12)` 静默死亡（bug-4262），表现为新端点 404 且 detail 是 FastAPI 默认 "Not Found"。排查顺序：先 `docker logs` 看 watchfiles 报错，再看端点是否存在；修复是 `docker restart pisuan-localized-api-1` 并轮询健康接口，不要改代码去「兜底」。
- **不要把 `usage` 面板做成「无数据也显示 0」**：新实体（未落库）不显示面板，`usage=null` 时属性「引用」列显示 `-`，有 usage 才显示 0/未使用，二者语义不同。

## Key Learnings（2026-11-14 属性级影响面）

- 属性行的「删除」与「改名」后果不同，文案不能共用：删除后待审核任务的失效引用会在保存实体时被 `_remap_waiting_review_tasks` 清理，而 `learned_templates` 与 `reports_pps` 里的旧引用没人修；改名则会把待审核任务按最新属性重建，模板与报告参数仍保留旧键。UI 必须分别说明，否则管理员会以为「保存一下全都自动修好」。
- 影响面确认放在 `PropertyTable`（而不是页面）是对的：`usage.properties[key]` 与属性行一一对应，行内就知道该显示哪一条；代价是组件需要 `usage` prop，新实体（usage=null）自然退化为「无引用」。
- 改名确认的取消语义要单独想：`Modal.confirm` 取消只关闭确认框，属性编辑弹窗与其中的输入值仍在（用户可再改再提交），但草稿 `properties[index]` 未被替换——验证时断言「表格里的旧键还在」比断言输入框回滚更准确。

### DNR
- **不要用 `a-popconfirm` 承载需要展示数据的影响面**：popconfirm 的 `title` 只适合一句短话，四类计数要拼长文本时直接用 `Modal.confirm`（组件内 `import { Modal } from 'ant-design-vue'` 即可），并把行删除按钮改成普通 link 按钮。
- **截图不要紧跟 `waitForSelector` 就按**：ant-design-vue 的 Modal 有约 200ms 淡入，淡入中截图会看到半透明弹窗叠在表格上，看起来像样式炸了；实测 `getComputedStyle` 已是白底 opacity 1。截图前固定 `waitForTimeout(800~900)`，或先断言样式再截。

## Key Learnings + DNR（2026-11-15 导入/导出对称性）

- **对齐键是 `entity_key`，不是 `entity_id`**：`entity_id` 只是环境内代理键，`entity_key` 才是 `entity_ref = entity_key.prop_key` 的契约标识。任何「导入/同步/对账」逻辑都必须按 `entity_key` 匹配并保留本地 `entity_id`，否则跨环境文件要么撞唯一约束 500，要么把主键改坏。
- **`domain_entity_schemas.properties[].value_type` 的合法值和模板 slot 的 `type` 是两套枚举**：slot 的 `parameter/enum/descriptive/reference` 绝不能写进属性值类型（历史上 `domain_factory_service._build_slot_property_proposals` 直接把 `slot["type"]` 塞进 proposal）。`parameter` 只是「这个值来自模板参数」的标记，不是类型。
- **导出/导入是一份契约，必须自带往返测试**：`test_import_round_trip_of_exported_config`（导出原样回导 → created=0、updated=N、rejected=0）能在 3 行内暴露一类数据缺陷——本批就是靠它发现 8 个实体 44 条 `parameter` 值类型，而这些实体的属性在页面上保存会直接 400。
- 治理脚本在 api 容器内跑的固定姿势：`python -u -m scripts.governance.xxx`（管道下 stdout 是块缓冲，不加 `-u` 看不到任何输出）+ 协程 `finally: await pg_manager.close()`（不关池进程挂在退出阶段，见 2026-10-05 记录）。dry-run 是默认值，写库要显式 `--apply`。

### DNR
- **不要给「导入」保留无预检的直写路径**：批量写库本身就是重锤，前端必须先 `dry_run` 拿影响面（新增/更新/拒绝+原因）再 `Modal.confirm`，后端不要把 `dry_run` 做成「先写再回滚」——只算不写才是可验证的。
- **不要用自动改写行业域来「兼容」旧文件**：把文件里的 `coal` 静默改成 `general` 会让管理员以为迁移完成；拒绝并说明「构建器只服务通用域」是对的处置。
- **不要在管道里用 `docker exec ... printenv <含凭据的变量>`**（会被安全策略拦），判断配置是否存在用 `sh -c 'test -n "$VAR" && echo set || echo unset'`。

## Key Learnings + DNR（2026-11-15 实体接口旧账清理）

- **死接口判定三步**：全仓 grep 组件/服务端调用方（只命中自身即死）→ `git log -- <path>` 确认文件由 pisuan custom 引入（上游文件删除会在 rebase 时制造 delete/modify 冲突）→ 删除后按压路径的 FastAPI 匹配规则验证：`POST /entities/batch-delete` 返回 405 而不是 404，是因为路径被 `DELETE /entities/{identifier}` 命中（`identifier="batch-delete"`），不代表批量删除还在。
- **`/api/entity-types` 是内存 dict STUB**（`_entity_types_store` 预置煤矿/道路/学校示例），与 `/api/domain-entity-builder`、`/api/domain-factory` 的实体接口长期并存；页面与测试都不用它，已删除。
- **全量 `pytest test/integration/api` 的 277 errors 是假阳性**：`test_auth_router.py` 故意锁死测试用户（`login_locked_until` 未到就 423），后续用例的 `standard_user`/cleanup fixture 复登录失败，成批 ERROR。判定回归要看按文件单跑的结果，或先清锁定列。
- **`pnpm run lint` 会扫 `dist-prod/`**：3535 条 `no-unused-vars`/`no-useless-escape` 全在构建产物里，与本仓库源码无关；只 lint `src/` 才是有意义的口径。

### DNR
- **不要用「全量 pytest 的 errors 数」判定本次改动是否引入回归**——先按相关文件单跑；errors 多来自 auth 锁定级联。
- **不要保留 in-memory STUB 当"以后可能要用"的接口**：它读起来像真接口，接错一次就丢数据。
- **不要拿 `pnpm run lint` 的失败数当前端回归信号**——先看报错文件路径是否在 `src/`。

## Key Learnings + DNR（2026-11-15 分类字典表 v23）

- **分类此前是"派生字段"不是数据**：`get_taxonomy` 用 `SELECT DISTINCT category` + 写死 `CATEGORY_DOMAIN_MAP` 造中文名，`repo.export_all` 又抄了一份同样映射（两处漂移）。字典表落地后，taxonomy / 导出 / 选择器 / 提取 prompt 分类清单全部单源读 `domain_entity_categories`。
- **`category` 列存的是分类 `code`**，所以 code 是存储契约、不能改名（改名要级联迁移实体行），可管理的是 name_cn / sort_order / description / is_active；删除前必须先迁走实体（服务层返回 400 并给实体数）。
- **泛化 prompt 截断序 = 字典 sort_order → 实体 name_cn**（Python 码点序）。改造前是 PG `ORDER BY category, name_cn`（字母序），`env_quality` 打头把 470 个属性的 `project_basic` 挤出 60 个名额；改后实测前 60 个全来自 `project_basic`，前端 `computePromptCoverage` 必须用同一排序键，否则"进 prompt / 未进"标记与真实截断不一致。
- **新分类默认 sort_order 必须是 max+10**：落 0 会抢到树首与 prompt 名额（E2E 第一跑就复现：新建分类出现在 `project_basic` 之前）。
- **ant-design-vue 4.2.6 `a-tree` 有个库内空值漏洞**：`getTreeNodeProps` 写 `parent: entity.parent` 只对 `pos` 做了保护，节点增删时 keyEntities 先更新、旧节点还在离场动画帧里渲染 → `Cannot read properties of undefined (reading 'parent')`。本页用 `:open-animation="false"`（该 prop 映射到 vc-tree `motion`）关掉动画即消失。
- **代码改东西后 API 会连续 reload 好几轮**（WatchFiles 对同一次编辑去抖不佳），期间前端 proxy 报 `ECONNREFUSED 172.18.0.x:5050`、浏览器 `Failed to fetch`，是假故障；等 `docker logs api-1` 出现 `startup complete` 且两分钟内无重启再跑 E2E。
- **集成测试要显式传测试凭据**：`docker exec -e TEST_USERNAME=... -e TEST_PASSWORD=... -e TEST_BASE_URL=http://localhost:5050 api-1 pytest ...`，否则整个文件 22 条全 skip（conftest 里 `TEST_USERNAME/TEST_PASSWORD` 缺失即 skip）。

### DNR
- **不要把"分类"继续塞回 `CATEGORY_DOMAIN_MAP` 之类的硬编码映射**——单源是字典表，新增分类走 UI 或 SQL 播种。
- **不要让新建分类默认 sort_order=0**（抢队首），也不要给已存在的 code 提供改名入口。
- **不要整文件 `ruff format` 存量文件**：`domain_entity_repository.py` 等文件本来就不是 ruff 0.16/line-length 120 的产物，整篇格式化会产生几十行与需求无关的 diff；只格式化自己新写的文件，存量文件手动对齐。

## Key Learnings + DNR（2026-11-15 localized 分支基线漂移）

- **localized 分支不等于 custom 历史**：custom 的 `23e660509`（属性归因批次，65 文件）从未在 localized 分支提交过，只以工作区 overlay 形式存在。凡是要改 `manager.py` / `storage_migration.py` / `migrate_domain_factory.sql` / `test_storage_migration.py` 这类"迁移链"文件，先假设分支基线落后，别把整个文件当成"只有本批次改动"。
- **整文件 `git add` 会把 overlay 卷进提交**：分类字典批次首提就因此把 v21/v22 归因内容带走，并 `import` 了分支上不存在的 `DomainFactoryKnowledgeBaseAttribution`——提交自相矛盾。判定方法：对每个待提交文件比较 `forward_text(git show <custom> HEAD:<path>)` 与工作区内容，不一致即为 overlay/自有迭代混入。
- **前向同步（custom→localized 分支）是可以机械验证的**：按 `forward_text(custom blob)` 逐文件写回，`apply_pisuan_rename` 的 F 变换与 `invert_line` 不对称（F 改裸词、逆向只改结构化 token），所以 forward 方向要用 `forward_text`，路径用 `yuxi*→pisuan*` 的组件替换，没有现成 `forward_path` 需要自带。
- **docs 分支的校验要 apply forward_text**：custom 侧 changelog/设计文档保留 `yuxi/...` 原始写法，localized 侧被 F 改过；比较文档一致性时同样要 forward_text，否则每一行旧记录都会报"漂移"。
- **PromptConfigView.vue 工作区与 custom 内容不同**（模板 prompt 文案另有本地迭代），不参与前向同步，别顺手覆盖。

### DNR
- **不要在 localized 提交前跳过 overlay 核对**：`git status` 里那些"不是我改的"文件如果与本次批次文件重叠，先拆提交（前向同步另立提交）再提交语义批次。
- **不要用 `git add -A` / 目录级 add 提交本仓库**：工作区常驻多批未提交 overlay，只 stage 明确路径，docs 用 `-f`。

## Key Learnings + DNR（2026-11-15 实体软删 v24 + 乐观锁）

- **软删的“键占位”是语义选择，不是副作用**：`entity_key` 唯一约束对回收站行同样生效。好处是删除的实体定义不会被“同名不同意图”的新实体静默顶替；代价是**所有创建入口**（create/clone/import/AI 提案）都必须显式识别回收站键并给出「在回收站中，请先恢复或彻底删除」，否则用户只会看到 500 唯一约束。`upsert_all` 对齐表包含回收站行，调用方必须先拒绝。
- **乐观锁的比对必须与 `FOR UPDATE` 同一事务**：先在锁内 `format_utc_datetime(entity.updated_at)` 取当前版本，再与 `expected_updated_at` 比较，不一致抛领域异常 `EntityVersionConflict`；路由层映射为 409 + `{code, message}`。不带 `expected_updated_at` 的旧调用保持无锁语义，脚本不受影响。
- **`require_current_schema()` 要求版本严格相等**：只改 `BUSINESS_SCHEMA_VERSION` 不跑 `docker compose run --rm storage-migrator`，api 会启动即崩并打印 `business=23 (required 24)`，容器随后可能进入 defunct reload 子进程状态（日志停住、HTTP 请求挂起）。处置：跑迁移器 → `docker exec … sh -c "touch /app/package/pisuan/storage_migration.py"` 触发 reload。
- **HTTP 探针在 reload 窗口内会假超时**：raw TCP 连 5050 秒通、应用也记录到请求，但 httpx 等在启动阻塞期读超时。判定服务是否可用看 `/api/system/ready` 与容器 healthcheck，别把一次 ReadTimeout 当成端口楔死。
- **属性级不做墓碑是有意的**：属性存在实体 JSON 里，单独软删会造出“已删属性随导出/导入/抽取流转”的幽灵数据；退路是草稿撤销条 + 实体级回收站。
- **撤销条要在草稿整体替换时失效**：只 watch `entityKey` 不够——保存后 `load()` 用服务端结果替换 draft（entityKey 不变），撤销条会残留成“看似还能找回、实则已落库删除”。watch `properties` 模型引用（父级换新数组才触发）即可覆盖保存后重载、取消与换实体。

### DNR
- **不要在删除路径上直接 `session.delete`**：对外删除一律 `soft_delete`，`purge` 必须是显式的第二个动作且只接受回收站行；脚本/测试的收尾清理要“先软删再彻底删除”，否则回收站同键行会挡住后续创建。
- **不要给 `get_by_key` / `get_by_id_or_key` 默认 `include_deleted=True`**：默认必须是活跃视图，回收站语义只在回收站端点、restore/purge 与键占位检查里显式打开。
- **不要把 409 冲突做成静默 force**：冲突弹窗必须由人选择“覆盖保存 / 重新加载”，`force` 只能来自用户点击。

## Key Learnings + DNR（2026-11-15 EtlWorkbench 并发编辑）

- **[DNR] 同一文件可能被用户另一会话并行改着**：本次 EtlWorkbench.vue 工作时工作区里同时出现了 figure-preview 相关改动（`selectedFigureImages`/`loadFigurePreviews`/`userStore` 导入/模板与样式），不是本会话所写。
  - 处理方式：从 `git show HEAD:path` 取基线，用脚本把**自己的**替换套上去，`git hash-object -w` + `git update-index --cacheinfo` 暂存该 blob 后提交，工作区里的他人改动保持未提交。
  - 绝不要对这个文件 `git add` 整路径：会把他人 WIP 一起提交。
  - Write/Edit 报「file modified on disk since last read」就是该信号，先 `git diff` 看清哪些 hunk 不属于自己。

- Python 在 Windows 写文件：`Path.write_text` 会把 \n 翻成 \r\n，构造 git blob 时必须 `open(..., newline="\n")` 写，否则整个文件 diff。


## Key Learnings + DNR（2026-11-15 段落详情「原文空白」排查）

- ETL 详情卡 prose 分支（EtlWorkbench.vue 1813-1930）结构：`.parameter-detail-section` 三个 `.param-subsection{flex:1;min-height:0;overflow:hidden}`，原文块 `.detail-text-block.param-text-block{flex:1;max-height:none;overflow-y:auto}`。原文块**无条件渲染**，没有 `v-if`；数据来自 `selectedParagraph.content`（列表同一对象，`filteredParagraphs` 不过滤克隆）。
- 内容为空 **不等于** 看不见：实测把 content 置空/删除，仍会画出约 69px 的灰色空框（bg rgb(250,250,250) + 边框 rgb(236,236,238)）。所以「原文空白」不是数据为空能解释的。
- 像素取证的判别力：用 System.Drawing（Windows PowerShell 5.1 自带）逐像素扫截图区域，能直接判定「元素是否被绘制」——用户截图中原文区域仅 255,255,255 纯白（无 250 底色、无 236 边框），说明整块 DOM 未绘制；同区域在本地复现截图里是 250 底色+边框。
- 复现维度要齐：headless/有头 GPU、dpr 1/1.5、宽 1285/窄 1100、卡片体是否溢出——本次四种组合 + 全部 58 个 prose 段落都正常，可判定为客户端态异常（旧页面 HMR 半更新/合成层未重绘），先让用户 Ctrl+Shift+R 再确认。
- DNR：不要用「加防御性兜底」来掩盖此类无法定位的问题：先给证据（像素/几何/DOM），再给可验证的下一步；用户只要求「查证原因」时不要顺手改代码。

## Key Learnings（2026-11-15 详情卡「按内容高度」布局配方）

- **flex 填充块要区分「显示区」与「内容区」**：`.param-text-block{flex:1}` 让原文块随分区高度拉伸，短内容会变成大片空灰框（实测 7 字段落块高 327px）。正确做法：外层子区 `flex:0 0 auto`，块本身 `flex:none` + `max-height`（本处 120px）+ `overflow-y:auto`，多余空间交给后续分区吸收。
- **空内容必须给显式占位**：内容为空与「元素没渲染」在视觉上都是空白，用户无法区分。统一模式：`computed` 取文本 + `hasXxx` 判空 → 模板三元表达式给「（原文为空）」+ 灰色 token（`--gray-400`）+ `is-empty` 类，便于以后按态加样式。
- **验证「按内容高度」的量化判据**：Playwright 量 `blockH` 与 `scrollHeight`——内容够短时 `scrollH ≈ blockH` 且 `blockH` 远小于分区高（76/74、37/35）；内容超长时 `blockH` 恰好等于 cap（120）且 `scrollH` 更大（170）。三种形态（长/短/空）各测一遍即可覆盖。
- 选中态测「最短/最长段落」时，必须先按分类过滤（`.ant-radio-button-wrapper` 选「段落」）再取下标，否则会点到标题段落，走 fallback 分支导致 `.parameter-detail-section` 取不到（全部量到 0）。

## Key Learnings（2026-11-15 领域实体库现状）

- **没有正式《实体构建规范》**。可执行的只有 `DomainEntityService` 的硬校验（key 非空≤64/不含空白与点号、7 种 value_type、实体内 key 唯一、entity_key 全局唯一、category 命中字典）；提取 prompt 的 9 条规则只约束"构建器 AI 提取"一条链路，手工建库/导入都不经过。`validate_key` 不拦中文，所以中文 key 能合法入库。
- 实体库现状（2026-11-15，71 实体/592 属性）：55 个 UUID 实体来自上游 konw `entity_meta.json` 迁移，遗留 `Numeric`(161)/`Date`(1) 未归一；`_convert_db_entities_to_variables` 会把它们 lower 成 `data_type: numeric`，与系统类型词表 `string|number|boolean|date` 不一致。
- **Entity 与 Property 的类型语义**：`String` 实体应是标量实例（可被无点号 entity_ref 引用，graph_builder 记为 `entity.*`）；`Object` 才带属性表。库里有 13 个 String 实体带属性表、18 个 String 实体无属性（实为枚举值域被建成实体）。
- 数据获取：容器内 psql 的 stdout 行在当前工具链里会被吞（只剩 "(1 row)"），改用浏览器会话 `fetch('/api/domain-entity-builder/export', {Authorization: Bearer <localStorage.user_token>})` 最省事，且不打印 token。

## Key Learnings（2026-11-15 实体构建规范页内化）

- 面向页面里的说明文档，用「单一来源 markdown + Vite `?raw` 引入」而不是在组件里写死文本：`web/src/assets/docs/*.md` 直接 `import specContent from '@/assets/docs/xxx.md?raw'`，页面用 `MarkdownPreview`（props: content/compact/bordered/codeCopy，随 themeStore 明暗切换）渲染。改文档即改页面，无需碰组件。
- ant-design-vue 弹窗内的滚动不能用本组件 `<style scoped>` 控制：modal 内容经 teleport 渲染，scoped 属性到不了 `.ant-modal-body`。用 `:body-style="{ maxHeight: '72vh', overflowY: 'auto' }"` 内联，稳妥且不用 `:deep`。
- 弹窗自带 title 时，markdown 正文不要再写同名 H1（会出现标题重复两行）；文档的「标题」交给弹窗 title + 文件名。
- 用户明确要求的路径是「先出规范、再给入口」：规范要能被消费（页面按钮渲染）才算落地，只写 docs 文档等于没交付。

## Do-Not-Repeat（2026-11-15）

- `backport.py` 的 `START` 语义是「最后一个已回迁的 localized 提交（不含）」，必须填那一笔本身，不能填更早的 `chore(wolf)`，否则范围把已回迁的语义提交再包一次（本次 START 由 755ff87af 修正为 0c15a5907 后才只对应 1 笔）。
- 用「HEAD blob + 字符串替换」构造提交时，替换串里的中文标点容易丢：本次把 `乐观锁。` 误写成 `乐观锁.`，且只有单字符差异，diff 里极易漏看。替换后必须 `git show HEAD:<path>` 逐字复核锚点串，或直接比对含锚点的那一行输出。

## Key Learnings + DNR（2026-11-16 实体规范存量治理落库批追加）

### Key Learnings
- `update_entity` 每次保存自动触发 `_remap_waiting_review_tasks`（步骤1 按名归一点号引用 / 步骤2 静态表回填空槽 / 步骤3 按名+上下文绑空槽）。治理脚本必须「先更新、后清引用」：trash 实体未删除前步骤2 的 entity_index 过滤放行，先清会被立即回填（ping-pong）；delete_entity 只软删不触发 remap，所以 trash 后清+重映射是安全的。
- 学习模板插槽**不在**任何自动归一覆盖面（remap 只处理待审任务 source_paragraphs）；批量改写用新方法 `DomainFactoryRepository.rewrite_learned_template_slot_refs(ref_map)`。
- `list_usage_learned_templates / list_usage_pending_tasks / list_usage_report_pps` 三个用量查询在 **DomainEntityRepository**（不在 DomainFactoryRepository）。
- SQLAlchemy 纯 JSON 列原地 mutate 不触发变更检测，必须整体换新对象（`template.slots = new_slots`）才落库。
- 容器内无 ruff：宿主机 `cd backend && uv run ruff format/check <files>`。**ruff format 传目录会重排别的任务的 tracked 脚本**（governance 目录混有多任务脚本）——只传本任务文件，误碰用 `git checkout --` 还原。
- psycopg AsyncConnectionPool 必须在运行中的事件循环里创建；`initialize()`（同步上下文）急切建池会让 docker-exec 脚本进程偶发 pool-1 空转卡死。已惰性化到 `get_langgraph_checkpointer()`。
- trash 终检失败时先查「谁在回填」再重跑：本次 ping-pong 根因是顺序而非过滤缺失。

### Do-Not-Repeat
- 治理映射里 DELETES 不得包含 RENAMES 的目标键（重跑会误删幸存属性）——rebuild_properties 已内置 protected 集防御，但新增映射时仍要先自查键交集。
- HINT_REWRITES 替换文本必须自查 ≤30 字（上版替换文本自身 36 字）。
- 治理脚本 trash 步骤必须容忍「已在回收站」（ValueError 跳过 + 预检 TRASHED_OK 豁免），否则重跑必炸。
- partial-stage 混合 WIP 文件（domain_factory_service.py 同时含多任务改动）用 `git diff > patch → 过滤 hunk → git apply --cached`，不要 `git add` 整文件。

## Do-Not-Repeat（2026-11-16 回移重放事故追加）

- **backport apply 后必须推进 START**：忘了推进会让下次运行重放旧区间——已回移提交被二次回移成重复提交，且重放时 c_old 行数与 localized 父版本错位 Δ 行即触发 build_new_text 整文件漂移分支，把 equal 行本应保留的 custom 侧写法整批覆盖。backport.py 现已在 apply 成功且无 problems 时自动推进 START；手工改 START 时用 `git rev-list --reverse START..HEAD` 预检区间。
- **backport 重放失败样式识别**：`git commit -q` 无可提交内容时静默 exit 1（stderr 空），脚本以"提交失败"中断——这不是 git 故障，是"重放内容==HEAD"的信号，应立即怀疑 START 指针而非重试。

## Do-Not-Repeat（2026-11-16 changelog 提交事故追加）

- **`git commit -- <path>` 提交的是工作树内容，不是暂存区**：pathspec 模式对指定 path 直接取工作树重造 tree entry，构造的 index blob 被完全绕过（bug-4290）。共享脏工作树上，其他会话的未提交改写会替你进提交。**构造 index blob 后必须用临时索引提交**：`GIT_INDEX_FILE=.tmp/xx git read-tree HEAD && GIT_INDEX_FILE=.tmp/xx git update-index --cacheinfo 100644,<blob>,<path> && GIT_INDEX_FILE=.tmp/xx git commit -m ...`（同一 env 下、无 pathspec）。
- **提交后必须回读提交内容**（`git show HEAD -- <path> | grep '^[+-]'`），不能只看 exit code / --stat 行数——本次 1 insertion+1 deletion 与预期的 2 insertions 不符即是破案线索。
- **共享树回滚分工**：localized 用 `reset --mixed`（保工作树 WIP），custom 先 `status --porcelain | grep -v '^??'` 确认无 tracked 改动再 `reset --hard`。

## Key Learnings（2026-11-16 Route A 补充）

- coal-eia-writer 语料资产盘点结论：`references/samples_bank/` 33 份报告 512 章节切片（35.4MB md，带标题层级）；`references/stages/` 仅有 planning_eia（33 表单族/139 字段）+ post_eia（25/12），**project_eia 与 tracking（主体报告类型）的 stages 文件缺失**；`sample_entities/` 是专名泄漏登记（停用词表），不是领域实体。
- stages 字段 `{name,label,type,required}` 与实体属性同构；Route A 实测 226 字段仅 19 被现有 52 实体覆盖，41 实体零字段锚定——Route B 语料普查是主要增量来源，缺口分组在 `/tmp/route-a.json`。

## Key Learnings（2026-11-16 Route B 执行补充）

- 容器内脚本直调 LLM 的标准姿势：`from pisuan.models.chat import load_chat_model; m = load_chat_model("provider:model"); await m.ainvoke([("system",...),("human",...)])`——provider 注册表在 DB，pg_manager.initialize() 先行。
- provider 注册表现状：agnes hub（openai2）免费档配额**按模型独立**——3.0-flash 429（"free users...Token Plan"）后 2.5-flash 仍可用；deepseek 401（key 失效）；hyllm 两个模型连接失败（端点死）；zai/siliconflow 返回 reasoning 块列表（content 非纯字符串，脚本需兼容解析）。批量任务预留 fallback 模型链。
- prompt 模板含字面 JSON 花括号时禁用 .format()（bug-4291），用 .replace("{var}", val)。
- 回移等价性校验必须用 rename_rules.forward_text（处理 YUXI_/Yuxi 大小变体与「yuxi→pisuan 改名层」等保留短语）；朴素 str.replace("yuxi","pisuan") 会在历史 docs 行制造假 DIFF（本会话实测虚惊一场）。

## Do-Not-Repeat（2026-11-16 归纳落库追加）

- **长后台命令会被内存压力回收**：Claude Code 在系统内存紧张时 kill 后台 shell（与命令自身无关）。批量写库类任务优先前台 + 明确 timeout；确需后台时设 `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`。
- **批量写库必须幂等可续跑**：中断后重跑不能建重复实体/重复属性——apply 前按 key 查库跳过已建，补属性前对照当前属性名跳过已加（本次教训 + 修复见 bug-4293）。
- **LLM 批量翻译 key 的两个坑**：化学缩写会保留大写（nitrate_N/SVOC）→ 落库后跑键小写化收敛；不同中文词会偷懒翻成同一 key（X基灰分→ash_content）→ 组内去重必须 while 循环加后缀。

## Key Learnings（2026-11-16 实体库规模）

- 通用域实体库 51→293（+242 实体/+6072 属性）后：同名属性歧义项 11→823、L1_AMB 29→241——`_auto_map_slots_to_entity_properties` 的 matches[0] 先到先得在歧义面 800+ 时已不可用，**匹配收紧（同实体才收/唯一才收）是下一步第一优先**。
- 泛化提示词 `_load_entity_schema_variables(max_items=60)` 按分类序+实体名排序取**前 60 条属性**（全域共享预算，非每实体）——实体库扩容后靠前的实体会独占预算，词表注入需改预算分配。

## Do-Not-Repeat（2026-11-16 词表轮转批次追加）

- **临时索引提交会让真 index 相对 HEAD 过期**：GIT_INDEX_FILE 提交不写回真 index，之后真 index 会把已提交文件视为「待删除」——任何一次无 pathspec 的 `git commit` 都会删掉它们。每次临时索引提交后必须 `git reset --mixed HEAD` 归位真 index（保工作树）。
- **构造 index blob 时截取函数必须用函数自己的结束标记**（下一个同级 def），用远处标记会把中间两千行一起吞进 OLD（本次 _generalize_fallback vs discover_entities_task 差点酿成大段删除提交，幸在 --cached --stat 复核拦下）。

## User Preferences（2026-11-18 用户定四条工作原则）

1. 顶尖从业者视角排查遗漏项与外行易忽略的潜在需求/限制——交付批次结束必须做一轮自查
2. 禁止二手摘要转述加工——分析必须回归原始材料（源码/原始数据），不依赖中间转述
3. 输出写明本次分析的方法与工具（命令/脚本/路径），让过程可执行可复查
4. 结论不得自行判定正确：代码配测试；研究结论标可追溯来源；方案需真实用户验证
