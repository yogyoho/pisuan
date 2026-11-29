# DOCX 兜底解析的表格行连续性

状态：implemented
类型：bug-fix
Owner：backend/package/pisuan/knowledge/parser/unified.py

## 问题

Docling 解析大型 DOCX 超时后，`_convert_docx_with_python_docx` 会作为兜底。原实现把每一行表格单元格分别追加到 `blocks`，再用 `"\n\n".join(blocks)` 拼接，导致 Markdown 表格行之间出现空行：

```text
| 名称 | 数值 |

| --- | --- |

| 规模 | 9.2 |
```

知识工厂的 `_parse_markdown_to_paragraphs` 按连续表格行识别表格；空行把每个表格行拆成单行段落，最终 `table_count=0`。表格内容因此被当作散文泛化，产生噪声槽位并丢失表格语义。

同一实现还先遍历全部 `document.paragraphs`，再遍历全部 `document.tables`，把所有表格统一追加到文末。Markdown 中表格因此全部落在最后一个章节标题之后，知识工厂把它们统一归到 `["13","13.10"]`（附件9）。

同一兜底路径不提取图片；Docling 的 WMF 警告来自 Pillow 缺少 WMF loader，属于非致命跳过，但兜底后图片同样不会进入 Markdown。

## 决策

`_convert_docx_with_python_docx` 把每张表先拼成连续的 Markdown 表格块，再作为一个 block 加入输出：

- 表头、分隔行、数据行之间只使用单个换行；
- 表格块与相邻段落之间仍由 `"\n\n".join(blocks)` 保留空行；
- 通过 `document.iter_inner_content()` 按正文顺序交替输出段落和表格，不再把全部表格堆到文末；
- 下游表格识别继续使用连续表格行语义，不放宽为容忍空行。

## 替代方案

- 修改知识工厂解析器以容忍表格行间空行。放弃：Markdown 表格本身要求连续行，放宽会引入更多歧义，且无法修复其他消费者。
- 只提高 Docling 超时。放弃：大型文档仍可能超时，兜底路径本身仍会丢表格。
- 在兜底中实现图片提取。本次不引入：图片/WMF 转换需要新的依赖和存储语义，当前修复只闭合表格连续性。

## 后果

- Docling 超时后的 python-docx 结果能保留表格结构，表格不再被当作散文。
- 兜底仍未提取图片；依赖图片内容的任务需要继续使用 Docling，或另行处理 WMF/图片转换。
- 表格块行数变化会改变下游段落数量，已有任务需要重新提取才能获得修复后的结果。

## 验证

- `docker compose exec -T api python -m pytest test/unit/knowledge/test_parser_facade.py -q`：48 passed。
- 新增用例：python-docx 兜底的表格表头、分隔行、数据行必须连续，不得插入空行。
- 新增用例：段落、表格、段落必须按正文顺序输出，表格不得统一落在文末。
- 真实文档探针（`2横城矿区总体规划（修编）环评——报告书报批版2021.1.docx`）：
  - DOCX 含 192 张表；
  - 修复前兜底 Markdown 被解析为 `0` 张表格、4452 个散文段落；
  - 修复后被解析为 `188` 张表格、2199 个散文段落；
  - 表格章节归属从“全部落在 `["13","13.10"]`”恢复为分布在约 100 个章节。
