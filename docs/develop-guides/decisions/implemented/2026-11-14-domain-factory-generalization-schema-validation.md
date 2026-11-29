# 知识工厂泛化响应协议校验

状态：implemented
类型：bug-fix
Owner：backend/package/pisuan/services/domain_factory_service.py

## 问题

知识工厂段落泛化在 prompt 通道下会把不兼容的 JSON 响应记为 `success`：

- 数据库中的模板泛化 Prompt 曾要求返回 `template` 和字符串数组 `slots`；
- 当前解析器只接受 `generalized` 和对象数组 `slots`；
- 缺少 `generalized` 时，代码用原文截断填充，字符串 slot 被静默丢弃，最终界面显示“原文 + ...”且没有槽位；
- `step_stats` 仍显示 `success`，任务进入 `WAITING_REVIEW`，坏模板可能被当成正常结果继续审核。

`deepseek-flash` 不支持当前 `response_format` 结构化输出，会降级到 prompt 通道，因此该问题在切换到该模型后暴露；支持结构化输出的模型会绕过旧 Prompt。

## 决策

prompt 通道的泛化响应必须满足当前协议：

- `generalized` 是非空字符串；
- `slots` 是数组，且每个元素都是对象。

不满足时按解析层失败重试一次；仍不满足则走 `_generalize_fallback`，`error_type` 记为 `schema_invalid`，不得记为 `success`。结构化输出通道继续由 `GeneralizedTemplate` 校验，保持既有空 `generalized` 回填语义不变。

同时消除 Prompt 默认值漂移：

- `prompt_templates.yaml` 的 `template` 与 `_PROMPT_DEFAULTS["template"]` 同源；
- 前端 `PromptConfigView.vue` 的 `defaultPrompts.template_prompt` 同步为当前 v2 协议；
- 运行中的数据库 Prompt 覆盖项更新为同一 v2 文本。

### 实现方案

`DomainFactoryService._generalize_text_tracked` 在 prompt 通道 `json.loads` 之后调用 `_is_valid_generalized_payload`。校验失败进入既有的一次重试；重试仍失败时返回 fallback，并在 StepOutcome 中携带 `schema_invalid`。该错误不属于 provider 类错误，不触发熔断。

Prompt 默认值以 `_PROMPT_DEFAULTS["template"]` 为源码 Owner；YAML 与前端默认值只是同源投影，由 `test_yaml_template_matches_code_default` 防止再次漂移。

## 替代方案

- 兼容旧协议：把 `template` 映射为 `generalized`、把字符串 slot 转成对象。放弃，因为会掩盖 Prompt 漂移，且无法恢复旧协议缺失的 `value/type` 语义。
- 要求 `slots` 非空才算成功。放弃，因为部分散文段落可能确实没有可复用变量，现协议允许空 slots。
- 只校验 JSON 可解析。放弃，因为本次故障正是 JSON 可解析但字段契约不匹配。

## 后果

- 旧协议响应不再产生假成功，任务统计会显示 `fallback`，警告日志携带 `schema_invalid`。
- 无槽位或字段缺失的响应不会进入正常审核结果；用户可据 `step_stats` 和 Prompt 配置定位问题。
- 模型能力差异仍显式可见：结构化通道与 prompt 通道分别计数。
- 已保存的旧坏模板不会自动修复，需要重新提取该任务。

## 验证

- `docker compose exec -T api python -m pytest test/unit/test_w1_prose_pipeline.py -q`：28 passed。
- 新增负向用例：旧协议 `{"template": "...", "slots": ["A"]}` 返回 `fallback` + `schema_invalid`，不再返回 `success`。
- 新增同源守卫：YAML `template` 必须等于 `_PROMPT_DEFAULTS["template"]`，且包含 `generalized` 输出字段。
- 新增前端默认值守卫：`web/test/unit/promptConfigDefaults.test.js` 断言 Prompt 配置页默认模板使用 `generalized` + 对象 slots 协议。
- 真实模型探针：`deepseek:deepseek-flash` 对 `纳林 - 第2章` 的 `p5` 返回 `generalized` 与对象数组 slots。
- 运行中的数据库 Prompt 覆盖项已更新为 v2，并与 `_PROMPT_DEFAULTS["template"]` 逐字一致。
