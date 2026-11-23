# 标准规范原文直连抽取候选层

状态：implemented
类型：feature
Owner：backend/package/pisuan/extensions/regulation_library/pdf_direct_job_service.py

## 问题

原文直连抽取此前只停留在验证脚本和临时目录，没有持久 job、页/表/条款候选表，也没有 durable task、API、取消与失败收敛。验证结果无法治理，也无法安全扩展到 30 份标准。

## 决策

### 实现方案

新增独立候选层：`regulation_pdf_extract_jobs / pages / tables / clauses / indicators`。任务状态继续使用 canonical 枚举；每个 PDF + 引擎只允许一个 active job。`regulation_pdf_direct_extract` durable worker 从 MinIO 原文下载 PDF，按候选页调用指定 OCR 引擎，抽取 HTML 表格、条款和技术要求，并把页 Markdown、HTML 表格、条款正文、限值指标候选、页码、引擎和命中数写入候选层。机器结果只落候选层，`standard_indicators` 只能由管理员确认或修改后发布，发布行为使用 `source=pdf_direct` 和治理层状态 `reviewed`。API 提供管理员创建、列表、详情、取消与候选审查端点。

规范库加工页的主加工入口统一为原文 PDF 直连抽取：单行与批量按钮只创建 `pdf-extract` durable task，详情弹窗右侧改用最新直连任务表格、指标和条款候选，不再展示 chunk 富化产物。旧 chunk 富化 API 暂不删除；主页面不再提供调用入口。

## 替代方案

- 继续使用临时目录：无法治理、无法复查，也无法支持重试和取消。
- 绕过候选审查直接写入 `standard_indicators`：OCR/LLM 结果会未经人工核验进入 writer。
- 复用 chunk 加工 run：会把原文直连链路继续绑回分片质量，且状态语义混叠。

## 后果

直连抽取与现有规范富化链路解耦，能分别追踪失败原因和候选质量。候选层会保留 HTML、Markdown 和原文片段，存储增长可控但需要后续归档策略。表标题、跨页合并和字段语义仍属候选，进入 reviewed/authority 必须人工核验。

## 验证

- 真实 HTTP/PostgreSQL 覆盖创建、列表、取消和 canonical job 状态。
- worker 注册测试验证 handler、failure hook 和 cancel hook。
- 真实 PostgreSQL 覆盖候选指标确认、修改、丢弃与 `standard_indicators` 发布回读。
- PostgreSQL 回归覆盖 `limit` 表持久化后的候选指标行；该测试先后暴露并修复了表格插入缺少 `RETURNING id` 与页码绑定参数缺失两个缺陷。
- API 详情把 PostgreSQL `NUMERIC` 限值输出为有限数字，避免前端数字控件把值清空。
- 前端聚焦测试、生产构建与真实 Chrome 验证覆盖入口替换和详情四类候选；GB 3838-2002 详情渲染 202 条指标候选，控制台错误为 0。
- 四份代表 PDF 的直连抽取结果已验证，GB 3838 表格合并和 GB 18599 条款候选输出符合预期。
