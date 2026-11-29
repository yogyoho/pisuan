# 实体分类字典 v23 迁移的可执行性

状态：implemented
类型：bug-fix
Owner：backend/package/pisuan/storage/postgres/manager.py

## 问题

`upgrade_business_v22_to_v23` 在真实 PostgreSQL 上无法完成：

- 播种 SQL 在 `SELECT :code ... WHERE code = :code` 中重复使用同一参数，asyncpg 推断出 `text` 与 `character varying` 两种类型，报 `AmbiguousParameterError`；
- 改为 `VALUES` 后，`domain_entity_categories.is_active` 为 NOT NULL，但 INSERT 未显式提供该列，报 `NotNullViolationError`；
- 迁移失败后数据库停留在 `business=22`，API 与 worker 启动时被 `require_current_schema` 拒绝。

## 决策

v23 播种使用主键冲突幂等写入：

```sql
INSERT INTO domain_entity_categories
    (code, name_cn, description, sort_order, is_active, created_at, updated_at)
VALUES (:code, :name_cn, :description, :sort_order, TRUE, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
ON CONFLICT (code) DO NOTHING
```

`code` 是该表主键，`ON CONFLICT (code) DO NOTHING` 与逐条 `NOT EXISTS` 等价，并避免重复参数的类型推断问题。

## 替代方案

- 保留 `NOT EXISTS`，给所有 `:code` 加显式 `::varchar` 转换。可行，但 SQL 更冗长，且仍要单独补 `is_active`。
- 用 ORM 逐条插入。会引入 session/模型依赖，偏离当前迁移的显式 SQL 风格。

## 后果

- 存量 v22 数据库可幂等升级到 v23，重复执行不会重复播种。
- 六个实体分类按业务顺序写入，`is_active` 与时间戳由迁移显式维护。
- 未运行迁移的数据库会继续在 API/worker 启动时 fail-closed，不会被误当作可用。

## 验证

- `docker compose run --rm storage-migrator` 首次执行成功；再次执行仍成功，无重复分类。
- 数据库：`pisuan_schema_migrations.business=23`；`domain_entity_categories` 共 6 行，`is_active=true`。
- 重启后 API/worker 均为 healthy，`/api/system/health` 与 `/api/system/ready` 返回 200。
