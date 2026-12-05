/** 模板推荐对话框（来自 localized 的定制对话框）在接入上游 0.8 等待点模型后的行为。

[pisuan-custom] 逐节写作的候选推荐卡（选节卡、选模板卡）由这个对话框呈现，答案格式与通用问答
一致：{question_id: answer}。对话页把等待点里的线上格式问题原样传进来，这里的样例也是线上格式。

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
  const node = { type, children: [], props: {}, style: {}, parent: null, text: '' }
  node.classList = { add() {}, remove() {} }
  node.focus = () => {}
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
  findAll(dialog(), (n) => hasClass(n, 'tr-btn') && hasClass(n, 'is-primary'))[0]
const stopButton = () =>
  findAll(dialog(), (n) => hasClass(n, 'tr-btn') && hasClass(n, 'is-ghost'))[0]
const closeButton = () => findAll(dialog(), (n) => n.props['aria-label'] === '关闭推荐弹窗')[0]
const radios = () => findAll(dialog(), (n) => n.props.role === 'radio')
const customInput = () => findAll(dialog(), (n) => n.props.id === 'template-recommend-custom')[0]
const radioByValue = (value) =>
  radios()[
    radios().findIndex(
      (node) => findAll(node, (n) => n.props.type === 'radio')[0]?.props.value === value
    )
  ]

// ── 线上格式的样例（取自 template-recommender 技能约定的卡片）────────────────
const SECTION_CARD = {
  question_id: 'section',
  question: '目标范围共 8 节，已完成 2 节。建议下一节写 3.2 矿井涌水量预测，写哪一节？',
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
  question: '3.2 矿井涌水量预测找到 2 份模板，用哪份？',
  options: [
    {
      label: '模板库｜水文类比法（推荐）',
      value: 'TPL_a1',
      description:
        '来源：模板库｜插槽：5 项\n结构：类比矿确定 → 系数换算 → 结果\n预览：采用水文类比法预测矿井涌水量。\n\n详情：\n完整模板：采用{{方法}}预测，{{结果}}。\n插槽清单：方法、矿名、系数、结果\n适用：涌水量预测'
    },
    {
      label: '样例参照｜某矿涌水量',
      value: 'SAMPLE_b2',
      description: '来源：样例参照\n预览：某矿正常涌水量 3200 m³/d。'
    },
    { label: '都不用，按常规写法', value: 'no_template' }
  ],
  multi_select: false,
  allow_other: true
}

let server
let TemplateRecommendDialog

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
        name: 'template-recommend-dialog-test',
        resolveId: (id) => (id === 'virtual:template-recommend-dialog-test' ? `\0${id}` : null),
        load: (id) => {
          if (id !== '\0virtual:template-recommend-dialog-test') return null
          const { descriptor } = parse(
            readFileSync(
              new URL('../../src/modules/session/ui/TemplateRecommendDialog.vue', import.meta.url),
              'utf8'
            )
          )
          return compileScript(descriptor, {
            id: 'template-recommend-dialog-test',
            inlineTemplate: true
          }).content
        }
      }
    ]
  })
  TemplateRecommendDialog = (await server.ssrLoadModule('virtual:template-recommend-dialog-test'))
    .default
})

const DEFAULTS = { visible: true, questions: [SECTION_CARD], dialogKey: 'wait-1' }

/** props 在渲染函数里读取，ref 变化才会触发重渲染。 */
const mountDialog = (props) => {
  const host = makeNode('root')
  const app = renderer.createApp(() => h(TemplateRecommendDialog, { ...DEFAULTS, ...props() }))
  app.mount(host)
  return app
}
const settle = async () => {
  await nextTick()
  await nextTick()
}

test('选节卡：首选的节默认选中，底部是卡里的停止项', async () => {
  const app = mountDialog(() => ({}))
  try {
    await settle()
    assert.equal(findAll(body, (n) => n.props.role === 'dialog').length, 1)
    // 推荐的节、另一个节；「先停一下」是停止项，不在候选列表里
    assert.deepEqual(
      radios().map((node) => node.props['aria-checked']),
      [true, false]
    )
    assert.equal(trim(primaryButton()), '继续下一步')
    assert.equal(primaryButton().props.disabled, false)
    assert.equal(trim(stopButton()), '先停一下')
    assert.equal(customInput().props.placeholder, '例如 6.1.5 水源可供水量')
  } finally {
    app.unmount()
  }
})

test('主按钮提交所选选项：答案是 {question_id: 选项 value}', async () => {
  const submissions = []
  const app = mountDialog(() => ({ onSubmit: (answer) => submissions.push(answer) }))
  try {
    await settle()
    primaryButton().props.onClick()
    assert.deepEqual(submissions, [{ section: '3.2' }])

    // 提交后进入提交中状态：按钮禁用，再点也不再发出
    await nextTick()
    assert.equal(primaryButton().props.disabled, true)
    primaryButton().props.onClick()
    assert.equal(submissions.length, 1)
  } finally {
    app.unmount()
  }
})

test('换选另一个节后提交该项', async () => {
  const submissions = []
  const app = mountDialog(() => ({ onSubmit: (answer) => submissions.push(answer) }))
  try {
    await settle()
    radioByValue('3.3').props.onClick()
    await nextTick()
    assert.deepEqual(
      radios().map((node) => node.props['aria-checked']),
      [false, true]
    )
    primaryButton().props.onClick()
    assert.deepEqual(submissions, [{ section: '3.3' }])
  } finally {
    app.unmount()
  }
})

test('自行输入节名：提交「自行填写」对象，主按钮与提示随之变化', async () => {
  const submissions = []
  const app = mountDialog(() => ({ onSubmit: (answer) => submissions.push(answer) }))
  try {
    await settle()
    customInput().props.onInput({ target: { value: '  3.5 瓦斯抽采  ' } })
    await nextTick()
    // 自行输入后原先选中的节被取消，答案里不带已选项
    assert.equal(radios()[0].props['aria-checked'], false)
    assert.equal(trim(primaryButton()), '继续下一步')
    primaryButton().props.onClick()
    assert.deepEqual(submissions, [
      { section: { type: 'other', text: '3.5 瓦斯抽采', selected: [] } }
    ])
  } finally {
    app.unmount()
  }
})

test('选模板卡：从选项说明里读出插槽数，提交模板的 value；备用项同样可提交', async () => {
  const submissions = []
  const app = mountDialog(() => ({
    questions: [TEMPLATE_CARD],
    stage: 'template',
    onSubmit: (answer) => submissions.push(answer)
  }))
  try {
    await settle()
    // 两份候选 + 备用项「都不用，按常规写法」
    assert.equal(radios().length, 3)
    assert.equal(trim(primaryButton()), '用这份模板，补全 5 项')
    primaryButton().props.onClick()
    assert.deepEqual(submissions, [{ template: 'TPL_a1' }])
  } finally {
    app.unmount()
  }

  submissions.length = 0
  const fallbackApp = mountDialog(() => ({
    questions: [TEMPLATE_CARD],
    onSubmit: (answer) => submissions.push(answer)
  }))
  try {
    await settle()
    radioByValue('no_template').props.onClick()
    await nextTick()
    assert.equal(trim(primaryButton()), '按常规写法继续')
    primaryButton().props.onClick()
    assert.deepEqual(submissions, [{ template: 'no_template' }])
  } finally {
    fallbackApp.unmount()
  }
})

test('停止按钮：卡里有停止项时把它作为答案提交，agent 继续运行并收尾', async () => {
  const submissions = []
  const cancels = []
  const app = mountDialog(() => ({
    onSubmit: (answer) => submissions.push(answer),
    onCancel: () => cancels.push(1)
  }))
  try {
    await settle()
    stopButton().props.onClick()
    assert.deepEqual(submissions, [{ section: '__stop__' }])
    assert.equal(cancels.length, 0)
  } finally {
    app.unmount()
  }
})

test('卡里没有停止项时，停止按钮与关闭叉发出 cancel；提交进行中两者都不响应', async () => {
  const cancels = []
  const withoutStop = { ...SECTION_CARD, options: SECTION_CARD.options.slice(0, 2) }
  const app = mountDialog(() => ({
    questions: [withoutStop],
    onCancel: () => cancels.push(1)
  }))
  try {
    await settle()
    assert.equal(trim(stopButton()), '先停一下')
    stopButton().props.onClick()
    closeButton().props.onClick()
    assert.equal(cancels.length, 2)
  } finally {
    app.unmount()
  }

  cancels.length = 0
  const submittingApp = mountDialog(() => ({ onCancel: () => cancels.push(1) }))
  try {
    await settle()
    primaryButton().props.onClick()
    await nextTick()
    assert.equal(closeButton().props.disabled, true)
    closeButton().props.onClick()
    stopButton().props.onClick()
    assert.equal(cancels.length, 0)
  } finally {
    submittingApp.unmount()
  }
})

test('不可见时不渲染；换到新的等待点后恢复为可选、可提交', async () => {
  const visible = ref(false)
  const dialogKey = ref('wait-1')
  const app = mountDialog(() => ({ visible: visible.value, dialogKey: dialogKey.value }))
  try {
    await nextTick()
    assert.equal(findAll(body, (n) => n.props.role === 'dialog').length, 0)

    visible.value = true
    await settle()
    customInput().props.onInput({ target: { value: '3.5 瓦斯抽采' } })
    await nextTick()
    primaryButton().props.onClick()
    await nextTick()
    assert.equal(primaryButton().props.disabled, true)

    dialogKey.value = 'wait-2'
    await nextTick()
    assert.equal(customInput().props.value, '')
    assert.deepEqual(
      radios().map((node) => node.props['aria-checked']),
      [true, false]
    )
    assert.equal(primaryButton().props.disabled, false)
  } finally {
    app.unmount()
  }
})

test('提交失败的原因显示在对话框里，并解除提交中状态以便重试', async () => {
  const submissions = []
  const error = ref('')
  const app = mountDialog(() => ({
    error: error.value,
    onSubmit: (answer) => submissions.push(answer)
  }))
  try {
    await settle()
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

    // 同一张卡可以直接重试，选中项保留
    primaryButton().props.onClick()
    assert.equal(submissions.length, 2)
    assert.deepEqual(submissions[1], submissions[0])
  } finally {
    app.unmount()
  }
})

test('任务不可继续时禁用主按钮、显示原因，关闭与停止仍可发出', async () => {
  const submissions = []
  const cancels = []
  const reason = '该对话的工作目录已不存在或不可访问，只能查看历史记录。'
  // 卡里没有停止项：停止按钮是取消入口
  const withoutStop = { ...SECTION_CARD, options: SECTION_CARD.options.slice(0, 2) }
  const app = mountDialog(() => ({
    questions: [withoutStop],
    submitDisabled: true,
    error: reason,
    onSubmit: (answer) => submissions.push(answer),
    onCancel: () => cancels.push(1)
  }))
  try {
    await settle()
    assert.equal(primaryButton().props.disabled, true)
    primaryButton().props.onClick()
    customInput().props.onInput({ target: { value: '3.5 瓦斯抽采' } })
    await nextTick()
    assert.equal(primaryButton().props.disabled, true)
    primaryButton().props.onClick()
    assert.equal(submissions.length, 0)
    assert.equal(trim(findAll(dialog(), (n) => n.props.role === 'alert')[0]), reason)

    stopButton().props.onClick()
    closeButton().props.onClick()
    assert.equal(cancels.length, 2)
  } finally {
    app.unmount()
  }
})

test('任务不可继续时，卡里的停止项也只是停止，不作为答案提交', async () => {
  const submissions = []
  const cancels = []
  const app = mountDialog(() => ({
    submitDisabled: true,
    onSubmit: (answer) => submissions.push(answer),
    onCancel: () => cancels.push(1)
  }))
  try {
    await settle()
    stopButton().props.onClick()
    assert.deepEqual(submissions, [])
    assert.equal(cancels.length, 1)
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
