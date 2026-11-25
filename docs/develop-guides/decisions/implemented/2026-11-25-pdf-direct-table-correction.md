# 决策记录:候选表格人工修正(table_html 不可变 + corrected_html 白名单编辑)

- 日期:2026-11-25
- 状态:已实施
- 范围:规范库加工页详情对话框「表格候选」;`regulation_pdf_extract_tables`

## 问题

原文 PDF 直连抽取的表格候选以 OCR/解析产出的 `table_html` 渲染,单元格合并
(rowspan/colspan)与文字内容可能不准确。用户需要手工修正,否则:
1. 阅读层呈现错误的表格结构;
2. 从表格解析出的指标候选行继承错误(错行/错列/错合并)。

## 决定

1. **原始产物不可变**:`table_html` 只读保留为原文证据;人工修正写入新增的
   `corrected_html`(幂等迁移,`ADD COLUMN IF NOT EXISTS`),带 `edited_by`/`edited_at`
   留痕。渲染与下游解析取 `corrected_html ?? table_html`。
2. **编辑器自研,不引第三方库**:行×格模型 + 覆盖网格推导(`rowInfo` 取本行锚定格
   的真实列位,正确处理行首被上方 rowspan 覆盖的场景),操作:向右合并/向下合并/
   拆分/下方插行/右侧插列/删行/删列/撤销栈;列操作以「选中格的网格列位」为参数
   (`insertColumnAfterSelected`/`deleteColumnAtSelected`),跨行跨列格扩列以 bumped
   集合防双次自增。
3. **双重 sanitize**:编辑态渲染输入经前端 DOMPurify(与只读渲染同一策略),保存时
   后端 stdlib HTMLParser 白名单重建(仅 table/tr/td/th/br + 整数 colspan/rowspan,
   文本转义);过滤后为空则拒绝入库,避免"已人工修正"徽标与实际内容不一致。
4. **修正不触碰权威层**:只影响候选阅读层;已发布指标行不受表格修正影响。
5. **修正后表格重新解析指标行(P3)**:端点
   `POST /pdf-extract/tables/{id}/reparse-indicators` 从
   `corrected_html ?? table_html` 调用 `extract_indicators` 重新解析,仅替换
   `status='candidate'` 行,published/discarded(专家结论)原样保留。
   - **失败语义**:`extract_indicators` 提供 `raise_on_error` 开关。默认
     fail-closed 返回 [](既有调用方语义不变);reparse 传 True——LLM 失败
     不得伪装为「0 条指标行」而清空旧候选,异常时整体回滚,旧候选原样保留。
   - **row_number 接续**:新行从现有 MAX(row_number) 之后接续,避开
     UNIQUE(job_id, table_id, row_number) 与已发布行冲突。
   - **门控**:仅 table_role='limit' 可解析(指标行语义只对限值表存在),
     非限值 400 带当前角色显式失败;表角色误分类的改判属另一功能缺口,
     不由 reparse 绕过。
   - **并发**:同表并发 reparse 由 candidate 行 DELETE 行锁自然串行化;
     唯一冲突窗口为「无 candidate 时双方同读 MAX 后同 INSERT」,后提交方
     UNIQUE 违反 → 500 整体回滚,数据无损,重试即成,暂不加锁硬化。
   - **同步请求承载 LLM**:当前以同步 HTTP 承载(实测 12s),admin 工具
     可接受;表更大时需任务化。

## 真实替代项

- **原地修改 `table_html`**:省一列,但 OCR 原文证据丢失,违背"候选层保留原文锚点"
  的信任分层原则,且无法对照审计。拒绝。
- **引入 Handsontable/Univer 等表格编辑库**:功能全但依赖重、体积大,与仓库"不为
  单一需求引入重依赖"约定冲突;本表格编辑仅需 6 种结构操作。拒绝。
- **仅行级指标修正(现状)**:已支持字段修正+确认/丢弃,但无法修复"表头合并错误"
  这类结构问题,阅读层长期呈现错误表格。不充分,故补表格级修正。

## 后果

- 表格渲染与导出取 `corrected_html ?? table_html`,消费方(详情对话框、候选审核抽屉)
  无需感知两字段;
- 修正为 admin 操作(端点 `get_admin_user` 门禁),KB 归属 fail-closed 校验;
- 修正纯注释类输入(过滤后为空)被显式拒绝(400),不产生"已修正"假象;
- 结构操作(合并/拆分/增删行列)仅作用于编辑会话内模型,保存时整体序列化为
  corrected_html,撤销栈覆盖结构操作(纯文字编辑随下一次结构操作一并快照)。

## 验证

- 真实 PostgreSQL 集成测试(`test_pdf_direct_table_correction.py`):保存脱敏
  (script/onclick/跨表标签剥离,rowspan 保留)、恢复原文清空字段、跨库拒绝、
  非字符串/空串拒绝;
- 前端 `tableEditor.test.js` 11 用例:解析序列化往返、合并(含 rowspan 不一致拒绝)、
  拆分补位、插行(上方 rowspan 覆盖)、删行(跨行格收缩下移)、删列、插列(边界补空格/
  覆盖区扩列/跨行跨列格防双次自增)、撤销链;
- 真实页面:编辑保存后 DB 持久化(admin/时间戳)、已人工修正徽标、看原文/恢复原文;
  结构工具栏渲染、右并/撤销 DOM 实测。
- 真实 PostgreSQL 集成测试(`test_pdf_direct_table_reparse.py`):重解析替换
  candidate 并保留 published(row_number 接续)、tables.indicators 同步、
  LLM 失败旧候选原样保留(负向)、非 limit 表拒绝;
- 真实页面:GB15618 已修正 limit 表点击「重新解析指标」,HTTP 200(12s),
  候选替换为修正后表格解析行。
