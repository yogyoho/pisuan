# 知识工厂图片预览与 ETL 图片代理

状态：implemented
类型：feature
Owner：web/src/components/domain-factory/EtlWorkbench.vue

## 问题

Docling 升级后，ETL 能提取出图片，但人工复核页的“图片”详情只显示 Markdown 图片文本，右侧没有图片预览。图片实际存放在 MinIO 的 `unknown/kb-images/...`，旧 URL 走 `/api/knowledge/databases/unknown/images/...`；该路由按知识库权限校验，`unknown` 不是真实知识库，返回 404/403。

## 决策

- ETL 解析显式传 `image_proxy_route=domain_factory`，上传图片后生成 `/api/domain-factory/images/unknown/kb-images/...`；
- 新增领域工厂管理员鉴权图片代理路由，只允许读取 `unknown/kb-images/` 前缀；
- 前端图片详情通过带 `Authorization` 的 `fetch` 获取图片并转 Blob URL 预览，选择切换/卸载时回收；
- 前端兼容旧数据：把 `/api/knowledge/databases/unknown/images/` 自动改写为新的领域工厂图片路由；
- 未选择任务时使用带图标、说明和“去数据加工选择任务”按钮的空状态卡片。

## 替代方案

- 把 ETL 图片写入真实知识库：任务在审核前没有目标 KB，且会污染知识库存储。
- 直接使用 MinIO 预签名 URL：存在过期、跨域和 URL 泄露风险。
- 只显示 Markdown 文本：无法满足复核时查看图片的需求。

## 后果

- 图片详情右侧可以直接预览，并支持 Ant Design 图片放大预览。
- 旧任务的 `unknown` 图片 URL 无需重跑即可预览；新任务使用新的领域工厂路由。
- 图片仍需管理员权限，未授权用户不能读取。

## 验证

- `test/unit/knowledge/test_parser_facade.py`：53 passed（含图片代理路由选择）。
- `test/unit/routers/test_domain_factory_image_route.py`：2 passed（路径穿越/越权前缀拒绝）。
- `node --test test/unit/figurePreview.test.js`：3 passed（旧 URL 改写、去重、非图片段落）。
- ESLint 通过；`pnpm run build` exit 0。
- MinIO 实测：`unknown/kb-images/...png` 存在（39176 bytes，image/png）。
