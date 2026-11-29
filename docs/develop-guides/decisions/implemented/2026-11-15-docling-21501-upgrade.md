# Docling 升级到 2.150.1

状态：implemented
类型：bug-fix
Owner：backend/package/pyproject.toml

## 问题

Docling 2.122.0 解析 400+ 页、含 192 张表、161 个 Equation OLE、118 个 WMF 的 DOCX 时超过 900 秒未完成，只能回退 python-docx。该兜底会丢失 OMML/OLE 公式和全部图片，ETL 结果中公式和图片类型严重缺失。

## 决策

将 `docling-slim[format-office,format-pdf-pypdfium2]` 从 `2.122.0` 升级到 `2.150.1`，同时锁定解析依赖：

- `docling-core 2.107.0`
- `doclang 0.9.0`
- `langcodes 3.5.1`

`DOCLING_DOCX_TIMEOUT_SECONDS` 设为 `900`，给完整解析和图片上传留出余量。worker 继续使用 `python -m server.worker_main`，不在长任务期间使用 watchfiles 热重载。

## 替代方案

- 保持 2.122.0，改为 DOCX 分章解析。保留为后续超大文档方案，但本次升级后完整文档已能在超时内完成，不需要先引入分章管线。
- 只使用 python-docx 兜底。放弃：会持续丢失图片和 OLE/OMML 公式。

## 后果

- 同一份 DOCX 全量解析从“900 秒超时”变为约 305 秒完成。
- Markdown 输出包含 285 个 pictures、191 张表、249 个图片占位，python-docx 兜底不再被触发。
- WMF/Pillow 警告仍会出现，但 Docling 能继续完成；WMF 预览内容是否可用仍受 LibreOffice 转换能力限制。
- 图片上传会增加实际任务耗时和 MinIO 对象数量；900 秒超时保留充足余量。

## 验证

- 真实文档基准（Docling 2.150.1）：`ELAPSED 304.8s`、`MARKDOWN_LEN 810295`、`PICTURES 285`、`TABLES 191`、`IMAGE_MARKERS 249`。
- `docker compose exec -T api python -m pytest test/unit/knowledge/test_parser_facade.py -q`：49 passed。
- 容器内版本确认：`docling 2.150.1`。
- API/worker 重启后 healthy，`/api/system/ready` 返回 200。
- Docker Hub 不可达时，本地通过 `FROM pisuan-localized-api:0.7.3` 派生镜像安装 2.150.1；源码 pin 与 `uv.lock` 已是可复现的正式升级路径。
