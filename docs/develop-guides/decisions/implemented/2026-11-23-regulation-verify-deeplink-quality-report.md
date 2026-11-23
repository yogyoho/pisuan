# 决策记录：规范库加工核验深链与质量诊断报告

- 日期：2026-11-23
- 状态：已实现

## 问题

对照原型（prototype/regulation-library-processing.html）盘点缺口后，用户裁定本轮实现两项：

1. 文档总览行操作缺「核验」入口——用户无法从列表一步到达该文档的候选指标核验；治理页关键字为精确子串匹配，直连任务的归一 doc_code（GB3838-2002）匹配不到注册表书写格式（GB 3838-2002）。
2. 原型第⑤屏「质量诊断报告」完全未实现——覆盖度、限值表识别、候选审核进度与问题清单无处可查。

## 决定

- 行级「核验」：有候选指标（`metrics.indicators > 0`）时可用，跳转 `/domain-factory/general/standard-governance?doc_code=<doc_code>`；治理页 `onMounted` 读取 `route.query.doc_code` 填入关键字过滤。
- 治理关键字匹配新增 doc_code 宽松比较：经 `norm_code` 归一（去空格）后包含比对，命中归一格式与标准书写两种格式；标题/污染物等仍走原子串匹配。
- 新增 `GET /api/regulation-library/quality/report`（admin）：KPI 取直连口径——文档覆盖（最新任务成功含 partial 的文件数/总文件数）、限值表覆盖（最新成功任务中 limit 角色表/全部表候选）、已核验比例（published/候选总数）、长期未核验候选（candidate 超 7 天，阈值常量 7 天）与 doc_code 冲突（最新成功任务同 doc_code 归属多文件）。
- 问题清单五组：未抽取文档、失败/冲突文档、未识别为限值表的候选（采样上限 50）、长期未核验候选（采样 50）、doc_code 冲突；全部可追溯到文件/任务/候选行。
- 新页面 `/domain-factory/general/quality-report`（`QualityReportView.vue`），侧边栏「数据与工具」组加「质量报告」入口，规范库加工页头部加同名按钮；导出为前端 JSON 下载。
- 图谱类 KPI（节点/关系/待裁决冲突）不纳入本报告：直连管线不写图谱，旧 enrich 图谱写入已随管线退役；待裁决冲突属治理页职责。
- 效率卡点 A1（同日实现）：新增 `POST /pdf-extract/indicators/batch-review`（admin）批量确认/丢弃候选；服务层重构为 `_apply_indicator_review` 事务内核心 + `review_pdf_extract_indicators_batch` 批量封装——单行失败不阻塞整批（failed 明细）、已处理行计 skipped、同事务一次提交；批量按抽取原样发布，不支持逐行改值（modify 仅限单条路径）；批量行强制归属当前绑定 KB。治理页「原文候选审查」候选表加多选与 批量发布/批量丢弃 操作条，成功后刷新候选、任务列表与治理快照。

## 真实替代项

- 质量报告页保留图谱 KPI（恒为 0，误导），否决。
- 行级核验直接在列表页内嵌审核弹窗（与治理页职责重叠、双入口写同一存储），否决，维持治理页单 Owner。

## 后果

- 治理快照关键字行为变化：原先 `GB3838-2002` 匹配 0 行，现在可命中 `GB 3838-2002`；标题等字段匹配语义不变。
- 质量报告的「长期未核验」阈值固定 7 天（常量），未做配置化。

## 验证

- 单元：`backend/test/unit/extensions/test_quality_report.py`（KPI 聚合、冲突清单、空库零比率，4 passed）。
- 集成（真实 PostgreSQL）：`backend/test/integration/storage/test_pdf_direct_indicator_review.py` 新增批量用例——发布+跳过已处理、丢弃+跨库候选计入 failed 明细、空列表/非法动作拒绝（4 passed）。
- 真实页面：质量报告页渲染真实数据（文档覆盖 4/30 13%、限值表覆盖 3/13 23%、未识别限值表候选 10 等）；GB3838-2002 行「核验」→ 治理页 `?doc_code=GB3838-2002`，关键字过滤命中「标准 1 / 限值行 207 / 候选 85」；治理页勾选 4 条候选批量发布，返回「发布 4 条」，表内状态翻转、治理快照已核验 0/122 → 0/126。
- eslint / web build 通过；`py_compile` 通过。
