import assert from 'node:assert/strict'
import test from 'node:test'

import { mapQuestionsForDisplay, normalizeSlotForm } from '../../src/modules/session/model/questionUtils.js'

// 插槽填写表单的扩展：kind === 'slot' 的问题项与表单上下文 form。
// 后端 ask_user_question 已在入口用 Pydantic 校验过这些字段，这里只验证「映射」，不含清洗。

test('slot 问题项带上插槽字段，且不把 options 当作选择题', () => {
  const [question] = mapQuestionsForDisplay([
    {
      question_id: 'q-1',
      question: '发文日期',
      kind: 'slot',
      options: [],
      multi_select: false,
      allow_other: true,
      unit: '年',
      example: '2026年',
      help: '取文件落款日期',
      required: false,
      wide: true,
      value: '2026年',
      origin: 'template',
      confidence: '高'
    }
  ])
  assert.deepEqual(question, {
    questionId: 'q-1',
    question: '发文日期',
    options: [],
    multiSelect: false,
    allowOther: true,
    operation: '',
    answerMode: 'text',
    kind: 'slot',
    required: false,
    wide: true,
    unit: '年',
    example: '2026年',
    help: '取文件落款日期',
    value: '2026年',
    origin: 'template',
    confidence: '高'
  })
})

test('slot 的 required 默认必填、wide 默认不占整行；未给出的 slot 文本不输出键', () => {
  const [question] = mapQuestionsForDisplay([{ question_id: 'q-1', question: '矿井名称', kind: 'slot' }])
  assert.equal(question.required, true)
  assert.equal(question.wide, false)
  assert.equal(question.answerMode, 'text')
  for (const key of ['unit', 'example', 'help', 'value', 'origin', 'confidence']) {
    assert.equal(key in question, false, `不应输出 ${key}`)
  }
})

test('slot 项即使带了 options 也不成为选择题（后端已拒绝此输入，前端不因此崩）', () => {
  const [question] = mapQuestionsForDisplay([
    { question_id: 'q-1', question: '矿井名称', kind: 'slot', options: [{ label: 'A', value: 'a' }], multi_select: true }
  ])
  assert.deepEqual(question.options, [])
  assert.equal(question.answerMode, 'text')
})

test('空白字符串的 slot 文本字段不输出键', () => {
  const [question] = mapQuestionsForDisplay([
    { question_id: 'q-1', question: '用水量', kind: 'slot', unit: '   ', help: '', value: '  ' }
  ])
  assert.equal('unit' in question, false)
  assert.equal('help' in question, false)
  assert.equal('value' in question, false)
})

test('普通问题不带任何 slot 键（上游的显示模型保持原样）', () => {
  const [plain, choice] = mapQuestionsForDisplay([
    { question_id: 'q-1', question: '你想去哪个城市？', options: [], multi_select: false, allow_other: true },
    {
      question_id: 'q-2',
      question: '季节？',
      options: [{ label: '春天', value: '春天' }],
      multi_select: false,
      allow_other: false
    }
  ])
  assert.deepEqual(Object.keys(plain).sort(), [
    'allowOther',
    'answerMode',
    'multiSelect',
    'operation',
    'options',
    'question',
    'questionId'
  ])
  assert.equal(choice.answerMode, 'single')
  assert.equal('kind' in choice, false)
})

test('kind 不是 slot 的问题不触发 slot 分支（大小写、其它取值都按普通问题处理）', () => {
  const result = mapQuestionsForDisplay([
    { question_id: 'q-1', question: 'A', kind: 'Slot', unit: '吨' },
    { question_id: 'q-2', question: 'B', kind: 'other', required: false }
  ])
  assert.equal('unit' in result[0], false)
  assert.equal('required' in result[1], false)
})

// ── normalizeSlotForm：把后端的下划线字段名转成组件用的驼峰名 ───────────────

test('normalizeSlotForm 转换字段名并整理面包屑与模板', () => {
  const form = normalizeSlotForm({
    title: '填写章节插槽',
    kicker: '插槽补全',
    section: '1.1 项目概况',
    note: '带 * 的为必填',
    submit_label: '提交',
    cancel_label: '取消',
    breadcrumb: ['第一章', ' ', '1.1 项目概况'],
    template: { name: '项目概况段', stages: ['总则', ''], slot_count: 2 }
  })
  assert.deepEqual(form, {
    title: '填写章节插槽',
    kicker: '插槽补全',
    section: '1.1 项目概况',
    note: '带 * 的为必填',
    submitLabel: '提交',
    cancelLabel: '取消',
    breadcrumb: ['第一章', '1.1 项目概况'],
    template: { name: '项目概况段', stages: ['总则'], slotCount: 2 }
  })
})

test('normalizeSlotForm 对空值与非对象返回 null（表单缺省时不显示表头）', () => {
  for (const empty of [null, undefined, {}, 'text', [], { template: {}, breadcrumb: [] }]) {
    assert.equal(normalizeSlotForm(empty), null)
  }
})

test('normalizeSlotForm 的模板字段各自独立可选', () => {
  assert.deepEqual(normalizeSlotForm({ template: { slot_count: 0 } }), { template: { slotCount: 0 } })
  assert.deepEqual(normalizeSlotForm({ template: { name: 'X' } }), { template: { name: 'X' } })
  assert.deepEqual(normalizeSlotForm({ template: { stages: ['总则'] } }), { template: { stages: ['总则'] } })
})
