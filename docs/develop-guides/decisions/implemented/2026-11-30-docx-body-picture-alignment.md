# DOCX 图片占位符只匹配 BODY 层图片

状态：implemented
类型：bug-fix
Owner：backend/package/pisuan/knowledge/parser/unified.py

## 问题

知识工厂 ETL 解析 DOCX 时，部分 figure 段落指向空白图片，正文插图丢失。`DoclingDocument.pictures` 同时包含 BODY、INVISIBLE、FURNITURE 等图层的图片，而 `export_to_markdown()` 只为 BODY 层图片输出 `<!-- image -->` 占位符。`_convert_with_docling()` 按 `doc.pictures` 全量顺序上传图片并逐个替换占位符，INVISIBLE 层的空白页面图先占用占位符，BODY 层真实插图因占位符耗尽被丢弃。

以纳林第 5 章 DOCX 为例（docling-core 2.150.1）：`doc.pictures` 共 49 张，其中 BODY 19 张、INVISIBLE 27 张、FURNITURE 3 张；Markdown 占位符 19 个。全量顺序替换消费的前 19 张中有 15 张是 8965 字节、1224×1584 的纯白 PNG，任务中 14 个 figure 段落因此有 11 个指向同一张白图，土地利用图、地质图、风玫瑰图等真实插图被跳过。

## 决策

### 实现方案

`_convert_with_docling()` 只把 `content_layer` 为 BODY 的图片纳入占位符替换队列，与 Markdown serializer 的默认 `layers={BODY}` 对齐；缺少层信息的图片同样不参与替换，避免库契约变化时静默退回错误映射。图片上传、失败占位和逐个替换链路保持不变。

替换前统计 Markdown 占位符数量，与 BODY 图片数量不一致时记录 WARNING，暴露图片序号漂移或图层统计变化；数量一致时不产生告警。该入口同时服务 DOCX、PPTX 和 XLSX 的 Docling 转换，过滤规则对三者一致生效。

## 替代方案

- 继续按全部 `doc.pictures` 替换，只跳过 URI 为空的图片：INVISIBLE 图片带 URI，且是空白页图，URI 判空无法识别。
- 修改 Markdown 序列化包含所有图层：会把不可见背景图写入正文，改变阅读顺序和 Markdown 语义。
- 按图片尺寸或空白像素过滤：真实的小尺寸公式图与占位图尺寸交叉，不能稳定区分。

## 后果

- BODY 层真实图片进入 Markdown，按 `doc.pictures` 中 BODY 的相对顺序与图题对齐；INVISIBLE/FURNITURE 图片不再上传，MinIO 中的无效图片对象减少。
- BODY 图片没有可序列化图像时，占位符被清空且不输出替代文本；占位符数量与 BODY 图片数量不一致时，多余占位符保留在 Markdown 中并由 WARNING 暴露。
- 已解析任务的 `source_paragraphs` 固化旧图片 URL，需要重新解析任务后才能看到修复结果。

## 验证

- 在 `pisuan-localized-api:0.7.3` 镜像的临时容器中挂载本改动的 `backend/package` 与 `backend/test`，执行 `uv run --no-sync --no-dev python -m pytest test/unit/knowledge/test_parser_facade.py -q`：53 passed。
- 负向证明：同一命令把 `unified.py` 换成提交前版本后，`test_convert_with_docling_only_replaces_body_layer_placeholders` 上传了 INVISIBLE 与缺层图片、`test_convert_with_docling_warns_when_placeholder_count_mismatches_body_pictures` 未产生告警，两例按预期失败；恢复新实现后通过。
- 真实文档复核：19 张 BODY 图片中 18 张带图像、顺序与 19 个占位符一致，替换后无残留占位符、无白图；表格单元格内图片的 BODY/占位符计数同样一致。
- `ruff check` 对 `unified.py` 报出的 `F821 DoclingDocument` 与 `ruff format --check` 的既有差异来自提交前代码，本次改动未引入新的 lint 问题；`git diff --check` 通过。
