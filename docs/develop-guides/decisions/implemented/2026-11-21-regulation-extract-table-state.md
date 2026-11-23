# 规范加工表格级执行状态

状态：implemented
类型：feature
Owner：backend/package/pisuan/extensions/regulation_library/enrichment_service.py

## 问题

规范加工此前只记录文档级结果，无法回答一份标准中有多少表成功、失败、跳过或冲突，也无法定位单表失败原因和原始表格。设计要求的 `regulation_extract_tables` 与 `partial_summary` 尚未形成闭环。

## 决策

### 实现方案

新增 `regulation_extract_tables`，以 `run_id + unit_no` 唯一定位一次加工中的表单元。表结构保存 chunk/file 来源、角色、解析行数、指标数、置信度、成功/失败/跳过/冲突状态、失败原因和原始表格。富化服务在处理每张表时生成表格级 execution；worker 在终态前调用幂等替换服务写入全部行，并同步把 `partial_summary` 更新为成功/失败/跳过/冲突数量。failed/skipped 表格支持管理员重试：服务重新分类并只替换该表的 enrich 指标/分类结果，expert 行不删除；retry 后按剩余状态把 run 收敛为 success/partial/failed/conflict。加工详情返回每个文件最近的表格状态；页面在结构化表格 Tab 顶部显示表格处理状态明细和重试操作。

## 替代方案

- 继续只在文档级 result 里存数量：无法定位单表失败，也无法支持后续失败表格重试。
- 失败立即中断整个文档：会丢失其他表格的成功结果，且无法按设计输出部分成功。
- 把状态写进 chunk tags：难以表达表格级生命周期、审计时间和失败原因。

## 后果

治理者可以区分“整文档失败”与“单表失败/跳过”，后续失败表格重试可基于该表状态实现。当前实现仍会在 extractor 抛出未捕获异常时整体失败；下一阶段需要在 per-table 错误边界和显式 `continue_on_table_error` 策略上继续收口。

## 验证

- `backend/test/integration/storage/test_regulation_extract_tables.py` 用真实 PostgreSQL 覆盖三次状态、幂等替换、原始表 JSONB 和 `partial_summary`。
- `backend/test/unit/extensions/test_regulation_enrich_worker.py` 验证 worker 在终态前把表格执行结果传给替换服务。
