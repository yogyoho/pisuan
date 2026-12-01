# 历史库绑定诊断不得伪造归属

- 日期：2026-12-01
- 状态：已实现（已部署）
- 关联：`2026-11-30-kb-shared-template-attribution.md`、`2026-12-01-board-scope-counts-by-isolation.md`

## 背景

生产 `煤矿环评报告模板库`（`kb_cgsguljhor`）入库纳林希里样例时被拒绝：

```
目标知识库已被其他归属占用：库=kb_cgsguljhor
已绑定 (None, 'regional', None)，当前任务归属 ('nalinxili', 'universal', None)
```

用户先前已在该库的「归属管理 → KB 绑定」页做过操作，界面上该库显示为「冲突」，并带有
「多区域（伊宁矿区北区、横城矿区）」的区域名，因此判断「已经绑定好了」。实际查询生产库：

```
domain_factory_kb_attributions → 0 rows
```

绑定表一行都没有。界面上的区域名与状态是从 `domain_factory_tasks` 反推出来的显示值。

## 根因

`list_kb_attributions` 在绑定行缺失时，为保证界面不空白，把任务侧反推值写回了
`binding_region_key` / `binding_region_label`，并把状态置为 `mixed`。由此产生三个误导：

1. **伪造归属标识**：无绑定行的库也会算出一个 `attribution_scope_key` 哈希，看起来像已锁定。
2. **状态错标**：「无绑定 + 多种归属」被标成 `mixed`（冲突）。冲突的含义是「绑定值与任务不符」，
   而这里根本没有绑定值，用户会去找「冲突的另一方」，实际该做的是设为共享或清理任务。
3. **报错文案错标**：`_assert_kb_attribution_compatible_in_session` 在绑定行为空、靠扫描同库任务
   触发拒绝时，仍输出「已绑定 …」，与事实（从未绑定）相反；且归属三元组以 `(None, 'regional', None)`
   裸元组形式展示，用户无法判断问题出在区域还是层级。

## 决策

**诊断展示与持久绑定必须严格分离；未绑定就是未绑定，不得用反推值填充绑定字段。**

- 绑定行缺失时，`binding_*` 保持 `None`，`attribution` 为空串（不再计算哈希）。
- 反推值改放独立字段 `derived_region_key` / `derived_region_label` / `derived_attribution_count`，
  仅用于「未绑定但检测到…」的辅助说明，不参与任何绑定一致性判定。
- 无绑定行的库状态统一为 `legacy`，中文名由「待绑定」改为「未绑定」；`mixed` 仅保留给
  「有绑定行但与任务不符」这一种情形。
- 校验报错按绑定行是否存在分两种文案：有绑定行 → 「已被其他归属占用」；无绑定行 →
  「尚未建立绑定，但已有其他归属的任务」。
- 归属三元组改为 `_fmt_attr()` 中文渲染（`区域=横城矿区 / 层级=通用级`）。

## 影响面

- 接口字段：`status` 取值集合不变（`bound/shared/mixed/retained/legacy`），但 `legacy` 的语义与
  中文标签变化；新增 `derived_*` 三个字段为纯增量。
- 前端 `KBAttributionTable.vue`：「所属区域」列在未绑定时显示「未绑定 · 检测到 X」；
  「归属标识」列显示「未生成」；筛选与搜索词表同步改为「未绑定」。
- 不改变入库校验的判定结果，只改变诊断展示与报错措辞。

## 验证

在隔离库 `skbtest` 造两个场景（真实 PostgreSQL）：

| 场景 | status | attribution | 报错文案 |
|---|---|---|---|
| 无绑定行 + 2 种归属 | `legacy` | `''` | 「尚未建立绑定，但已有其他归属的任务…」 |
| 有绑定行 + 归属不符 | `bound` | 哈希 | 「已被其他归属占用…」 |

关键词「未绑定」「冲突」均可检索。验证后容器代码已恢复为部署版本，改动尚未上线。
