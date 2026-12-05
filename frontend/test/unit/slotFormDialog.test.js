/** 插槽填写表单（来自 localized 的定制对话框）在接入上游 0.8 等待点模型后的行为。

[pisuan-custom] 上游服务端要求回答覆盖等待点的全部问题并保持顺序，缺键会被整条拒绝
（agents/services/turns.py::_validate_resume_response）。表单接收的是等待点里的线上格式问题，
提交出去的是 {question_id: answer}。

渲染工具与上游 humanApprovalModal.test.js 一致：自定义 renderer + vite dev server 编译真实的 .vue。
对话框挂在传送门里，所以渲染器额外提供 querySelector。
 */

import assert from 'node:assert/strict'
import test from 'node:test'

import { createRenderer, h, nextTick, ref } from 'vue'
import { createTestServer } from '../helpers/createTestServer.js'
import { compileScript, parse } from 'vue/compiler-sfc'
import { readFileSync } from 'node:fs'

// ── 最小 DOM ────────────────────────────────────────────────────────────────
// 节点带 classList：visible 由假变真时 <Transition> 会跑进场钩子。
const makeNode = (type) => {
  const node = { type, children: [], props: {}, style: {}, parent: null, text: '', focused: false }
  node.classList = { add() {}, remove() {} }
  node.focus = () => {
    node.focused = true
  }
  return node
}
// 传送门的目标；对话框的内容挂在这里
const body = makeNode('body')

const renderer = createRenderer({
  createElement: makeNode,
  createText: (text) => ({ ...makeNode('text'), text }),
  createComment: (text) => ({ ...makeNode('comment'), text }),
  insert: (child, parent, anchor = null) => {
    child.parent = parent
    const index = anchor ? parent.children.indexOf(anchor) : -1
    if (index < 0) parent.children.push(child)
    else parent.children.splice(index, 0, child)
  },
  remove: (child) => {
    const index = child.parent?.children.indexOf(child) ?? -1
    if (index >= 0) child.parent.children.splice(index, 1)
  },
  setText: (node, text) => (node.text = text),
  setElementText: (node, text) => ((node.text = text), (node.children = [])),
  parentNode: (node) => node.parent,
  nextSibling: (node) => node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
  patchProp: (node, key, _oldValue, value) => (node.props[key] = value),
  querySelector: (selector) => (selector === 'body' ? body : null)
})

const findAll = (node, predicate, found = []) => {
  if (predicate(node)) found.push(node)
  for (const child of node.children || []) findAll(child, predicate, found)
  return found
}
// v-if 的占位是注释节点，不计入文本
const textContent = (node) =>
  [node.type === 'comment' ? '' : node.text, ...(node.children || []).map(textContent)].join('')
const trim = (node) => textContent(node).replace(/\s+/g, ' ').trim()
// 静态 class 与 :class 会合并成一个字符串，按单个类名找
const hasClass = (node, name) =>
  String(node.props.class || '')
    .split(/\s+/)
    .includes(name)
const dialog = () => findAll(body, (n) => n.props.role === 'dialog')[0]
const primaryButton = () =>
  findAll(body, (n) => hasClass(n, 'slot-btn') && hasClass(n, 'is-primary'))[0]
const secondaryButton = () =>
  findAll(dialog(), (n) => hasClass(n, 'slot-btn') && hasClass(n, 'is-secondary'))[0]
const closeButton = () => findAll(dialog(), (n) => n.props['aria-label'] === '关闭表单')[0]
// 待补项的输入框；预填项的输入框带 aria-label（它不在 label 里）
const pendingInputs = () =>
  findAll(dialog(), (n) => n.type === 'input' && n.props.type === 'text' && !n.props['aria-label'])

// ── 线上格式的样例 ──────────────────────────────────────────────────────────
const QUESTIONS = [
  {
    question_id: 'capacity',
    question: '生产规模',
    kind: 'slot',
    unit: 'Mt/a',
    value: '某矿 1.2 Mt/a',
    origin: 'template',
    confidence: '高'
  },
  {
    question_id: 'water_volume',
    question: '矿井涌水量',
    kind: 'slot',
    unit: 'm³/d',
    example: '3200',
    help: '正常涌水量',
    required: true
  },
  { question_id: 'water_source', question: '水源', kind: 'slot', required: false }
]
const FORM = {
  title: '填写本节数据',
  kicker: '写作表单 · 第 3 步 / 共 4 步',
  section: '3.2 矿井涌水量预测',
  breadcrumb: ['第三章', '矿井涌水量预测'],
  template: { name: '水文类比法', stages: ['定源', '类比', '结论'], slot_count: 8 },
  note: '数值保留一位小数',
  submit_label: '填入模板，生成草稿',
  cancel_label: '先停一下'
}

let server
let SlotFormDialog

test('setup', async () => {
  globalThis.document = {
    body: { style: {} },
    activeElement: null,
    addEventListener() {},
    removeEventListener() {}
  }
  // 过渡时长为 0，且 requestAnimationFrame 同步执行：进场 / 离场钩子当场走完，不留定时器。
  // 用 setTimeout 的话回调可能在 teardown 之后才触发，测试结束后仍有异步活动。
  globalThis.window = {
    getComputedStyle: () => ({
      transitionDelay: '0s',
      transitionDuration: '0s',
      animationDelay: '0s',
      animationDuration: '0s'
    })
  }
  globalThis.requestAnimationFrame = (callback) => callback()
  server = await createTestServer({
    server: { middlewareMode: true, hmr: false },
    appType: 'custom',
    plugins: [
      {
        name: 'slot-form-dialog-test',
        resolveId: (id) => (id === 'virtual:slot-form-dialog-test' ? `\0${id}` : null),
        load: (id) => {
          if (id !== '\0virtual:slot-form-dialog-test') return null
          const { descriptor } = parse(
            readFileSync(
              new URL('../../src/modules/session/ui/SlotFormDialog.vue', import.meta.url),
              'utf8'
            )
          )
          return compileScript(descriptor, { id: 'slot-form-dialog-test', inlineTemplate: true })
            .content
        }
      }
    ]
  })
  SlotFormDialog = (await server.ssrLoadModule('virtual:slot-form-dialog-test')).default
})

/** props 在渲染函数里读取，ref 变化才会触发重渲染。 */
const mountDialog = (props) => {
  const host = makeNode('root')
  const app = renderer.createApp(() => h(SlotFormDialog, { ...FORM_DEFAULTS, ...props() }))
  app.mount(host)
  return app
}
const FORM_DEFAULTS = { visible: true, questions: QUESTIONS, form: FORM, formKey: 'wait-1' }

test('全 slot 的问题渲染为表单：文案来自 form，必填与选填分开，预填项单独列出', async () => {
  const app = mountDialog(() => ({}))
  try {
    await nextTick()
    await nextTick()
    assert.equal(findAll(body, (n) => n.props.role === 'dialog').length, 1)
    assert.equal(trim(findAll(body, (n) => n.props.id === 'slot-form-title')[0]), '填写本节数据')
    assert.equal(trim(findAll(body, (n) => n.props.class === 'slot-form-kicker')[0]), FORM.kicker)
    // 左侧上下文：节、面包屑、模板
    const context = findAll(body, (n) => n.props.class === 'slot-context')[0]
    const contextText = trim(context)
    for (const expected of [
      '3.2',
      '矿井涌水量预测',
      '第三章/矿井涌水量预测',
      '水文类比法',
      '共 8 个插槽'
    ]) {
      assert.ok(contextText.includes(expected), contextText)
    }
    // 预填项在左侧只读展示（值后面另带单位），右侧只有待补的两项
    assert.equal(findAll(context, (n) => hasClass(n, 'slot-auto-row')).length, 1)
    assert.equal(
      trim(findAll(context, (n) => hasClass(n, 'slot-auto-value'))[0]),
      '某矿 1.2 Mt/a Mt/a'
    )
    const fields = findAll(dialog(), (n) => hasClass(n, 'slot-field'))
    assert.deepEqual(
      fields.map((field) => trim(findAll(field, (n) => hasClass(n, 'slot-field-label'))[0])),
      ['矿井涌水量*m³/d', '水源选填']
    )
    // 底部：必填合计含预填项（它有值，算已填），选填单独计数；文案取自 form
    const foot = trim(findAll(dialog(), (n) => hasClass(n, 'slot-foot-summary'))[0])
    assert.equal(foot, '1 / 2 项必填 · 1 项选填')
    assert.equal(trim(primaryButton()), '填入模板，生成草稿')
    assert.equal(trim(secondaryButton()), '先停一下')
  } finally {
    app.unmount()
  }
})

test('必填项未填时不能提交：标出缺的那一项，且不发 submit', async () => {
  const submissions = []
  const app = mountDialog(() => ({ onSubmit: (answer) => submissions.push(answer) }))
  try {
    await nextTick()
    await nextTick()
    primaryButton().props.onClick()
    await nextTick()
    assert.deepEqual(submissions, [])
    assert.equal(
      trim(findAll(dialog(), (n) => n.props.class === 'slot-foot-missing')[0]),
      '还差 1 项'
    )
    const invalid = findAll(
      dialog(),
      (n) => hasClass(n, 'slot-input-shell') && hasClass(n, 'is-invalid')
    )
    assert.equal(invalid.length, 1)
    assert.equal(primaryButton().props['aria-disabled'], true)
  } finally {
    app.unmount()
  }
})

test('提交的答案覆盖全部问题并保持顺序：预填值原样带回，选填项留空提交空字符串', async () => {
  const submissions = []
  const app = mountDialog(() => ({ onSubmit: (answer) => submissions.push(answer) }))
  try {
    await nextTick()
    await nextTick()
    const inputs = pendingInputs()
    assert.equal(inputs.length, 2)
    inputs[0].props.onInput({ target: { value: '  3200  ' } })
    await nextTick()
    assert.equal(primaryButton().props['aria-disabled'], false)
    primaryButton().props.onClick()

    assert.deepEqual(submissions, [
      { capacity: '某矿 1.2 Mt/a', water_volume: '3200', water_source: '' }
    ])
    assert.deepEqual(Object.keys(submissions[0]), ['capacity', 'water_volume', 'water_source'])
    // 提交后进入提交中状态，按钮禁用，再点也不再发出
    await nextTick()
    assert.equal(primaryButton().props.disabled, true)
    primaryButton().props.onClick()
    assert.equal(submissions.length, 1)
  } finally {
    app.unmount()
  }
})

test('关闭叉与取消按钮发出 cancel；提交进行中两者都不再响应', async () => {
  const cancels = []
  const app = mountDialog(() => ({ onCancel: () => cancels.push(1) }))
  try {
    await nextTick()
    await nextTick()
    closeButton().props.onClick()
    assert.equal(cancels.length, 1)
    secondaryButton().props.onClick()
    assert.equal(cancels.length, 2)

    pendingInputs()[0].props.onInput({ target: { value: '3200' } })
    await nextTick()
    primaryButton().props.onClick()
    await nextTick()
    assert.equal(closeButton().props.disabled, true)
    closeButton().props.onClick()
    secondaryButton().props.onClick()
    assert.equal(cancels.length, 2)
  } finally {
    app.unmount()
  }
})

test('不可见时不渲染；换到新的等待点后已填内容清空', async () => {
  const visible = ref(false)
  const formKey = ref('wait-1')
  const app = mountDialog(() => ({ visible: visible.value, formKey: formKey.value }))
  try {
    await nextTick()
    assert.equal(findAll(body, (n) => n.props.role === 'dialog').length, 0)

    visible.value = true
    await nextTick()
    await nextTick()
    pendingInputs()[0].props.onInput({ target: { value: '3200' } })
    await nextTick()
    assert.equal(pendingInputs()[0].props.value, '3200')

    formKey.value = 'wait-2'
    await nextTick()
    assert.equal(pendingInputs()[0].props.value, '')
  } finally {
    app.unmount()
  }
})

test('提交失败的原因显示在表单里，并解除提交中状态以便重试', async () => {
  const submissions = []
  const error = ref('')
  const app = mountDialog(() => ({
    error: error.value,
    onSubmit: (answer) => submissions.push(answer)
  }))
  try {
    await nextTick()
    await nextTick()
    pendingInputs()[0].props.onInput({ target: { value: '3200' } })
    await nextTick()
    primaryButton().props.onClick()
    await nextTick()
    assert.equal(primaryButton().props.disabled, true)
    assert.equal(findAll(dialog(), (n) => n.props.role === 'alert').length, 0)

    // 上游在提交失败时保留等待点，并把原因传回卡片
    error.value = '暂时无法提交'
    await nextTick()
    const alert = findAll(dialog(), (n) => n.props.role === 'alert')[0]
    assert.equal(trim(alert), '暂时无法提交')
    assert.ok(dialog().props['aria-describedby'].split(' ').includes(alert.props.id))
    assert.equal(primaryButton().props.disabled, false)

    // 同一张表单可以直接重试，已填内容保留
    primaryButton().props.onClick()
    assert.equal(submissions.length, 2)
    assert.deepEqual(submissions[1], submissions[0])
  } finally {
    app.unmount()
  }
})

test('任务不可继续时禁用提交、显示原因，取消入口保留', async () => {
  const submissions = []
  const cancels = []
  const reason = '该对话的工作目录已不存在或不可访问，只能查看历史记录。'
  const app = mountDialog(() => ({
    submitDisabled: true,
    error: reason,
    onSubmit: (answer) => submissions.push(answer),
    onCancel: () => cancels.push(1)
  }))
  try {
    await nextTick()
    await nextTick()
    // 即使必填项已填，也不能提交
    pendingInputs()[0].props.onInput({ target: { value: '3200' } })
    await nextTick()
    assert.equal(primaryButton().props.disabled, true)
    primaryButton().props.onClick()
    assert.equal(submissions.length, 0)
    assert.equal(trim(findAll(dialog(), (n) => n.props.role === 'alert')[0]), reason)

    secondaryButton().props.onClick()
    closeButton().props.onClick()
    assert.equal(cancels.length, 2)
  } finally {
    app.unmount()
  }
})

// 用例按声明顺序执行，teardown 必须排在最后一个
test('teardown', async () => {
  await server.close()
  delete globalThis.document
  delete globalThis.window
  delete globalThis.requestAnimationFrame
})
