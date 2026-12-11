# 统一平台 UI 文字层级与共享控件字号

状态：implemented
类型：feature
Owner：frontend/src/assets/css/base.css

## 问题

平台页面同时使用 15px 正文、14px Ant Design 默认字号，以及 9–52px 的页面局部字号；字重出现 450、550、650、680、750、800 等非系统字体稳定提供的档位。`PageHeader` 标题使用 16px 和 `--gray-2000`，内容页标题使用 22–52px 和 700/800，详情页标题使用 15px/700，空态同时存在 14px、18px 和 13px 三套。`--color-text-secondary/tertiary` 在浅色主题实际是 rgba 文本色，不是灰阶 token，和大量使用 `--gray-600/500` 的组件形成两套文本色来源。

结果是同一页面内的标题、label、按钮、列表、表格、标签和空态无法用一套语义解释；修改局部字号会同时改变固定高度面板和弹窗密度。右侧 B 方案原型只定义了实体树，树本身已落地为分类 13/600、实体 13/400、计数 11/500、草稿 10/600，但平台其余控件没有对应目标。

## 决策

### 实现方案

`frontend/src/assets/css/base.css` 拥有字号、字重、行高和语义文本色 token：

| 语义 | Token | 值 | 典型用途 |
|---|---|---|---|
| 展示 | `--type-display-size` | 32px | 首页 hero、登录品牌 |
| 内容页标题 | `--type-page-size` | 22px | 内容页 `h2`、指标值 |
| 页面头 | `--type-header-size` | 20px | `PageHeader`、管理页标题 |
| 分区/弹窗 | `--type-section-size` | 16px | 面板标题、弹窗标题、卡片组标题 |
| 卡片/正文 | `--type-card-size`、`--type-body-size` | 14px | 卡片标题、正文、常规表单 |
| 密集控件 | `--type-dense-size` | 13px | 表格正文、列表、label、按钮、页头副标题 |
| 辅助/表头 | `--type-meta-size` | 12px | 表头、辅助说明、时间、元信息 |
| 标签/计数 | `--type-caption-size` | 11px | 标签、计数、徽标、eyebrow |

字重只使用 `--type-weight-regular`（400）、`--type-weight-medium`（500）和 `--type-weight-semibold`（600）；行高使用 `--type-leading-tight`（1.35）、`--type-leading-snug`（1.5）和 `--type-leading-relaxed`（1.6）。文本色四层为 `--color-text`、`--color-text-secondary`、`--color-text-tertiary`、`--color-text-disabled`；浅色分别映射 `--gray-900/600/500/400`，`base.dark.css` 映射到深色灰阶。

`main.css` 把 `body` 设为 14px/1.6；`shared/model/theme.js` 把 Ant Design 的 `colorText*` 指向同一组语义文本色，并固定 `fontWeightStrong: 600`。`assets/css/antd.less` 统一 Ant 控件：按钮 13/500、small 12/500、large 14/500，表单 label 13/500，表格表头 12/500、正文 13/400，弹窗标题 16/600，标签 11/500，提示说明 12/400。`shared/ui/PageHeader.vue`、`InfoCard.vue`、`ResourceEmptyState.vue`、`ExtensionDetailLayout.vue`、`settings.less`、`extensions.less` 和 `factory-core/ui/factory-ui.less` 使用同一组 token；本次迁移覆盖的页面自绘标题、表格和空态不再保留 650/700/800 或 9–15.5px 的局部档位。

首页和登录页保留入口页例外：hero/品牌 32/600，副标题 15/400，分组 22/600，首页卡片 16/600；登录 label 13/500。B 树保持分类 13/600、实体 13/400、计数 11/500、草稿 10/600 和既有图标尺寸。文档正文、Markdown 预览、图表轴、装饰数字和 `EntityTree.vue` 新建实体行 12.5px 保留原值。`QualityReportView.vue` 补入 `factory-ui.less`，页面头、按钮和空态因此使用共享配方，不再回退到浏览器默认标题样式。

## 替代方案

- 只改 `PageHeader` 和几个共享组件：改动小，但页面自绘标题、表格和弹窗仍保留 9–52px 与 650/800，无法形成统一体系。
- 继续使用 15px 正文并让 Ant 保持 14px：能避免部分布局变化，但正文和控件继续出现半号差异，且与右侧原型的 14px 基准不一致。
- 引入完整设计系统或新 UI 组件库：能获得更完整的 token，但当前需求只是文字层级，新增依赖和迁移面不成比例。
- 把所有页面统一成 14px 正文和 12px 标签，不保留树、文档和图表例外：会破坏已验收的 B 树紧凑密度和文档可读性。
- 只增加新 token 而不迁移现有页面：新旧字号和文本色并存，后续修改无法判断哪个是当前事实。

## 后果

字号和行高变化会影响固定高度面板、弹窗、表格行和 768px 响应式布局；实现只在实测裁切时调整高度，不重构布局。`--color-text-secondary/tertiary` 从 rgba 改为灰阶会改变部分页面的对比度，浅色和深色真实页面已复查。

Ant Design 的 CSS-in-JS 可能覆盖全局 CSS，判定以真实页面 computed style 为准，不以静态声明为准。页面私有的 `font-family` 栈已删除，等宽区域统一使用 `--font-mono`；后续新增页面必须复用 token，不得重新引入 650/700/800 或 9–15.5px 的局部档位。右侧原型只覆盖树控件；若后续提供完整平台原型，需要替换目标表并重新验证。

## 验证

真实 Vite 页面（语义源 `frontend` 容器，宿主 `127.0.0.1:5175`）覆盖浅色和深色，读取 computed style 并截图：

- 入口与全局：首页、登录、`DomainFactoryView`、`GeneralOverviewView`、`EIA` 总览、`Agent`、`Workspace`、`AgentManage`、系统管理概览、用户管理、`Extensions`。
- 领域工厂：`RegulationLibraryView` 空态、`StandardGovernanceView`、`QualityReportView` 错误态、`DomainEntityBuilderView`、`ETL` 工作台。
- 关键结果：首页 hero 32/600、分组 22/600、卡片 16/600；PageHeader 20/600；内容页 `h2` 22/600；页面副标题 13/400；表头 12/500；表格/列表 13/400；按钮 13/500 或 small 12/500；标签 11/500；空态说明 13/400；登录品牌 32/600、表单 label 13/500；Extensions Skill 配置分区标题 16/600。
- `QualityReportView` 通过 `factory-ui.less` 使用共享配方：页面标题 22/600、副标题 13/400、按钮 12/500。缺少该配方时标题回退为浏览器默认 21/500、按钮缺少共享样式，作为负向案例检查。
- 深色：通过应用主题 store 的 `localStorage.theme=dark` 后重载，确认 Ant Design `darkAlgorithm` 与 CSS 变量同时生效。`RegulationLibraryView` 的 `h2` 为 22/600 `#fafafa`，副标题 13/400，空态 13/400，按钮 12/500，页面背景 `#141619`；侧栏非活动项为 `--gray-700`。
- 响应式：浏览器工具没有原生 viewport emulation，使用同源 iframe 把页面布局宽度设为 1440、1024、768，读取 `innerWidth`、`clientWidth` 和 `scrollWidth`，并缩放截图检查。三个宽度均无横向溢出；`RegulationLibraryView` 的 `h2` 保持 22/600，副标题 13/400，768 下页头按钮换行、副标题折行但布局完整。该方法验证真实 CSS 重排，但 iframe 不是产品运行时路径。

静态扫描：`frontend/src` 中 `450/550/650/680/700/750/800/bold/normal` 无匹配；`monospace/Monaco/Consolas/JetBrains/SFMono/Menlo/Courier` 字体栈已统一为 `var(--font-mono)`。未 token 化的字号包括入口页副标题 15px、设计规范允许的 14–15px 正文、装饰数字/图标（`BackgroundJobsDrawer` 28、`EtlWorkbench` 18 箭头、`SkillCardList/AttachmentTmpUploadModal/AgentArtifactsCard` 18 图标）和 B 树 `EntityTree` 12.5px；未纳入本次迁移的旧组件仍可能保留 15px 标题或正文，不属本次页面验收范围。

命令结果：

- `docker exec pisuan-typography-check pnpm run build` 通过（`tsc --project tsconfig.json` + Vite build，最终记录 `✓ built in 1m 53s`，exit 0）。
- `docker exec pisuan-typography-check pnpm run lint:check` 失败，仅剩 2 个既有 architecture 错误：`frontend/src/modules/eia-data/ui/DatasetStatsPanel.vue:323` 直达 `modules/dashboard/model/dashboardCharts`，`frontend/src/shared/lib/figurePreview.js:1` 依赖 `apis/image_urls`。这些导入行不属于排版迁移；`DatasetStatsPanel.vue` 的改动仅涉及字号/字重。
- `docker exec pisuan-typography-check pnpm run test:unit` 未完成。单实例运行到约第 105 项时容器反复出现 `ENOMEM: not enough memory, scandir ...`；已观察到的失败均为 `ENOMEM`，没有断言失败。该容器在此测试套件下的内存/文件系统限制未解除，不能把该次结果当作全量通过。
- `git -c core.whitespace=cr-at-eol diff --check -- frontend/src` 无输出。
- `python scripts/ci/verify_engineering_contracts.py` 报告 5 个既有后端错误（`regulation_library_router.py` 的 router/query builder 与 `domain_factory_service.py` 的 `get_user_data_dir`），均不属于前端排版迁移。
- `python -m unittest scripts.ci.test_verify_engineering_contracts` 运行 56 项，55 项通过，1 项 `test_decision_owner_symlink_cannot_escape_repository` 因 Windows 缺少创建符号链接权限失败（环境限制）。
- `node node_modules/vitepress/bin/vitepress.js build`（`docs`）通过，`build complete`，exit 0。

未验证：全量前端 unit 的最终通过状态；原生浏览器 viewport 1440/1024/768（用同源 iframe 代替）；后端测试未运行，因为变更只涉及前端，且当前 Compose 拓扑未启动 `api` 服务。验收截图位于临时浏览器目录，不随仓库提交。
