# 看板层级计数按归属隔离口径而非样例证据层级

- 日期：2026-12-01
- 状态：已实现
- 关联：`2026-11-30-kb-shared-template-attribution.md`、`2026-12-01-unbound-kb-diagnosis-honesty.md`
- Owner：`backend/package/pisuan/services/domain_factory_service.py`（`build_region_board`）

## 背景

「归属管理 → 模板隔离」页的「模板 × 层级」指标带，直接统计
`domain_factory_learned_templates.scope`。这一列是 `apply_min_permissive` 聚合出来的
**样例证据层级**：归因集里只要有一条 `scope=regional` 的任务，模板就被判为 `regional`。

共享模板库上线后，这个口径开始与事实冲突：

- 共享库入库时归属键收敛为空（`attribution=''`），模板检索按空归属命中，**不按区域过滤**。
- 但任务上的 `scope` 仍保留样例来源（这是刻意的，为了溯源）。若某条样例被 L1 判成
  `regional`，共享库里的模板就会被计入「区域级」，看起来像被区域隔离了。
- 生产实测：`templates_by_scope` 里 211 条模板全为 `unassigned`（W3 之前学到的存量，
  `scope` 列为 NULL），而任务侧全部 `universal`。用户看到的「区域级」计数既不代表隔离范围，
  也不能用来判断「这套模板能不能跨矿区复用」。

结论：指标带的语义应该是「这套模板的实际可见范围」，而不是「产生它的样例当时被判成什么层级」。
两者在 `bound` 库下通常一致，在共享库下必然背离。

## 决策

`build_region_board` 的 `templates_by_scope` 改为按**归属隔离键**判定，样例证据层级降级为诊断字段：

| 归属标识 | 判定 | 指标带归类 |
|---|---|---|
| 空串（共享库、存量模板） | 检索不按区域过滤，跨区域共用 | 通用级 |
| 非空 + `scope` 有值 | 按该层级隔离 | 该层级 |
| 非空 + `scope` 为空 | 有隔离键但无层级证据 | 未判定 |

实现落在纯函数 `template_effective_scope(scope, attribution)`（`domain_factory_region.py`），
service 只做计数，不做二次判断。

- `stats.templates_by_scope`：隔离口径（指标带用），新增第一节表格的四类。
- `stats.templates_by_evidence_scope`：原 `scope` 列口径，保留给排查「这条模板为什么被判区域级」，
  前端不展示。
- `templates[].effective_scope`：明细行逐条的隔离口径；`templates[].scope` 仍是证据层级。

前端 `RegionBoard.vue`：

- 指标带每个数值加 `title` 说明口径（例如「归属标识为空，跨区域共用（含共享模板库）」）。
- 明细「归属层级」列展示 `effective_scope`；当它与证据层级不一致时追加「证据」角标，
  tooltip 说明「样例证据层级：区域级」，避免用户以为是前端显示错误。

## 替代方案

- **保持按 `scope` 列统计，只在页面上加一句说明**：数字仍然是错的（共享库模板被算作区域级），
  用户会继续用它判断隔离范围。
- **把共享入库时的任务 `scope` 也改成 `universal`**：与 `2026-11-30` 决策直接冲突——
  抹掉样例来源的层级会永久丢失溯源能力，且 `scope` 是任务身份的一部分，不是归属键的副本。
- **入库时把模板 `scope` 回填成 `universal`**：需要写迁移改存量 211 条模板，
  且 `scope` 列被 `_aggregate_template_scopes` 在每次入库/改判时重算，回填会被下一次聚合覆盖。
- **前端自己按 `attribution` 前缀猜**：口径分散到两处，测试也无法覆盖。

## 后果

- 「区域级」计数只会出现在真正按区域隔离的库（`bound` 且归属键非空）上；
  共享模板库的模板统一计入「通用级」。
- 「未判定」的含义收窄为「有归属标识但没有层级证据」，不再是「存量模板」的同义词。
  存量 211 条模板从「未判定」变为「通用级」，这与它们实际可被任意矿区检索到的事实一致。
- `templates_by_evidence_scope` 是纯增量字段，旧前端忽略它不会出错。

## 验证

- `test/unit/test_w4_attribution_reads.py::TestTemplateEffectiveScope`（3 条）：空归属键收敛为通用级、
  有归属键保留证据层级、有归属键无层级判未判定。
- 同文件 `TestBuildRegionBoard`：fake repo 造「归属键非空 + regional」与「归属键为空 + scope NULL」
  两条模板，断言 `templates_by_scope == {universal:1, regional:1}`、
  `templates_by_evidence_scope == {regional:2, unassigned:5}`、明细 `effective_scope` 逐条正确。
- 生产只读核对：`build_region_board()` 返回 211 条模板全部归属键为空 → 指标带为
  「通用级 211」，与「模板库跨矿区共用一套模板」的业务事实一致。
