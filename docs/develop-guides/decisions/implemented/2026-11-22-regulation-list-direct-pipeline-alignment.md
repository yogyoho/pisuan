# 决策记录：规范库加工列表对齐直连抽取口径

- 日期：2026-11-22
- 状态：已实现

## 问题

规范库加工切换为原文 PDF 直连抽取后，文档列表的「结构单元 / 表格 / 指标 / 核验分布 / 处理状态 / 最近加工」仍聚合旧 enrich 管线的数据源（`knowledge_chunks.tags`、`standard_indicators`、`regulation_enrich_runs`），与直连产物（`regulation_pdf_extract_jobs/pages/tables/indicators/clauses`）互不相通。实测 GB18599-2020：列表显示结构单元 9、表格 0、最近加工 16:05，而最新直连任务（22:44）实际产出候选页 13、表格候选 1、条款候选 49。

## 决定

- 列表产物列改为直连口径：候选页 / 表格候选 / 指标候选 / 条款候选，取值自该文件**最新一次成功（含部分成功）**的直连任务；重新抽取成功后旧计数被新任务取代（与「重新抽取」按钮语义一致）。
- 「核验分布」改为「候选审核」：该任务候选指标的 待核验 / 已发布 / 已丢弃 计数（`regulation_pdf_extract_indicators.status`）。
- 「处理状态 / 最近提取」改读该文件最新一次直连任务（任意状态）；从未抽取的文件状态为 `not_extracted`（页面文案「未提取」）。
- 汇总条同步：已抽取 = 最新状态为成功的文件数；候选指标 = 各文件最新成功任务指标候选之和。
- chunk 标签仅保留「已识别标准号」提示用途（`doc_codes` / 建议标准号回退），不再提供任何计数。

## 真实替代项

- 部分换源（只换表格/指标/状态，保留结构单元与核验分布旧列）：一行内新旧语义混杂，误导使用者，否决。
- 双轨并存（旧列保留 + 新列追加）：列数膨胀、信息冗余，否决。
- 历史累计聚合（跨任务求和）：与重新抽取替换语义冲突，否决。

## 后果

- `list_regulation_documents` 不再读 `standard_indicators` / `regulation_enrich_runs`；`run_status` 键集由 `not_extracted` + pdf 任务状态构成（`empty` / `indexed` 从该枚举移除）。治理端等其他消费方不受影响（各自读自己的端点）。
- 发布前旧 enrich 任务产生的列表数字（如结构单元 9）不再可见；若需旧口径回溯，查 `regulation_enrich_runs` 与 chunk tags。

## 验证

- 单元：`backend/test/unit/extensions/test_regulation_documents.py` 覆盖 直连计数映射、未提取文件归零、旧字段（`unit_count/table_count/table_roles/indicators/process_status`）从载荷移除的负向断言（2 passed）。
- 真实页面：GB18599-2020 行显示 13 / 1 / 0 / 49、审核 0/0/0，与该文件最新成功任务一致；未抽取文件显示「未提取」；chips 与汇总条按直连口径计数（全部 30 / 未提取 26 / 加工成功 4 / 候选指标 202）。
