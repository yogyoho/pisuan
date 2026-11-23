# 标准规范加工页面重构设计

状态：implemented
类型：architecture
Owner：backend/package/pisuan/extensions/regulation_library/enrichment_service.py

## 1. 背景与问题

标准规范知识库保存标准原文的解析 chunk 和向量索引，可以支撑语义检索和原文阅读。标准规范加工在原文知识库之上建立结构化治理层，把“污染物 + 档位 + 时段 + 限值 + 单位”的精确查询、表格、条款、图谱关系和专家核验状态组织成写作可消费的数据。

当前通用域“规范库加工”页面已经具备文档列表、KB 绑定、同步加工、运行记录、结构单元表、PDF 预览、结构化表格和指标核验入口雏形。但它仍然把重点放在“加工动作”和“结果数量”上，缺少标准规范数据治理必须具备的质量闭环、失败恢复、人工核验和写作消费验证。

本设计将页面重新定位为“标准规范结构化治理工作台”：面向知识管理员和环评专家，负责把标准规范知识库中的原文 chunk 加工成可追溯、可核验、可被环评写作 agent 消费的结构化条款、限值指标和图谱关系。

### 1.1 当前质量基线

2026-11-20 使用容器内 Python + SQLAlchemy 查询 PostgreSQL 得到：

| 对象 | 当前值 |
|---|---|
| 标准规范文档 | 30 |
| 已索引文档 | 29 |
| 无 chunk 文档 | 1 |
| 标准规范 chunks | 1772 |
| 含 `doc_code` tag 的 chunks | 60 |
| 识别为 table 的 chunks/units | 29 |
| 识别为 `limit` 的表 | 0 |
| 有结构化 tag 的文档 | 5 |
| `standard_indicators` 行 | 667 |
| 其中 `source=enrich` | 667 |
| 其中已人工核验 | 0 |
| 加工运行 | 7 次成功 |

这说明当前加工链路可以识别部分结构单元和表格，但尚未形成关键限值表的稳定覆盖，也没有建立人工核验闭环。写作侧当前只应把结果视作候选，不能把未核验数据写成权威限值结论。

## 2. 系统全局定位

### 2.1 环评工程师逐段写作需要什么

环评工程师按段落写作时，需要的是一个闭环：

```text
定位段落
→ 获取章节结构和内容要求
→ 获取项目事实与监测/预测数据
→ 找适用标准和条款
→ 获取可计算限值
→ 写内容并引用来源
→ 合规检查
→ 人工审核
```

对应能力如下：

| 写作需要 | 负责模块/数据 |
|---|---|
| 章节树、小节、内容合同 | 环评写作技能内置 stage JSON 与脚本链路 |
| 项目事实、监测数据、预测结果 | 项目资料、知识工厂 ETL、用户确认数据 |
| 标准原文与上下文 | 标准规范知识库 / `query_kb` |
| 可精确查询的限值 | 标准规范加工产出的 `standard_indicators` |
| 条款和图谱关系 | 标准规范加工产出的 Neo4j `RegDocument / RegUnit / Indicator` |
| 工具调用 | Agent 工具层 / MCP 工具层 |
| 合规校验 | compliance-checker / 后续限值比对能力 |
| 人工审核 | 标准指标核验工作台和标准限值库 |

### 2.2 模块职责

| 模块 | 职责 | 不负责 |
|---|---|---|
| 标准规范知识库 | 保存标准 PDF 解析后的原文 chunk 和向量索引 | 保证限值行结构一致、自动数值比对 |
| 标准规范加工 | 把原文 chunk 结构化为条款、表格、指标、图谱关系，并管理运行和核验 | 替代标准原文知识库 |
| 标准限值库 | 专家维护和核验权威限值 | 从 PDF 自动抽取全部候选行 |
| 环评写作技能 | 按章节/段落组织写作，消费 stage JSON、项目数据和标准工具结果 | 直接读取治理页面或数据库 |
| MCP / Agent 工具层 | 将 `lookup_standard_indicator` 等能力稳定暴露给 agent | 直接承担数据治理 |

## 3. 页面定位

页面名称建议调整为：

> 标准规范加工与核验

目标用户以知识管理员和环评专家为主；环评工程师通过写作 agent 和工具间接消费治理后的结果。

页面应承载四类工作：

1. 查看标准文档及其结构化覆盖；
2. 启动、观察、诊断批量加工任务；
3. 核验候选条款、表格和限值指标；
4. 将可信结果暴露给写作工具，并跳转标准限值库继续治理。

## 4. 信息架构

```text
标准规范加工与核验
├─ 1. 文档总览
│  ├─ KB / 文件 / doc_code / doc_type
│  ├─ 最近加工时间与最近运行状态
│  ├─ 结构单元数 / 表格数 / 限值表数 / 指标行数
│  ├─ 核验分布：authority / reviewed / candidate
│  ├─ 状态：未索引 / 仅索引 / 排队 / 加工中 / 成功 / 部分成功 / 失败 / 冲突
│  └─ 操作：详情、查看原文、加工、重跑、进入核验
│
├─ 2. 批量任务
│  ├─ 选择多份标准文档
│  ├─ 创建异步批量加工任务
│  ├─ 查看进度、成功数、失败数、跳过数
│  └─ 取消或重试失败表格
│
├─ 3. 加工详情
│  ├─ 来源：PDF / chunk / 原文片段
│  ├─ 结构单元：章、节、条、表
│  ├─ 表格分类：limit / method / criteria / param / taxonomy / other
│  ├─ 抽取结果：候选指标、置信度、核验状态
│  ├─ 冲突与失败原因
│  ├─ 图谱写入结果
│  └─ 运行历史
│
├─ 4. 指标核验
│  ├─ candidate
│  ├─ reviewed
│  ├─ authority
│  ├─ 冲突处理
│  └─ 跳转标准限值库
│
└─ 5. 质量诊断
   ├─ 无 chunk 文档
   ├─ 有表格但未识别 limit
   ├─ candidate 长期未核验
   ├─ doc_code 缺失或重复
   └─ 写作工具空查/命中统计
```

## 5. 页面交互设计

### 5.1 页头

页头显示当前部署绑定的标准规范库和核心质量指标：

```text
标准规范加工与核验
KB：kb_xxx · 文档 30 · 已结构化 5 · 表格 29 · candidate N · authority M
[绑定设置] [批量加工] [质量报告]
```

未绑定 KB 时显示专属空态和“立即绑定”入口。绑定结果必须写入当前部署配置，不允许前端写死。

### 5.2 文档列表

列表对外只展示一套文档处理状态；数据产物统计与运行状态在服务内部保留，但不再要求用户理解两套枚举。

#### 文档处理状态

| 状态 | 判定 |
|---|---|
| `empty` | 文件没有 chunk |
| `indexed` | 有 chunk 但未加工 |
| `queued` | 已创建异步任务 |
| `running` | 任务执行中 |
| `success` | 全部可处理表格成功 |
| `partial` | 部分表格成功，部分失败 |
| `failed` | 整体失败 |
| `conflict` | expert、doc_code 或来源冲突 |
| `canceled` | 用户取消 |

该状态由 `run_status` 直接投影：无运行时按 chunk 存在性返回 `empty / indexed`；有运行时直接返回运行枚举。

#### 指标核验状态

| 状态 | 判定 |
|---|---|
| `none` | 没有指标行 |
| `candidate` | 只有机器候选 |
| `reviewed` | 存在人工核验候选 |
| `authority` | 存在专家权威行 |
| `conflict` | 多来源或专家/机器冲突 |

#### 列表字段

| 字段 | 说明 |
|---|---|
| 规范文档 | 文件名和 `file_id` |
| KB | 当前绑定知识库 |
| doc_code | 已抽取标准号；缺失标红 |
| doc_type | 标准类型 |
| 最近加工时间 | 优先 `finished_at`，无则 `started_at` |
| 结构单元数 | clause / table 总数 |
| 表格数 | 识别到的表 |
| 限值表数 | `table_role=limit` 的表 |
| 指标数 | `standard_indicators` 关联行 |
| 核验分布 | authority / reviewed / candidate |
| 运行状态 | latest run 或批量任务状态 |
| 操作 | 详情、查看原文、加工、重跑、核验 |

### 5.3 列表操作

| 操作 | 条件 | 行为 |
|---|---|---|
| 详情 | 任意文档 | 打开加工详情 |
| 查看原文 | PDF 可访问 | 打开或下载原始 PDF |
| 加工 | 有 chunk 且能解析 doc_code | 创建异步任务 |
| 重跑 | 已加工文档 | 创建新 run；专家行受保护 |
| 批量加工 | 勾选多份文档 | 创建一个批量任务 |
| 进入核验 | 有候选/冲突指标 | 打开指标核验过滤器 |

## 6. 加工详情设计

详情应从轻量 modal 升级为子页面或宽 modal，宽度不低于 1100px。

### 6.1 概览区

展示：

| 区块 | 内容 |
|---|---|
| 标识 | doc_code、doc_name、doc_type |
| 状态 | latest run 状态 |
| 时间 | started_at / finished_at |
| 运行人 | started_by |
| 结果统计 | 结构单元、表格、限值行、图谱节点、关系 |
| 失败原因 | status 为 failed/conflict 时必须展示 |

### 6.2 来源原文

每条结构化结果都必须能回到来源：

| 字段 | 说明 |
|---|---|
| chunk_id | 知识库 chunk ID |
| chunk_index | chunk 顺序 |
| 原文片段 | 至少展示上下文若干行 |
| PDF 预览 | 原始 PDF |
| 页码/锚点 | OCR 或解析可提取时展示 |
| file_id | 当前 KB 文件 |

### 6.3 结构单元表

| 字段 | 说明 |
|---|---|
| # | 序号 |
| unit_no | 条款号或表号 |
| unit_type | clause / table / chapter |
| parent_unit | 上级结构 |
| title | 条款或表标题 |
| table_role | limit / method / criteria / param / taxonomy / other |
| chunk_id | 来源 chunk |
| 状态 | 已识别 / 低置信 / 冲突 |

### 6.4 表格抽取结果

表格必须按表分组，不应只展示扁平行。

```text
表1 环境空气污染物基本项目浓度限值
├─ role: limit
├─ status: success
├─ row_count: 24
├─ confidence: high
├─ source_chunk: file_xxx_chunk_5
└─ 核验候选行
```

每个表格可展开查看：

| 字段 | 说明 |
|---|---|
| 原始行 | 解析出的原始表格行 |
| 候选指标行 | LLM 抽取结果 |
| 核验状态 | candidate / reviewed |
| 错误 | 未抽取或抽取失败原因 |
| 操作 | 确认、修改、丢弃 |

#### 6.4.1 当前实现投影：结构化表格 Tab

当前页面把表格执行状态、限值行和分类编码行收敛到一个“结构化表格” Tab，这是过渡实现；上方目标形态仍是按表展开并回看原始行。该 Tab 不在前端发明数据，只投影下列三个语义 Owner：

| 区域 | 数据来源 | 展示内容 |
|---|---|---|
| 表格处理状态 | `GET /api/regulation-library/documents/{file_id}/detail` 返回的 `extract_tables`；持久 Owner 是 `regulation_extract_tables` | 每个 `unit_no` 最近一次执行的 `unit_no / title / table_role / row_count / indicator_count / status / error_message / run_id`；failed 或 skipped 显示重试入口 |
| 限值表 | 同一详情接口返回的 `indicators`；持久 Owner 是 `standard_indicators` | 因子、指标、限值、单位、条件和 `expert / reviewed / candidate` 层级；已 discarded 或 unresolved conflict 行不进入该列表 |
| 分类编码表 | `GET /api/regulation-library/taxonomy/rows`；持久 Owner 是 `eia_taxonomy_rows` | 代码、名称、上级、来源表和含义，支持前端关键词过滤 |

`other / unclassified` 表不计入上述两类结构化结果，只在当前 Tab 底部给出数量提示；其结构识别记录来自 chunk tags 投影的 `table_roles`。表格执行状态由 worker 在终态前写入，重试 API 只替换对应 `run_id + unit_no` 的结果。若某个 `unit_no` 的实际抽取内容为空，这里必须显示空态，不能保留手工注入或过期验证数据。

### 6.5 图谱写入结果

| 字段 | 说明 |
|---|---|
| RegDocument | 标准文档节点 |
| RegUnit | 条款/表格节点 |
| Indicator | 指标节点 |
| 成功写入 | 数量 |
| 失败写入 | 数量 |
| 冲突 | doc_code / unit_no 冲突 |
| 查询入口 | 跳转图谱视图 |

## 7. 指标核验设计

### 7.1 指标层级

| 层级 | 来源 | 写作策略 |
|---|---|---|
| `authority` | 专家手工录入或专家确认 | 可直接写结论 |
| `reviewed` | enrich 抽取且人工核验 | 可引用，标注“已核验候选” |
| `candidate` | enrich 抽取且未核验 | 只能提示“需人工对照”，不能下结论 |

### 7.2 核验操作

| 操作 | 说明 |
|---|---|
| 单行核验 | 确认数值、单位、条件正确 |
| 整表核验 | 同一表下全部候选行核验 |
| 修改后核验 | 修改限值、单位、条件后再核验 |
| 丢弃候选 | 标记错误，不删除原始审计记录 |
| 批量核验 | 同表、同污染物或同档位批量处理 |
| 冲突处理 | expert / enrich / 多版本冲突必须人工裁决 |

### 7.3 核验表单

| 字段 | 必填 | 说明 |
|---|---|---|
| doc_code | 是 | 标准号 |
| unit_no | 是 | 表号或条款号 |
| pollutant | 是 | 污染物或因子 |
| metric | 是 | 指标含义 |
| limit_value | 是 | 限值 |
| unit | 是 | 单位 |
| condition | 否 | 适用条件 |
| category | 否 | 类别或档位 |
| period | 否 | 时段 |
| source_ref | 否 | 原文依据 |
| note | 否 | 专家说明 |

## 8. 批量任务设计

当前同步 enrich 在大文档和长表格场景下容易超时。页面重构后应支持异步批量任务。

### 8.1 任务状态

```text
queued → running → success / partial / failed / canceled
```

### 8.2 任务粒度

| 层级 | 说明 |
|---|---|
| job | 一次批量加工 |
| document_task | 一份标准文档 |
| table_task | 一张表格 |
| row_result | 指标或分类行 |

### 8.3 任务行为

| 行为 | 规则 |
|---|---|
| 创建任务 | 校验 KB 绑定、chunk 存在、doc_code 可解析 |
| 并发控制 | 同一 `kb_id + doc_code` 禁止并发加工 |
| 进度 | 按 document_task / table_task 汇总 |
| 取消 | 只在未开始的 table_task 上生效 |
| 重试 | 只重试 failed/skipped table_task |
| expert 保护 | 存在 expert 行时整体 conflict，不覆盖专家数据 |

## 9. 后端与 API 设计

### 9.1 API 总览

保留现有文档列表、KB 绑定、详情、指标查询、核验和手工标准接口。新增或调整：

```http
GET  /api/regulation-library/overview
GET  /api/regulation-library/documents
POST /api/regulation-library/jobs
GET  /api/regulation-library/jobs/{job_id}
POST /api/regulation-library/jobs/{job_id}/cancel
GET  /api/regulation-library/documents/{file_id}/detail
GET  /api/regulation-library/indicators
POST /api/regulation-library/indicators/{id}
POST /api/regulation-library/indicators/verify
POST /api/regulation-library/indicators/unverify
GET  /api/regulation-library/quality/report
```

### 9.2 文档列表过滤

支持参数：

```text
keyword
doc_code
doc_type
process_status
run_status
has_limit_table
verified_state
page
page_size
```

返回字段必须包含：

```json
{
  "bound": true,
  "kb_id": "kb_xxx",
  "items": [],
  "total": 0,
  "summary": {
    "documents": 30,
 "status_counts": {
   "empty": 0,
   "indexed": 0,
   "queued": 0,
   "running": 0,
   "success": 0,
   "partial": 0,
   "failed": 0,
   "conflict": 0,
   "canceled": 0
 },
    "tables": 29,
    "limit_tables": 0,
    "indicator_rows": 667,
    "verified_rows": 0
  }
}
```

### 9.3 批量任务请求

```json
{
  "kb_id": "kb_xxx",
  "file_ids": ["file_a", "file_b"],
  "options": {
    "skip_expert_conflict": true,
    "continue_on_table_error": true
  }
}
```

返回：

```json
{
  "job_id": "job_xxx",
  "document_tasks": 2
}
```

## 10. 数据模型设计

### 10.1 `regulation_enrich_runs` 增强

已有字段保留，新增：

| 字段 | 类型 | 说明 |
|---|---|---|
| `task_id` | varchar(64) | 异步任务 ID |
| `stage` | varchar(32) | parse / classify / extract / graph / publish |
| `progress` | integer | 0–100 |
| `processed_tables` | integer | 已处理表格 |
| `total_tables` | integer | 总表格 |
| `input_hash` | varchar(128) | 文件/chunk 内容指纹 |
| `canceled_at` | timestamptz | 取消时间 |
| `cancel_reason` | text | 取消原因 |
| `partial_summary` | jsonb | 成功 / 失败 / 跳过统计 |

### 10.2 新增 `regulation_extract_tables`

用于记录每张表的处理状态：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | bigint | 主键 |
| run_id | varchar(32) | 加工运行 |
| kb_id / file_id | varchar | 来源 |
| chunk_id | varchar(128) | 来源 chunk |
| unit_no | varchar(64) | 表号 |
| title | text | 表标题 |
| table_role | varchar(32) | limit / method / criteria / param / taxonomy / other |
| row_count | integer | 解析行数 |
| indicator_count | integer | 抽取指标数 |
| confidence | numeric | 置信度 |
| status | varchar(32) | success / failed / skipped / conflict |
| error_message | text | 失败原因 |
| raw_table | jsonb | 原始表格 |
| created_at / updated_at | timestamptz | 时间 |

该表让页面能回答：

> 这份标准有 12 张表，其中 8 张识别为 limit，7 张抽取成功，3 张失败，2 张需要人工处理。

## 11. 质量门与验收

### 11.1 抽取质量

| 指标 | 目标 |
|---|---|
| 高频限值标准覆盖率 | 100% 尝试加工 |
| HTML 表格识别率 | ≥95% |
| limit 表分类人工抽检准确率 | ≥90% |
| 指标行人工抽检准确率 | ≥90% |
| 关键字段完整率 | doc_code / unit_no / pollutant / limit_value / unit ≥95% |
| 冲突悬置数 | 0 |

### 11.2 写作链路验收

至少验证以下真实段落场景：

| 场景 | 验证内容 |
|---|---|
| 环境空气 | 查 SO₂ / NO₂ / PM10 限值 |
| 地表水 | 查 III 类水指标限值 |
| 地下水 | 查 III 类水指标限值 |
| 噪声 | 查昼间 / 夜间限值 |
| 污水排放 | 查一级 / 二级 / 三级标准 |
| 煤炭工业污染 | 查采煤废水 / 选煤废水限值 |

写作 agent 只允许：

| 层级 | 写作策略 |
|---|---|
| `authority` | 直接写结论 |
| `reviewed` | 引用并标注“已核验候选” |
| `candidate` | 标注“需人工对照”，不下结论 |
| 无结果 | 明确说明未查到，禁止编造 |

### 11.3 真实用户验证

至少邀请以下角色确认：

| 角色 | 验证问题 |
|---|---|
| 环评工程师 | 写段落时是否更容易找到标准依据 |
| 环评专家 | 候选行是否便于核验和纠错 |
| 知识管理员 | 批量加工是否可控、失败是否可解释 |
| Writer Agent 用户 | `lookup_standard_indicator` 是否减少限值编造 |

## 12. 测试计划

| 层级 | 测试 |
|---|---|
| 单元 | doc_code 解析、状态汇总、运行状态过滤、专家行保护 |
| 服务 | run 创建、并发冲突、成功/失败/冲突收敛、30 分钟 pending 超时收敛 |
| 集成 | 真实 PostgreSQL run/detail 查询；真实 Neo4j 图谱节点和关系 |
| API | 未登录 401、非管理员 403、KB 不匹配 400、任务创建 202、任务详情 200 |
| 前端 | 列表筛选、详情 tab、状态 pill、空态、加载态、错误态 |
| 浏览器 | 真实页面截图、console errors 为空、绑定/筛选/详情/核验操作可用 |
| 用户 | 环评专家按 GB 3838 / GB 8978 / GB/T 14848 至少核验一批候选行 |

## 13. 非目标

| 非目标 | 原因 |
|---|---|
| 删除标准规范知识库 | 原文和向量检索仍是合规审查的基础 |
| 让 writer 直接读取治理页面或数据库 | 应通过 Agent 工具/MCP 稳定暴露 |
| 自动替代环评专家判断 | 未核验数据不能成为法定限值结论 |
| 一次性处理全部 30 份标准作为页面上线条件 | 应按标准优先级和抽检质量分批推进 |
| 引入新的向量库 | 继续复用当前标准规范知识库和 chunk 体系 |

## 14. 分阶段实施

| 阶段 | 内容 |
|---|---|
| 阶段 1 | 文档列表、运行状态筛选、详情、原文预览和表格化结果 |
| 阶段 2 | 异步批量加工、任务进度、取消、失败重试 |
| 阶段 3 | 指标核验工作台、candidate → reviewed 闭环 |
| 阶段 4 | 专家权威行治理、冲突处理、标准限值库跳转 |
| 阶段 5 | 质量诊断、writer 命中率、真实用户验收 |

