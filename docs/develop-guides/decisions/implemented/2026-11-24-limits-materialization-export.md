# 决策记录：直连发布限值物化到写作技能（C1 消费端链路）

- 日期：2026-11-24
- 状态：已实现

## 问题

规范库加工切换直连抽取 + 治理发布后，已核验限值行只落在 PostgreSQL（`standard_indicators`,
`source='pdf_direct'`、`review_state='published'`）。而写作消费端（coal-eia-writer）规则 5
只信任 `references/standards_index.json` 枚举（注册索引 + 核实标志，**不含限值数值**），
技能脚本纪律为纯 stdlib 零 DB/网络依赖。实测断链示例：GB18599-2020 直连抽取 + 治理后
DB 已有 5 条 published 限值行，写作端该标准仍写「需人工对照」——加工产出消费端不可见。

## 决定

- **方案 A（发布 → 物化限值文件）**：审核动作（单条 confirm/modify/discard 与批量）提交
  后，自动把该 doc_code 的**可断言限值集**物化为写作技能
  `references/limits/<norm_code(doc_code)>.json`（含 expert 权威行与人工核验行，排除丢弃
  与未核验行），git 链路沿用 refs 仓既有机制（commit_refs_export，未配置 REFS_REPO_WORKTREE
  时仅落技能文件）。
- 物化为**尽力而为**：审核事务已提交，物化失败仅告警并把错误信息放入审核响应
  （`materialization` 字段），不回滚审核结果。
- 批量审核按受影响 doc_code 去重逐个物化。
- SKILL.md 规则 5 措辞扩展：「已录入档限值」（limits 文件在册）可直接断言并标注来源标准。
- 治理服务关键字对 doc_code 支持 norm_code 归一宽松匹配（一并交付）。

## 真实替代项

- 会话工具 API 直查（实时读 DB）：写作端规则 5 需改写、生成确定性下降、离线场景失效；
  作为二期增强可叠加，本轮否决。
- 维持人工对照语义不变：数据断链持续，直连加工产出无法被消费，否决。

## 后果

- 技能 references 目录 schema 扩展（新增 `limits/` 子目录，每标准一文件）。
- 审核请求延迟略增（物化同步执行，含可选 git commit）。
- 丢弃已发布行会同步从 limits 文件移除（重新物化即更新）。
- 旧 enrich 管线的已核验行同样被物化覆盖（同一 doc_code 口径统一，语义无损）。
- 图谱写入（C2）不在本决定内，待消费路径确认后另议。

## 验证

- 集成（真实 PostgreSQL + 真实技能目录）：`test_limits_export.py`——只含 expert+发布行、
  排除丢弃/未核验、幂等（除时间戳）、空 doc_code 空态（2 passed）；
  `test_pdf_direct_indicator_review.py` 批量用例断言 `materialization` 与技能文件生成、
  用例结束清理（5 passed）。
- 真实页面：批量发布 4 条 → 「批量操作完成：发布 4 条」→ `references/limits/GB12402-2026.json`
  生成、表内状态翻转、治理快照已核验 0/122 → 0/126。

## 执行时序:核验同步 → 后台任务(2026-11-25)

单条/批量核验发布后触发的物化(数据库查询 + refs 仓 commit/push + 全技能树
传播,实测 ~48s)原以同步方式阻塞核验请求(单条确认实测 45-60s)。现改为:
核验事务提交后仅入队 limits_materialize 任务(task_registry 注册,handler
limits_export_service.run_limits_materialize),由 ARQ worker 后台执行。

- 触发时机不变:published/discarded 状态变更的 doc_code;导出幂等,重复
  触发无害;失败留 warning,可由下一次核验或重试自愈。
- 响应变化:核验响应不再返回 materialization 明细(前端本就未消费),仅
  返回入队事实。
- **compose 配套(B2)**:worker 服务补齐 refs-repo bind 挂载与
  REFS_REPO_WORKTREE/REFS_GITEA_PUSH_URL/GITEA_REFS_USER/GITEA_REFS_PASSWORD
  (与 api 同值),否则权威 git 链在 worker 静默降级为仅落技能文件。
- **worker command 调整(其他工作线改动,随本批一并生效)**:worker 启动
  从 watchfiles 热重载改为 `python -m server.worker_main` 直接运行——物化
  写盘涉及 /app/package 与技能目录,watchfiles 热重载会令 worker 在物化
  过程中自重启,恰好复现「事件循环阻塞」症状;直接运行后物化全程不重启。
- 已知边界:worker 容器需配置 REFS_REPO_WORKTREE/REFS_GITEA_* 才走完整
  git 链,否则按既有逻辑仅落技能文件(commit=None)。
