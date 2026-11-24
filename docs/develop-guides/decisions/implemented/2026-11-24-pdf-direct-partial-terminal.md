# 决策记录：直连抽取单页失败隔离与 partial 终态（A2）

- 日期：2026-11-24
- 状态：已实现

## 问题

直连抽取的页级循环（表格/条款候选抽取）无失败隔离：单页抽取异常（如 OCR 超时、解析
失败）直接沿调用链抛出，整个任务经 `_converge_failed` 收敛为 failed 且**零产物落库**——
其余页的抽取成果全部丢失，重新抽取大概率复现同样失败。真实案例：GB36600-2018
（"This result object does not return rows" 整任务失败）。

## 决定

- **页级隔离**：`extract_pdf_file` 页级循环内单页表格/条款抽取失败只记入
  `report.errors`（消息含页码与原因）与新字段 `failed_pages`，继续处理其余页。
- **终态收敛**（`_terminal_status_for` 纯函数）：
  - 无失败 → success；
  - 有失败且有产物（表格或条款非空）→ **partial**（错误摘要逐条「；」连接写入
    `error_message`，任务卡片与详情可见）；
  - 有失败且零产物 → failed。
- `failed_pages` 进入任务 `result` JSON，为后续「失败页重试 / 重新识别此表」(B2) 提供
  定位数据；B2 的重识别 API 本轮不做。
- 表级指标抽取失败已有既有隔离（`_classify_and_extract_indicator_candidates` 逐表
  try/except 记 errors），本决定将其失败同样纳入 partial 收敛口径。

## 真实替代项

- 维持整任务 failed（现状）：单页失败丢弃全部产物，重抽不可自愈，否决。
- 失败页自动无限重试：失败模式多为确定性（解析超时），无限重试浪费算力；重试入口
  留给 B2 显式操作，否决本轮内做。

## 后果

- 部分成功的任务卡片会展示错误块（error_message 非空），运营可见哪些页需要关注。
- `DirectExtractReport` 新增字段（asdict 报告 JSON/report.json 落盘随之变化）。
- 「全部页都失败」收敛为 failed 而非 partial（零产物无 partial 语义）。

## 验证

- 单元：`test_pdf_direct_partial_terminal.py`——终态三分支（success/partial/failed）、
  仅条款产物也算 partial、页级隔离（第 2 页抛错，1/3 页照常产出，failed_pages=[2]，
  errors 含页码）（5 passed）。
- extensions 全量：168 passed。
