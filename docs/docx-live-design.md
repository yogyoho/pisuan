# docx 在线编辑工作区：设计与实现说明

> 目标：在 coalAgent 的 agent 对话页中，报告写作时同步打开 Word 编辑器，让用户实时看到 agent 写入的文字。
> 约束：现有功能不改动，新模块与原有 harness 保持松耦合，可整体摘除。

---

## 一、设计原则

### 1. 三条硬约束

| 约束 | 落实方式 |
| --- | --- |
| 不改现有功能 | 只改 1 个现有文件（`routers/__init__.py` 加 2 行注册），其余全部为新增文件 |
| 与 harness 松耦合 | 不复用 agent run 事件管线，另开独立 SSE 通道；工具默认不进任何 agent 白名单 |
| 可整体移除 | 删除 `extensions/docx_live/` 目录 + 撤回那 2 行注册，即可完全恢复原状 |

### 2. 为什么另开通道而不是复用现有事件流

现有 `run_worker` 的事件流有明确语义：一次 agent 运行的生命周期（`token`、`tool-started`、`done`）。文档增量不是运行事件，混进去会污染现有前端的状态机。

因此本方案用**共享文件系统**做进程间通道：

- agent 工具运行在 **worker 进程**
- 编辑会话的 HTTP/SSE 服务在 **api 进程**
- 两者共享 `/app/user-data` 卷（`docker-compose.yml` 已有该挂载）

worker 侧只往 `events.jsonl` 追加一行，api 侧轮询该文件并通过独立 SSE 推送。**不新增 Redis、不新增数据库、不改任何现有服务**。

---

## 二、分层结构

```
┌──────────────────────────────────────────────────────────────┐
│ 对话页 AgentChatComponent（+ 自动打开 watch）                  │
│   tool_calls 命中 docx_* 写入工具 → poll by-thread → 插入标签  │
└───────────────────────────┬──────────────────────────────────┘
                            │
┌───────────────────────────┴──────────────────────────────────┐
│ 前端：AgentPanel 的 docx 分支 + DocxLiveEditor.vue（新增）     │
│   iframe srcdoc 承载 HTML + 手写 SSE 消费 + 段落级高亮          │
└───────────────────────────┬──────────────────────────────────┘
                            │ GET /api/docx-live/by-thread/{tid}
                            │ GET /api/docx-live/{sid}/html
                            │ GET /api/docx-live/{sid}/events  (SSE)
┌───────────────────────────┴──────────────────────────────────┐
│ 路由：extensions/docx_live/router.py（新增）                   │
│   open / by-thread / state / html / snapshot / patch /         │
│   save / events                                                │
└───────────────────────────┬──────────────────────────────────┘
                            │
┌───────────────────────────┴──────────────────────────────────┐
│ 服务：service.py（操作原子化 + 快照 + 事件追加 + 线程绑定）     │
│ 操作：ops.py（python-docx 段落寻址）                           │
│ 存储：store.py（meta.json / snapshot.docx / events.jsonl）     │
│ 索引：threads.py（thread_id → session_id）                     │
└───────────────────────────┬──────────────────────────────────┘
                            │ 共享目录（跨进程）
┌───────────────────────────┴──────────────────────────────────┐
│ 工具：extensions/docx_live/tools.py（新增，默认不装载）         │
│   docx_write_section / docx_append_section /                   │
│   docx_read_outline / docx_replace_paragraph                   │
│   _ensure_session：三级回退（显式 → 线程绑定 → 懒建）           │
└──────────────────────────────────────────────────────────────┘
```

---

## 三、关键设计决策

### 决策 1：用「段落索引」定位，不用字符偏移

WorkBuddy 的腾讯文档内核用的是**全文 UTF-16 偏移**，因为它的编辑器有完整的文档模型可以保持坐标有效。而 `python-docx` 操作的是 OOXML 树，一个段落会被 `w:pPr`、书签、域代码切成多个 run，字符偏移极易算错。

因此本方案统一用 **段落索引 + 标题锚点**：

- `write_section(heading="1.1 项目概况")` → 按标题文本定位，覆盖该节正文
- `replace_paragraph(index=3)` → 按段落序号定位

段落索引在服务端 `DocxDocument` 与渲染的 HTML `data-p` 属性之间**严格一一对应**（已实测 0–9 对应 10 段），因此前端能精确高亮受影响的段落。

### 决策 2：事件只描述增量，不携带全文

一条事件形如：

```json
{"seq": 5, "type": "apply",
 "payload": {"op": "write_section", "touched": [3, 4, 5],
             "contents": {"3": "第一段…", "4": "第二段…"},
             "outline": [...], "paragraphs": 8, "word_delta": 62}}
```

只带受影响的段落文本，不带整篇。一份 2.8 万字的手册若每次全量推送，SSE 包会到 MB 级；增量后单条事件通常在 1 KB 以内。

### 决策 3：结构变动时整体重渲染，文字修改时局部更新

前端 `applyPatch` 的逻辑：

- `touched` 里的索引在 DOM 中**都能找到** → 只改这几段的 `textContent`，保住滚动位置
- 有索引**找不到**（说明段落数变了，DOM 已漂移）→ 重新拉 `/html` 整体渲染，再高亮

这是必要的，因为追加/删除段落会让后续所有索引平移，局部改会错位。

### 决策 4：工具默认不装载

工具通过 `@tool` 装饰器注册进全局表，但只有两种情况会被真正装载：

1. 某个 Agent 的 `context.tools` 显式列出工具名
2. 某个 Skill 的 `tool_dependencies` 声明依赖

已核实现有 agent 配置与内置 Skill 中**没有任何 `docx_*` 引用**，因此默认对现有 agent 零影响。

### 决策 5：会话由工具自己保证存在，前端不参与建会话

若把「打开编辑器」做成前端先 `POST /open` 再让 agent 写入，就会出现两个失败面：用户没开面板时 agent 写不进去、agent 先写时前端不知道写哪个文件。

因此把会话创建下沉到工具侧 `_ensure_session()`，三级回退（显式配置 → 线程绑定 → 懒建）。这样：

- agent 侧永不因缺会话失败，也不需要知道任何 id
- 前端只需在写入发生时凭 `thread_id` 反查，拿到就挂载
- 用户即使全程不打开面板，文档仍按节写进 `outputs/报告.docx`，随时点开就是最新全文

### 决策 6：自动打开的判定用「工具是否被调用」，不用配置

判断「这个 agent 会不会写文档」有多种做法：读 `config.context.tools`、读 Skill frontmatter、或看工具是否被调用。前两者要复刻后端的装配规则（Skill 依赖是运行时按激活状态注入的，前端拿不到完整真相），必然出现漏判或多判。

而**工具能被调用，本身就是装载成功的最强证据**。因此前端只 watch `tool_calls`，命中写入类工具就打开。零配置、零同步、不会假阳性。

---

## 四、文件清单

### 新增（可整体删除）

| 文件 | 行数 | 职责 |
| --- | --- | --- |
| `backend/package/pisuan/extensions/docx_live/__init__.py` | ~20 | 导出 |
| `.../docx_live/store.py` | ~220 | 会话目录、meta、快照、事件日志、文件锁 |
| `.../docx_live/ops.py` | ~210 | OOXML 段落读写与节定位 |
| `.../docx_live/service.py` | ~260 | 操作编排、快照更新、事件追加、落盘、线程绑定 |
| `.../docx_live/threads.py` | ~90 | thread → 会话 索引（自动打开的反查入口） |
| `.../docx_live/html.py` | ~130 | 渲染带 `data-p` 索引的 HTML |
| `.../docx_live/router.py` | ~245 | 8 个 HTTP 端点 + SSE |
| `.../docx_live/tools.py` | ~260 | 4 个 agent 工具（含三级会话回退） |
| `.../docx_live/bootstrap.py` | ~40 | 显式启用入口 |
| `web/src/apis/docx_live_api.js` | ~50 | 前端 API 封装 |
| `web/src/utils/docxLivePanel.js` | ~60 | 自动打开判定与线程轮询 |
| `web/src/components/DocxLiveEditor.vue` | ~410 | 编辑器组件 |
| `backend/scripts/docx_live_e2e.py` | — | 基础端到端测试服务 |
| `backend/scripts/docx_live_thread_e2e.py` | — | 线程绑定 + 三级回退验证 |
| `backend/scripts/docx_live_demo_page.py` | — | 浏览器演示页 |
| `backend/scripts/docx_live_verify.py` | — | 前端逻辑等价性验证 |
| `web/scripts/docx_live_panel_check.mjs` | — | 自动打开判定逻辑验证 |

### 修改现有（共 4 处，均为追加，删掉即回退）

| 文件 | 改动 |
| --- | --- |
| `backend/server/routers/__init__.py` | 2 行：注册 `/api/docx-live` 路由 |
| `backend/package/pisuan/agents/toolkits/__init__.py` | 7 行：try/except 导入以触发 `@tool` 注册（仅让工具出现在配置列表里，不装载） |
| `web/src/components/AgentPanel.vue` | 1 个 `docx` 分支 + 图标 + 2 个事件转发（不改 `AgentFilePreview` 任何逻辑） |
| `web/src/components/AgentChatComponent.vue` | 自动打开 watch、线程恢复、保存提示（不改 run 状态机） |

---

## 五、HTTP 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/docx-live/open` | 建会话。`doc_path` 为宿主机路径，文件不存在则建空白 |
| GET | `/api/docx-live/by-thread/{thread_id}` | 按对话线程查当前绑定的会话（自动打开用） |
| GET | `/api/docx-live/{sid}/state` | 大纲、段落数、`head_seq` |
| GET | `/api/docx-live/{sid}/html` | 带 `data-p` 索引的渲染 HTML |
| GET | `/api/docx-live/{sid}/snapshot` | 下载当前 docx 快照 |
| POST | `/api/docx-live/{sid}/patch` | 应用一次操作 |
| POST | `/api/docx-live/{sid}/save` | 落盘为真正 docx（原子替换） |
| GET | `/api/docx-live/{sid}/events?after=N` | SSE 增量流 |

### 支持的 op

| op | 参数 | 用途 |
| --- | --- | --- |
| `write_section` | `heading`, `body` | 覆盖已有节的正文（改稿） |
| `append_paragraph` | `text`, `heading_level` | 末尾追加段落/标题（新写） |
| `replace_paragraph` | `index`, `text` | 替换整段 |
| `insert_paragraph` | `index`, `text` | 插入段落 |
| `delete_paragraph` | `index` | 删除段落 |
| `replace_text` | `index`, `old`, `new` | 段内局部替换（跨 run 安全） |

---

## 六、接入对话页：配置了工具就自动打开

### 触发链路（端到端）

```
Agent 配置勾选 docx_append_section（或 Skill frontmatter 写 tool_dependencies）
        │
        ├─ 工具被装载 → 模型落笔调用
        │        └─ worker 进程：_ensure_session()
        │               1) configurable.docx_live_session（显式注入）
        │               2) 线程绑定表复用
        │               3) 都没有 → 在当前 Workdir/outputs/ 建"报告.docx"并绑定线程
        │        └─ 写入段落 → 追加 events.jsonl + 更新 snapshot.docx
        │
        └─ 前端 tool_call 事件到达
                 └─ 命中 docx_* 写入工具 → pollDocxSessionByThread(thread_id)
                         └─ GET /api/docx-live/by-thread/{thread_id}
                                 └─ 面板插入 docx 标签页并激活 → 编辑器挂载 → SSE 增量渲染
```

**为什么前端要轮询而不是直接拿 session_id**：工具在 worker 进程执行，前端只有 `thread_id`。两者之间没有顺序保证——`tool_call` 事件常常先于文件落盘到达，所以 `by-thread` 会短暂 404，需要 `attempts=12 / interval=800ms` 的退避重试（约 10 秒窗口）。会话建立是幂等的，重复查询没有副作用。

### 三级会话回退

| 优先级 | 来源 | 场景 |
| --- | --- | --- |
| 1 | `configurable.docx_live_session` | 上层编排显式指定文档，最精确 |
| 2 | 线程绑定表 `_docx_live/_threads/{thread_id}.json` | 该对话已经开过文档，复用同一会话（不重复建文件） |
| 3 | 懒建 | 首次落笔，按当前 Workdir 生成 `outputs/报告.docx` 并绑定 |

第 3 级是「配了工具就自动能写」的关键：agent 不需要知道任何 id，也不会因为缺会话而失败。文件名可用环境变量 `DOCX_LIVE_DEFAULT_FILENAME` 覆盖。

### 前端改动（4 处，均不改既有逻辑）

| 位置 | 改动 |
| --- | --- |
| `AgentPanel.vue` | 新增 `docx` 类型标签页 + `v-for` 渲染（**用 `v-show` 常驻挂载**，切到文件预览时 SSE 与滚动位置不丢） |
| `AgentPanel.vue` | 转发 `docx-saved` / `docx-error` 事件，面板本身不引 `message` |
| `AgentChatComponent.vue` | watch `tool_calls`，只对**写入类**工具触发（`docx_read_outline` 不弹出） |
| `AgentChatComponent.vue` | 切回旧线程时恢复编辑器标签（单次查询、不抢激活标签） |

关键取舍：

- **只读工具不触发**：`docx_read_outline` 也会出现在 tool_calls 里，但用户只是让 agent 看看结构，不该把面板顶出来。
- **按 thread 去重**：同一对话只在第一次写入时弹一次；`resetAgentPanelState()` 里清空，换对话后新线程能重新弹。
- **回填不抢占**：切回旧对话时若用户正在看文件预览，docx 标签插在标签栏里但不激活，避免打断阅读。

### 单独挂载组件（不用自动打开时）

```vue
<DocxLiveEditor
  :session-id="sessionId"      <!-- 已有会话：直接接管 -->
  :doc-path="docPath"          <!-- 或给源文件路径，由组件自行 open -->
  :title="title"
  :thread-id="threadId"
  compact
  @saved="({ doc_path }) => message.success(`已保存：${doc_path}`)"
/>
```


---

## 七、验证结果

### 后端

| 项目 | 结果 |
| --- | --- |
| HTML 段落索引与文档段落对齐 | 0–9 对应 10 段，严格一一对应 |
| SSE 事件顺序 | seq `[1,2,3,4,5,6,7]` 严格递增且无重复 |
| `touched` 索引可定位 | 全部命中，无悬空 |
| 并发写入 5 次 | 5 个唯一递增 seq，段落数正确累加 |
| 同节重写 | 该节旧内容被替换，后续节索引自动重排 |
| 落盘 | 8 段，Heading 1/2 与 Normal 样式完整保留，36 KB |
| 工具真实 runtime 执行 | 追加标题 + 正文 + 读大纲全部正确 |

### 前端

| 项目 | 结果 |
| --- | --- |
| ESLint | 通过，无告警 |
| 演示页 JS 语法 | `node --check` 通过 |
| 前端逻辑等价验证 | 6 段写入、7 事件、索引对齐、大纲 3 项层级正确 |
| 自动打开判定 | 12/12：只读不触发、写入触发、call_id 去重、线程级去重、轮询拿到晚建会话 |
| 生产构建 | `vite build` 通过（清 `dist` 被沙箱拦截，用独立 outDir 验证） |

### 后端（线程链路）

`scripts/docx_live_thread_e2e.py` 全 8 项通过：

| 步骤 | 断言 |
| --- | --- |
| 未绑定线程查 by-thread | 404 |
| 一级回退 | `configurable.docx_live_session` 直给即用 |
| 三级回退 | 无绑定时懒建会话并绑定线程 |
| 二级回退 | 同线程第二次调用复用同一会话，不新建 |
| by-thread | 返回 session_id / doc_path / 段落数 |
| 写入 | 两条写入后段落数 +2、`head_seq` 推进 |
| SSE | `opened` 与 `patch` 事件都收到 |
| 解绑 | session 不匹配时不误删；解绑后回到 404 |

### 松耦合

| 项目 | 结果 |
| --- | --- |
| 现有 agent/skill 是否引用 `docx_*` | 否，零引用（工具注册但默认不装载） |
| 现有文件改动 | 4 处，全部为追加，删掉即回退 |
| 独立 SSE 是否混入 run 流 | 否，完全独立前缀与通道 |

---

## 八、已知限制

1. **仅支持 .docx**。`.doc`（97-2003 二进制）打开会 400，需先转存。
2. **页眉页脚、分节符、目录域不参与渲染**。HTML 渲染只表达正文段落，这是「够用」而非「保真」的取舍；docx 快照本身完整保留这些结构，保存后不丢。
3. **表格暂以段落文本呈现**，未做表格渲染。
4. **手动 open 同一路径仍会新建会话**；自动链路已靠线程绑定去重，但前端「直接给 docPath」的挂载方式不做去重。
5. **自动打开有约 10 秒窗口**。若工具执行超过 10 秒才建会话，本次不会弹出，用户可从文件树点开或下次写入时补上。
6. **同一线程只自动弹一次**。用户手动关掉编辑器后，同一次对话内不再自动顶出（写入仍会在标签栏重建）。
7. Windows 上无法整体导入后端（依赖 `fcntl`、`os.O_DIRECTORY`），测试脚本已用 stub 绕过，生产 Linux 无此问题。

---

## 九、启动方式

```bash
# 基础端到端验证（会话/事件/落盘）
cd backend
PISUAN_USER_DATA_DIR="./.tmp/docxlibe-test" \
  .venv/Scripts/python.exe scripts/docx_live_e2e.py

# 线程链路验证（懒建会话/绑定/自动打开所需的 by-thread/SSE）
.venv/Scripts/python.exe scripts/docx_live_thread_e2e.py          # 起服务 :5098
.venv/Scripts/python.exe scripts/docx_live_thread_e2e.py check    # 另一进程跑断言

# 前端自动打开判定
node web/scripts/docx_live_panel_check.mjs

# 浏览器演示页
open http://127.0.0.1:5099/demo?session=<session_id>
```

---

## 十、阶段 2：正文可编辑与冲突保护（2026-12-04 已实现并实测）

### 写回协议

```
PATCH /api/docx-live/{sid}/paragraphs
body: { "edits": [{ "p": 3, "text": "新文本", "base_rev": 7 }], "by": "user" }
200 → { seq, op:"user_edit", by, touched, contents, revs, doc_rev, outline, paragraphs, word_delta }
409 → { detail: { message, conflicts: [{ p, text, rev }], doc_rev } }
```

- 乐观锁：每段一个版本号（revs.json：`{doc_rev, para:{段落索引: rev}}`），HTML 每段带 `data-rev`。
  用户提交 base_rev ≠ 服务端当前 rev → 整体拒绝（409），detail 带每段最新文本，前端据此恢复，不丢输入。
- 版本推进：文本级改动只推进被触碰段；结构性操作（insert/delete/write_section）索引漂移，
  全量重置所有段版本，使旧索引上的未提交编辑必然冲突（宁拒绝不写错位）。
- 旧会话无 revs.json → 全 0 版本，与旧 HTML 缺 data-rev 的前端默认值对齐，存量会话可直接编辑。
- agent 的 `apply()` 同样推进版本（事件带 `by:"agent"`），与用户编辑走同一把乐观锁。

### 编辑交互（DocxLiveEditor.vue）

- html.py 输出段落 `contenteditable`；点击段落直接改，Enter 提交（docx 段落=写作单元），粘贴强制纯文本。
- 失焦（focusout）时与 lastTexts（服务端已知文本）比对，有变化才提交。
- 用户正在编辑的段（focused）收到 agent patch → 跳过不打断，提交时由服务端版本检查兜底。
- 冲突恢复：409 → 该段刷新为最新文本 + 黄条提示（4s）+ 冲突闪烁动画。
- 撤销：Ctrl/Cmd+Z 弹出会话内撤销栈，经同一写回通道恢复 before 文本；文档重建时清空。
- AI 指令入口改为悬浮「AI」按钮（阶段 1 是单击段落，与编辑冲突）；按钮注入段落内，
  读正文时 clone 后摘除按钮，避免「AI」字样混入提交文本。

### 测试

- `backend/test/unit/extensions/test_docx_live_edit.py` 8 用例（容器内跑）：
  初始版本表 / 写回成功 / 过期冲突 / agent 写后冲突 / 结构性重置 / 空文本清段 / 非法参数 / state 带 doc_rev。
- 浏览器实测（会话 0d72ef2e…）：直接编辑写回（doc_rev 2）→ agent 编辑中并发改同段 →
  过期提交 409 自动恢复 → Ctrl+Z 撤销写回（seq 14）。
