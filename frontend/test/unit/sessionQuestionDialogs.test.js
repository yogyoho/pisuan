/** 对话页把三种问答接到各自的对话框上。

[pisuan-custom] 问答有三种呈现：通用问答与工具审批走 HumanApprovalModal（上游），插槽填写表单
与模板推荐卡走 localized 的两个定制对话框。这里装配真实的 SessionThreadView（子组件打成桩），
从等待点出发驱动真实的 setup 状态，验证：
- 哪一个对话框可见、拿到的数据是什么；
- 两个定制对话框提交的答案经过上游的 resume 流程，逐题覆盖并保持顺序；
- 取消走上游的「请求停止本轮任务」，而不是续跑。

模板里的绑定另按上游 agentPanelSections.test.js 的做法对源码断言（setup 状态不经过模板）。
 */

import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { nextTick } from 'vue'
import { message } from 'ant-design-vue'

import { mountSessionWorkspace } from '../helpers/sessionWorkspace.js'
import { pendingInterruptFromWaitpoint } from '../../src/modules/session/model/toolApproval.js'

const SLOT_WAITPOINT = {
  id: 'wait-1',
  run_id: 'run-1',
  kind: 'answer',
  questions: [
    {
      question_id: 'capacity',
      question: '生产规模',
      kind: 'slot',
      value: '某矿 1.2 Mt/a',
      origin: 'template',
      confidence: '高'
    },
    {
      question_id: 'water_volume',
      question: '矿井涌水量',
      kind: 'slot',
      unit: 'm³/d',
      required: true
    },
    { question_id: 'water_source', question: '水源', kind: 'slot', required: false }
  ],
  form: { title: '填写本节数据', submit_label: '填入模板，生成草稿', cancel_label: '先停一下' }
}

const SECTION_WAITPOINT = {
  id: 'wait-1',
  run_id: 'run-1',
  kind: 'answer',
  questions: [
    {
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
  ]
}

const ORDINARY_WAITPOINT = {
  id: 'wait-1',
  run_id: 'run-1',
  kind: 'answer',
  questions: [
    {
      question_id: 'season',
      question: '你最喜欢哪个季节？',
      options: [
        { label: '春天', value: '春天' },
        { label: '夏天', value: '夏天' }
      ],
      multi_select: false,
      allow_other: true
    }
  ]
}

/** 装配真实对话页，并让线程停在给定的等待点上。 */
async function setupWaiting(t, waitpoint, { resume } = {}) {
  const stops = []
  const { state, agentApi, agentStore, runtime } = await mountSessionWorkspace(t, undefined, {
    threadId: 'thread',
    stubChildren: true,
    runtime: {
      // 续跑被接收后的流与历史刷新不在本测试范围内
      startRunStream: async () => {},
      reconcileTurnHistory: async () => {},
      requestTurnCancellation: async (id) => {
        stops.push(id)
        return false
      }
    }
  })
  // 提交失败时对话页会走统一错误提示（界面提示，不在本测试范围内）
  t.mock.method(message, 'error', () => {})
  t.mock.method(console, 'error', () => {})
  const threadState = state.getThreadState('thread')
  Object.assign(threadState, {
    currentTurnId: 'turn-1',
    activeRunId: 'run-1',
    turnStatus: 'requires_action',
    approvalSubmitting: false,
    cancellationPending: false,
    pendingInterrupt: pendingInterruptFromWaitpoint(waitpoint, 'thread')
  })
  const resumes = []
  t.mock.method(agentApi, 'getThreadTurn', async () => ({
    id: 'turn-1',
    status: 'requires_action',
    pisuan: { current_run_id: 'run-1', waitpoint }
  }))
  t.mock.method(agentApi, 'resumeThreadTurn', async (threadId, payload) => {
    resumes.push({ threadId, payload })
    return resume ? resume() : { run_id: 'run-2' }
  })
  // 真实应用里是 ThreadTimeline 为当前线程持有观察（对话页不渲染模板，这里不会挂载）。
  // 线程的最后一个观察者释放时状态会被清理，所以提交期间必须有人持有。
  t.after(runtime.observeThread('thread', {}))
  return { state, agentApi, agentStore, threadState, resumes, stops }
}

test('插槽表单：显示表单而不是通用弹窗，表单上下文来自等待点', async (t) => {
  const { state } = await setupWaiting(t, SLOT_WAITPOINT)
  assert.equal(state.currentTurnAction.value.kind, 'slot_form')
  assert.deepEqual(state.currentTurnAction.value.form, SLOT_WAITPOINT.form)
  assert.equal(state.currentSlotFormVisible.value, true)
  assert.equal(state.currentGenericQuestionVisible.value, false)
  assert.equal(state.currentRecommendationVisible.value, false)
  assert.equal(state.currentToolApprovalVisible.value, false)
})

test('插槽表单提交的答案经过上游的 resume 流程，逐题覆盖并保持顺序', async (t) => {
  const { state, resumes } = await setupWaiting(t, SLOT_WAITPOINT)
  const answer = { capacity: '某矿 1.2 Mt/a', water_volume: '3200', water_source: '' }
  assert.equal(await state.submitTurnAction(answer, 'wait-1'), true)
  assert.deepEqual(resumes, [
    {
      threadId: 'thread',
      payload: {
        turn_id: 'turn-1',
        waitpoint_id: 'wait-1',
        response: {
          type: 'answer',
          answers: [
            { question_id: 'capacity', answer: '某矿 1.2 Mt/a' },
            { question_id: 'water_volume', answer: '3200' },
            { question_id: 'water_source', answer: '' }
          ]
        },
        idempotency_key: 'resume-wait-1'
      }
    }
  ])
  assert.equal(state.currentSlotFormVisible.value, false)
})

test('插槽表单缺少某一题的答案时不提交，并给出提示', async (t) => {
  const { state, resumes } = await setupWaiting(t, SLOT_WAITPOINT)
  assert.equal(
    await state.submitTurnAction({ capacity: '某矿 1.2 Mt/a', water_volume: '3200' }, 'wait-1'),
    false
  )
  assert.deepEqual(resumes, [])
  assert.equal(state.approvalError.value, '请回答全部问题后再提交')
  assert.equal(state.currentSlotFormVisible.value, true)
})

test('提交请求本身失败时等待点保留，原因回传给对话框', async (t) => {
  const { state, resumes } = await setupWaiting(t, SECTION_WAITPOINT, {
    resume: () => {
      throw new Error('暂时无法提交')
    }
  })
  assert.equal(await state.submitTurnAction({ section: '3.2' }, 'wait-1'), false)
  assert.equal(resumes.length, 1)
  assert.equal(state.turnActionError.value, '暂时无法提交')
  assert.equal(state.currentRecommendationVisible.value, true)
  assert.equal(state.currentTurnAction.value.waitpointId, 'wait-1')
})

test('对话的工作目录失效后：卡片保留并提示原因，提交入口关闭', async (t) => {
  const unavailable = Object.assign(new Error('工作目录不可用'), {
    response: { data: { detail: { code: 'session_workdir_unavailable' } } }
  })
  const { state, threadState } = await setupWaiting(t, SLOT_WAITPOINT, {
    resume: () => {
      throw unavailable
    }
  })
  // 续跑被拒且原因是工作目录失效：显示服务端给的具体原因
  const answer = { capacity: '某矿 1.2 Mt/a', water_volume: '3200', water_source: '' }
  assert.equal(await state.submitTurnAction(answer, 'wait-1'), false)
  assert.equal(state.threadWorkdirUnavailable.value, true)
  assert.equal(state.turnActionError.value, '工作目录不可用')

  // 之后同一线程上出现新的等待点：具体原因已过期，改为通用的提示，卡片仍在但不能再提交
  const next = { ...SLOT_WAITPOINT, id: 'wait-2', run_id: 'run-2' }
  Object.assign(threadState, {
    currentTurnId: 'turn-2',
    activeRunId: 'run-2',
    pendingInterrupt: pendingInterruptFromWaitpoint(next, 'thread')
  })
  await nextTick()
  assert.equal(state.currentTurnAction.value.waitpointId, 'wait-2')
  assert.equal(state.turnActionError.value, state.workdirUnavailableMessage)
  assert.equal(state.currentSlotFormVisible.value, true)
})

test('推荐卡：显示推荐对话框，并带上它处于哪一步', async (t) => {
  const { state } = await setupWaiting(t, SECTION_WAITPOINT)
  assert.equal(state.currentTurnAction.value.kind, 'template_recommendation')
  assert.equal(state.currentTurnAction.value.recommendationStage, 'section')
  assert.equal(state.currentRecommendationVisible.value, true)
  assert.equal(state.currentSlotFormVisible.value, false)
  assert.equal(state.currentGenericQuestionVisible.value, false)
})

test('推荐卡的答案同样逐题提交：选中的节，或卡里的停止项', async (t) => {
  const { state, resumes } = await setupWaiting(t, SECTION_WAITPOINT)
  assert.equal(await state.submitTurnAction({ section: '3.3' }, 'wait-1'), true)
  assert.deepEqual(resumes[0].payload.response, {
    type: 'answer',
    answers: [{ question_id: 'section', answer: '3.3' }]
  })
})

test('取消定制对话框是请求停止本轮任务，不是带着答案续跑', async (t) => {
  const { state, resumes, stops } = await setupWaiting(t, SLOT_WAITPOINT)
  assert.equal(await state.cancelTurnAction('wait-1'), false)
  assert.deepEqual(stops, ['thread'])
  assert.deepEqual(resumes, [])
  // 停止请求未获确认时等待点保留，对话框上显示提示
  assert.equal(state.currentSlotFormVisible.value, true)
  assert.equal(state.approvalError.value, '停止请求未确认，请重试。')
})

test('普通问答仍走通用弹窗，两个定制对话框不显示', async (t) => {
  const { state } = await setupWaiting(t, ORDINARY_WAITPOINT)
  assert.equal(state.currentTurnAction.value.kind, 'question')
  assert.equal(state.currentGenericQuestionVisible.value, true)
  assert.equal(state.currentSlotFormVisible.value, false)
  assert.equal(state.currentRecommendationVisible.value, false)
})

test('模板里三个对话框各自绑定到对应的可见性、失败原因与提交入口', () => {
  const source = readFileSync(
    new URL('../../src/modules/session/ui/SessionThreadView.vue', import.meta.url),
    'utf8'
  )
  // 取 <Name ... /> 这一整段标签文本
  const tag = (name) => {
    const start = source.indexOf(`<${name}\n`)
    assert.ok(start >= 0, `模板里没有 <${name}>`)
    return source.slice(start, source.indexOf('/>', start))
  }

  const modal = tag('HumanApprovalModal')
  assert.match(modal, /:visible="currentGenericQuestionVisible"/)
  assert.match(modal, /:waitpoint-id="currentTurnAction\?\.waitpointId"/)
  assert.match(modal, /:kind="currentTurnAction\?\.kind"/)
  assert.match(modal, /:error="turnActionError"/)
  assert.match(modal, /:submit-disabled="threadWorkdirUnavailable"/)
  assert.match(modal, /@submit="submitTurnAction"/)
  assert.match(modal, /@cancel="cancelTurnAction"/)

  // 两个定制对话框自己不发 waitpointId，由模板补上；提交入口与通用弹窗是同一对
  const custom = [
    [
      'SlotFormDialog',
      'currentSlotFormVisible',
      ':form="currentTurnAction\\?\\.form"',
      ':form-key="currentTurnAction\\?\\.waitpointId"'
    ],
    [
      'TemplateRecommendDialog',
      'currentRecommendationVisible',
      ':stage="currentTurnAction\\?\\.recommendationStage"',
      ':dialog-key="currentTurnAction\\?\\.waitpointId"'
    ]
  ]
  for (const [name, visible, extra, key] of custom) {
    const markup = tag(name)
    assert.match(markup, new RegExp(`:visible="${visible}"`), name)
    assert.match(markup, /:questions="currentTurnAction\?\.questions"/, name)
    assert.match(markup, new RegExp(extra), name)
    assert.match(markup, new RegExp(key), name)
    assert.match(markup, /:error="turnActionError"/, name)
    assert.match(markup, /:submit-disabled="threadWorkdirUnavailable"/, name)
    assert.match(
      markup,
      /@submit="\(answer\) => submitTurnAction\(answer, currentTurnAction\?\.waitpointId\)"/,
      name
    )
    assert.match(markup, /@cancel="cancelTurnAction\(currentTurnAction\?\.waitpointId\)"/, name)
  }
})
