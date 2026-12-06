
## Phase4 新栈部署与改名同步配方（2026-12-07 实战）
- **改名链（已验证）**：pisuan-custom 收编 reset 到 migration-081 顶端（archive/pisuan-custom-0.7-final 保底）→ localized `git fetch origin pisuan-custom && git reset --hard`（origin=C:/workspace/pisuan）→ `uv run python scripts/apply_pisuan_rename.py --apply`（幂等；目录闭包 2 + 文件改名 7 + 内容改写 1772）→ `cd backend && uv lock`（项目名 pisuan）→ commit → `git push github feat/... --force-with-lease`。
- **改名规则表新增**：`YUXI_(?=["'])` 引号内环境前缀 token（startswith("YUXI_") 类）——旧前瞻 YUXI_(?=[A-Z0-9_]) 在引号边界失效，test_resource_boundaries.py 真实漏改一例。残余 399 处全合法（xerrors 指称、docs /Yuxi/ 基路径、YUXI-TEST 夹具、\yuxipolluted fixture）。
- **⚠️ 改名栈不能直接挂 yuxi 命名代码跑出来的库**：版本表名随代码字符串走——yuxi 代码建 `yuxi_schema_migrations`，改名代码找 `pisuan_schema_migrations`，缺表即视为未初始化并拒绝非空库（"Fresh Pisuan schema requires an empty database"）。修法：`ALTER TABLE yuxi_schema_migrations RENAME TO pisuan_schema_migrations`（同名类风险：凡运行时名字派生自代码字符串的产物，跨改名代际迁移都要盘点）。
- **新栈数据卷隔离**：localized/docker/volumes 是 0.7 旧栈数据（Phase 6 数据去向的源，勿动）；0.8 新卷在 localized/docker/volumes-081（由 pisuan-081 的卷拷贝而来，内层 yuxi/ 目录已改名 pisuan/）。跨代际迁移的库须 ALTER 版本表。
- **镜像重标签示警**：yuxi 命名镜像可直接 retag 给改名栈用——镜像内烤的是依赖与旧名代码，运行时 bind mount（backend/pisuan:/app/pisuan）才是语义来源；烤内的 /app/yuxi 是死重无害。
- **Phase4 部署配方**：.env 端口段（API 5051/frontend 5174/pg 5433/redis 6380/neo4j 7475+7688/minio 9002+9003/milvus 19531+9092）+ SANDBOX_RUNNER_TOKEN（app-init 强制 ≥16 字符）+ PISUAN_ENCRYPTION_KEY；sandbox 走 `--profile container`（app-init 校验 sandbox_provider 连通，runner 不起 api 崩溃循环）。langfuse 关闭（栈未运行 + host.docker.internal 本机不通）。
- **管理员**：admin / Pisuan@081（superadmin，首跑 /api/auth/initialize 创建，登录端点 /api/auth/token 收 form-urlencoded）。
- **OCR 正式配置**：管理端 paddleocr_vl_local base_url=http://192.168.2.38:8111/v1（DB 持久化，跨栈拷贝保留）；宿主 llama-server 用 start_llama_server.cmd（已 0.0.0.0）。真实转写冒烟脚本在容器 /tmp/ocr_smoke.py（合成 PNG 31 字符 1.18s PASS）。
