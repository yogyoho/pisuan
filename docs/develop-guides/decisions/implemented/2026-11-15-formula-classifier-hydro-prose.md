# 公式分类器排除水文长段散文

状态：implemented
类型：bug-fix
Owner：backend/package/pisuan/services/domain_factory_service.py

## 问题

`_is_formula` 的强公式信号包含中间点号 `·`：

```python
if "=" in content and re.search(r"[×÷·∑∫√π]", content):
    return True
```

水文地质章节的长段散文同时包含：

- 行内测量值：`Kcp=0.6262m/d`、`PH=7.8`、`S=122.17m`；
- 水化学类型：`Cl·SO4-Na`、`L/S·m`。

`=` 加 `·` 命中公式规则，导致 6.3.2.2“横城矿区水文地质特征”的 6 个长段散文被标记为 `formula`。该任务共 10 个 `formula`，其中 6 个是假阳性；真正的公式只有 6.1.3.1“沉陷预测模型”中的 3 个。

## 决策

公式判定不再把 `·` 当作独立强公式信号，并给强信号规则增加长度上限：

```python
if "=" in content and re.search(r"[×÷∑∫√π]", content) and len(content) <= 200:
    return True
```

- `×`、`÷`、`∑`、`∫`、`√`、`π` 仍可作为公式信号；
- 中间点号只作为普通文本或短公式中的排版字符，不再单独触发公式；
- 200 字符以上的长段按散文处理；
- 短公式表达式规则保持不变。

## 替代方案

- 仅移除 `·`，不增加长度上限：仍可能把含 `×` 的长段散文误判为公式。
- 按数学符号密度或中文占比打分：更复杂，当前语料用强符号 + 长度上限已足够区分。
- 依赖标题关键词“预测模型”：会把该节所有散文都判成公式，范围过宽。

## 后果

- 该报告的 formula 从 10 个降为 3 个，全部位于 `6.1.3.1 沉陷预测模型`。
- 6.3.2.2 的水文长段恢复为 prose，可正常参与泛化。
- `li=Hi·cotθ，θ，预计参数，为最大下沉角；` 这类参数定义行不再作为公式块，按散文/参数信息处理。

## 验证

- `docker compose exec -T api python -m pytest test/unit/test_w1_prose_pipeline.py -q`：29 passed。
- 新增负向用例：含 `Kcp=`、`PH=`、`Cl·SO4-Na`、`L/S·m` 的长段水文散文必须分类为 `prose`。
- 对当前任务数据重新分类：`formula_count=3`，全部为 `["6","6.1","6.1.3","6.1.3.1"]`。
