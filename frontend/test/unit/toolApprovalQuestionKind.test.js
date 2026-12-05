/** 等待点 → 待处理交互的判别，包含 localized 的两种定制问答。

[pisuan-custom] localized 的问答有三种呈现：普通问答、插槽填写表单（全部是 slot 的问题）、
模板推荐对话框（逐节写作的候选推荐卡）。上游只有前一种，这里验证上游的持久等待点模型下
后两种如何被识别，以及工具审批、普通问答不受影响。

上游 humanApprovalModal.test.js 断言 pending.questions 与传入的是同一个数组，
所以判别只读不改，questions 原样透传。
 */

import assert from 'node:assert/strict'
import test from 'node:test'

import {
  hasPendingInterruptPayload,
  pendingInterruptFromWaitpoint
} from '../../src/modules/session/model/toolApproval.js'

const SLOT_FORM = {
  title: '填写本节数据',
  kicker: '写作表单 · 第 3 步 / 共 4 步',
  submit_label: '填入模板，生成草稿',
  cancel_label: '先停一下'
}

// 线上格式（snake_case），与等待点里存的完全一致
const SLOT_QUESTIONS = [
  {
    question_id: 'water_volume',
    question: '矿井涌水量',
    kind: 'slot',
    unit: 'm³/d',
    required: true
  },
  { question_id: 'water_source', question: '水源', kind: 'slot', required: false }
]

const SECTION_CARD = {
  question_id: 'section',
  question: '建议下一节写 3.2 矿井涌水量预测，写哪一节？',
  options: [
    { label: '3.2 矿井涌水量预测（推荐）', value: '3.2' },
    { label: '3.3 瓦斯涌出量预测', value: '3.3' },
    { label: '先停一下', value: '__stop__' }
  ],
  multi_select: false,
  allow_other: true
}

const TEMPLATE_CARD = {
  question_id: 'template',
  question: '矿井涌水量预测找到 2 份模板，用哪份？',
  options: [
    { label: '模板库｜水文类比法（推荐）', value: 'TPL_a1' },
    { label: '样例参照｜某矿涌水量', value: 'SAMPLE_b2' },
    { label: '都不用，按常规写法', value: 'no_template' }
  ],
  multi_select: false,
  allow_other: true
}

const answerWaitpoint = (questions, extra = {}) => ({
  id: 'wait-1',
  run_id: 'run-1',
  kind: 'answer',
  questions,
  ...extra
})

test('全部是 slot 的问题判别为插槽表单，并带上表单上下文', () => {
  const pending = pendingInterruptFromWaitpoint(
    answerWaitpoint(SLOT_QUESTIONS, { form: SLOT_FORM }),
    'thread-1'
  )
  assert.deepEqual(pending, {
    threadId: 'thread-1',
    interruptedRunId: 'run-1',
    waitpointId: 'wait-1',
    kind: 'slot_form',
    recommendationStage: '',
    questions: SLOT_QUESTIONS,
    form: SLOT_FORM
  })
  assert.equal(pending.questions, SLOT_QUESTIONS)
})

test('选节卡与选模板卡判别为模板推荐，并带上所处步骤', () => {
  const section = pendingInterruptFromWaitpoint(answerWaitpoint([SECTION_CARD]), 'thread-1')
  assert.equal(section.kind, 'template_recommendation')
  assert.equal(section.recommendationStage, 'section')
  assert.equal(section.questions[0], SECTION_CARD)

  const template = pendingInterruptFromWaitpoint(answerWaitpoint([TEMPLATE_CARD]), 'thread-1')
  assert.equal(template.kind, 'template_recommendation')
  assert.equal(template.recommendationStage, 'template')
  assert.equal(template.form, null)
})

test('普通问答仍是 question：单选、多选、纯文本', () => {
  const ordinary = [
    {
      question_id: 'season',
      question: '你最喜欢哪个季节？',
      options: [
        { label: '春天', value: '春天' },
        { label: '夏天', value: '夏天' }
      ],
      multi_select: false,
      allow_other: true
    },
    // 题面与选项都像选节卡，只有多选这一点不同：映射出 multiSelect 后才不被误判
    { ...SECTION_CARD, question_id: 'sections', multi_select: true },
    { question_id: 'city', question: '城市？', options: [], multi_select: false, allow_other: true }
  ]
  for (const question of ordinary) {
    const pending = pendingInterruptFromWaitpoint(answerWaitpoint([question]), 'thread-1')
    assert.equal(pending.kind, 'question', question.question)
    assert.equal(pending.recommendationStage, '', question.question)
    assert.equal(pending.form, null, question.question)
  }
})

test('普通问答的 questions 与等待点里的是同一个数组', () => {
  const questions = [
    { question_id: 'city', question: '城市？', options: [], multi_select: false, allow_other: true }
  ]
  const pending = pendingInterruptFromWaitpoint(answerWaitpoint(questions), 'thread-1')
  assert.equal(pending.kind, 'question')
  assert.equal(pending.questions, questions)
})

test('slot 与普通问题混用时（服务端已禁止）不判别为插槽表单', () => {
  const pending = pendingInterruptFromWaitpoint(
    answerWaitpoint([SLOT_QUESTIONS[0], SECTION_CARD]),
    'thread-1'
  )
  assert.equal(pending.kind, 'question')
})

test('工具审批与无效等待点不受影响', () => {
  const calls = [{ call_id: 'call-1', name: 'write_file', args: {} }]
  const approval = pendingInterruptFromWaitpoint(
    { id: 'wait-2', run_id: 'run-2', kind: 'approval', calls },
    'thread-1'
  )
  assert.deepEqual(approval, {
    threadId: 'thread-1',
    interruptedRunId: 'run-2',
    waitpointId: 'wait-2',
    kind: 'tool_approval',
    actionRequests: calls
  })

  assert.equal(
    pendingInterruptFromWaitpoint(
      { run_id: 'run-1', kind: 'answer', questions: [SECTION_CARD] },
      'thread-1'
    ),
    null
  )
  assert.equal(pendingInterruptFromWaitpoint(answerWaitpoint([]), 'thread-1'), null)
})

test('两种定制问答都算作等待用户处理的交互', () => {
  assert.equal(hasPendingInterruptPayload({ kind: 'slot_form', questions: SLOT_QUESTIONS }), true)
  assert.equal(
    hasPendingInterruptPayload({ kind: 'template_recommendation', questions: [SECTION_CARD] }),
    true
  )
  assert.equal(hasPendingInterruptPayload({ kind: 'slot_form', questions: [] }), false)
})
