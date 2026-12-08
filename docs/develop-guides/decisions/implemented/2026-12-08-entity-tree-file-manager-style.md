# 实体构建器树节点采用文件管理器式分类

状态：implemented
类型：feature
Owner：frontend/src/modules/domain-factory/ui/entity/EntityTree.vue

## 问题

实体构建器的左侧树同时承载域分类、实体和新建入口。默认树节点只显示文本，分类与实体靠缩进区分，层级和当前选中对象不够明确；分类计数、折叠箭头和新建入口的视觉权重也不稳定。搜索无结果时树保持空白，用户无法判断是没有数据还是没有匹配项。窄屏下固定两栏会把右侧编辑区压到难以填写。

## 决策

### 实现方案

`useEntitySchemas.js` 为分类、实体和新建行分别生成 `entity-tree-domain`、`entity-tree-entity`、`entity-tree-new` 类；新建行标题是「新建实体」，加号由图标表达。`EntityTree.vue` 根据这些类渲染文件管理器式树：

- 分类使用 `Folder`，展开时使用 `FolderOpen`；标题 600 字重，右侧显示 `(count)`（分类下全部实体数，不随搜索变化），行高 34px。
- 实体使用 `Box`，标题常规 400 字重，行高 32px；选中时标题 600 字重，内容行铺满 `--main-50`，左侧使用 2px `--main-500` 内嵌条，标题和图标分别使用 `--main-700` 和 `--main-600`。
- 非叶子节点使用常驻的 `ChevronRight` 切换图标，展开时旋转 90 度；隐藏 a-tree 默认缩进，实体与新建行共享一条位于左侧 9px 的纵向导轨，树区使用细滚动条。
- 新建行使用 17px 虚线圆形 `Plus` 图标（略宽于实体图标，作为新增入口的强调），默认使用中性灰，悬停时标题和图标切换到主色；点击后由页面进入空草稿，不保留树选中态。
- 删除入口是带实体名 `aria-label` 的真实 `<button>`，在实体行悬停或按钮获得焦点时出现；隐藏时 `pointer-events: none` 不可点击。删除确认仍由页面统一处理引用影响面，树内不弹确认。
- 搜索使用过滤后的树数据；命中片段用 `<mark>` 高亮。无匹配项时显示「未找到匹配实体」，没有分类数据时显示「暂无分类数据」。
- 视口宽度不超过 960px 时，实体构建器改为树在上、编辑区在下的单栏；左栏宽度占满容器并限制最大高度 320px，树在左栏内滚动。961px 及以上保持左右两栏。单栏响应式规则位于 `frontend/src/pages/DomainEntityBuilderView.vue`。

## 替代方案

- 保留 a-tree 默认切换图标和纯文本标题：实现最少，但分类、实体和新建入口缺少稳定识别符，长名称和选中对象也更难扫描。
- 分类和实体都使用文件夹图标：会混淆「容器」和「实体」两类对象，也削弱新建入口的独立语义。
- 只把加号留在标题文本中：文本会随搜索和省略逻辑一起变化，图标与非文本入口分离后更稳定。
- 在树内增加删除确认：与页面现有的引用影响面确认重复，用户会在同一动作上看到两次阻断。
- 仅在 768px 以下改为单栏：800 至 960px 时侧栏仍会挤压编辑区，表单字段已经难以保持可读。
- 搜索无结果时保留空白树：用户无法区分加载失败、无数据和筛选无命中。

## 后果

分类和实体的视觉语义依赖节点数据上的 `entity-tree-*` 类；缺少对应类时会退化为分类图标与基础行样式，缺少子级缩进、导轨和专用字重，可能把实体误判为分类。树的折叠、搜索和选中态仍是前端视图状态，不改变实体、分类或删除的持久化契约。搜索过滤不会强制展开用户已折叠的分类；匹配实体位于折叠分类内时，分类本身保留，用户需要展开后查看。960px 断点按当前工作区侧栏宽度确定，改变全局侧栏宽度或页面外壳时需要重新检查。窄屏左栏的 320px 最大高度会隐藏超出部分，用户需要在树内滚动；编辑区保持可读宽度。

## 验证

使用临时 Playwright 固定 API fixture 在真实 Vite 页面回放 3 个分类、6 个实体和每个分类的新建行；61 项断言覆盖图标与文件夹开合、34px/32px 行高与行内容区、实体内容 20px 缩进与图标对齐、9px 纵向导轨、折叠箭头、选中背景和内嵌条、长名称省略与原生 tooltip、搜索过滤与高亮、无结果空态与无分类数据空态、新建行默认中性色和悬停主色、删除按钮的 `aria-label`/隐藏不可点击/悬停与焦点显示、960/961 断点、1440/1024/768 响应式、浅色/深色主题，以及没有未声明的 API 请求、控制台错误或页面错误。临时 fixture 文件名为 `verify-entity-tree.cjs`，在 fixture 目录执行 `node verify-entity-tree.cjs`；该文件位于工作区外，不随仓库提交。验收截图位于临时目录，文件名为 `entity-tree-1440-light.png`、`entity-tree-1024-light.png`、`entity-tree-768-light.png`、`entity-tree-1440-dark.png`、`entity-tree-1024-dark.png` 和 `entity-tree-768-dark.png`。

`docker exec pisuan-verify-frontend pnpm exec eslint src/modules/domain-factory/ui/entity/EntityTree.vue src/modules/domain-factory/model/useEntitySchemas.js src/pages/DomainEntityBuilderView.vue` 通过。`pnpm run build` 通过，包含 `tsc --project tsconfig.json` 和 8236 个模块的 Vite 构建。`docs` 的 VitePress build 通过，`git -c core.whitespace=cr-at-eol diff --check` 通过。全量 `pnpm run lint:check` 仍因未改动的 `frontend/src/modules/eia-data/ui/DatasetStatsPanel.vue:323` 和 `frontend/src/shared/lib/figurePreview.js:1` 的既有模块边界错误失败。全量 `pnpm run test:unit` 在容器内执行 1292 项，1288 通过、4 失败：`chatThreadsStore.test.js` 和 `threadCreation.test.js` 因 `ENOMEM` 失败；`frontendAuthBoundary.test.js` 和 `humanApprovalModal.test.js` 的断言失败文件不在本次 diff 中，但基线未确认（Not verified），未作为本次验收通过依据。`python -m unittest scripts.ci.test_verify_engineering_contracts` 执行 56 项，55 项通过，1 项因 Windows symlink 权限失败（环境限制，Not verified）。`verify_engineering_contracts.py` 仍报告未改动 backend 代码中的 5 处既有错误（2 个文件）。实体树没有仓库内的专门单元测试；本次真实页面验证由临时 Playwright fixture 完成。
