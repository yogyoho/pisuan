/** 审批 / 提问弹窗：来自 localized 的界面定制，与合并时为上游任务模型所做的适配。

[pisuan-custom] 这个组件两边都重写过：界面骨架取自 localized 的开发主线，数据契约取自上游。
同目录上游的 humanApprovalModal.test.js 验证的是上游「一题一屏」的翻页流程，在多题表单模式下
不适用（它断言主按钮是「下一步」）。本文件验证合并后的行为，覆盖上游测试没覆盖的部分：

- 多题表单模式（全部题铺开、一次提交）及其数据契约
- 逐项跳过，以及跳过的题以空答案提交（服务端要求回答覆盖全部问题）
- 选项说明折叠
- 关闭叉保留、上游的降级与错误显示在表单模式下同样生效

渲染工具与上游测试一致：自定义 renderer + vite dev server 编译真实的 .vue，能驱动交互。
 */

import assert from 'node:assert/strict'
import test from 'node:test'

import { createRenderer, h, nextTick, ref } from 'vue'
import { createTestServer } from '../helpers/createTestServer.js'
import { compileScript, parse } from 'vue/compiler-sfc'
import { readFileSync } from 'node:fs'

// ── 与上游 humanApprovalModal.test.js 相同的最小 DOM ────────────────────────

const makeNode = (type) => {
  const node = { type, children: [], props: {}, style: {}, parent: null, text: '' }
  node.focus = () => {
    node.focused = true
  }
  return node
}

// 模板里的 @click.stop.prevent 需要；这里的「事件」只是个带空方法的对象
const click = (node) => node.props.onClick({ stopPropagation: () => {}, preventDefault: () => {} })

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
  patchProp: (node, key, _oldValue, value) => (node.props[key] = value)
})

const findAll = (node, predicate, found = []) => {
  if (predicate(node)) found.push(node)
  for (const child of node.children || []) findAll(child, predicate, found)
  return found
}
const textContent = (node) => [node.text, ...(node.children || []).map(textContent)].join('')
const trim = (node) => textContent(node).replace(/\s+/g, ' ').trim()
// 表单模式底部那个统一的「提交」按钮（每题操作区里的 approve 按钮在表单模式下不渲染）
const formSubmitButton = (host) =>
  findAll(host, (n) => n.props.class === 'question-form-actions')[0]?.children[0]
const skipItemButtons = (host) =>
  findAll(
    host,
    (n) => n.type === 'button' && n.props.class === 'btn btn-skip' && trim(n) === '跳过此项'
  )

const CITY = {
  question_id: 'city',
  question: '城市？',
  options: [],
  multi_select: false,
  allow_other: true
}
const SEASON = {
  question_id: 'season',
  question: '季节？',
  options: [
    { label: '春天', value: 'spring' },
    { label: '夏天', value: 'summer' }
  ],
  multi_select: false,
  allow_other: true
}

let server
let Modal

test('setup', async () => {
  globalThis.window = {
    getComputedStyle: () => ({
      lineHeight: '20',
      paddingTop: '0',
      paddingBottom: '0',
      borderTopWidth: '0',
      borderBottomWidth: '0'
    })
  }
  server = await createTestServer({
    server: { middlewareMode: true, hmr: false },
    appType: 'custom',
    plugins: [
      {
        name: 'human-approval-modal-custom-test',
        resolveId: (id) => (id === 'virtual:human-approval-modal-custom-test' ? `\0${id}` : null),
        load: (id) => {
          if (id !== '\0virtual:human-approval-modal-custom-test') return null
          const { descriptor } = parse(
            readFileSync(
              new URL('../../src/modules/session/ui/HumanApprovalModal.vue', import.meta.url),
              'utf8'
            )
          )
          return compileScript(descriptor, {
            id: 'human-approval-modal-custom-test',
            inlineTemplate: true
          }).content
        }
      }
    ]
  })
  Modal = (await server.ssrLoadModule('virtual:human-approval-modal-custom-test')).default
})

test('多题进入表单模式：全部题同时可见、页眉显示题数、没有翻页按钮', async () => {
  const host = makeNode('root')
  const app = renderer.createApp(() =>
    h(Modal, {
      visible: true,
      questions: [CITY, SEASON, { ...SEASON, question_id: 'color', question: '颜色？' }]
    })
  )
  try {
    app.mount(host)
    await nextTick()
    assert.equal(findAll(host, (n) => n.props.class === 'question-form-item').length, 3)
    // 页眉的「3 项」是插值与静态文本两个节点，按其所在容器的整体文本断言
    const progress = findAll(host, (n) => n.props.class === 'question-progress')
    assert.equal(progress.length, 1)
    assert.equal(trim(progress[0]), '3 项')
    assert.equal(
      findAll(host, (n) => n.props['aria-label'] === '上一题' || n.props['aria-label'] === '下一题')
        .length,
      0
    )
    // 三题的输入框都在
    assert.equal(findAll(host, (n) => n.props.placeholder === '请输入你的回答…').length, 1)
    assert.equal(findAll(host, (n) => n.props.placeholder === '或自行填写回答').length, 2)
  } finally {
    app.unmount()
  }
})

test('表单模式一次提交全部答案，键顺序与问题顺序一致，并透传 waitpointId', async () => {
  const submissions = []
  const host = makeNode('root')
  const app = renderer.createApp(() =>
    h(Modal, {
      visible: true,
      questions: [CITY, SEASON],
      waitpointId: 'wait-form',
      onSubmit: (answer, waitpointId) => submissions.push({ answer, waitpointId })
    })
  )
  try {
    app.mount(host)
    // 两个 immediate watch（visible、normalizedQuestions）各自排了一个 nextTick，表单内容在第二个 tick 后才稳定
    await nextTick()
    await nextTick()
    const submit = () => formSubmitButton(host)
    assert.equal(submit().props.disabled, true, '未作答时不可提交')

    findAll(host, (n) => n.props.placeholder === '请输入你的回答…')[0].props.onInput({
      target: { value: '  杭州  ' }
    })
    await nextTick()
    assert.equal(submit().props.disabled, true, '还差一题，仍不可提交')

    // n.type 是 vnode 的标签名（'input'），HTML 的 type 属性在 n.props.type 上
    findAll(host, (n) => n.props.type === 'radio' && n.props.value === 'spring')[0].props.onChange()
    await nextTick()
    assert.equal(submit().props.disabled, false)
    submit().props.onClick()

    assert.deepEqual(submissions, [
      { answer: { city: '杭州', season: 'spring' }, waitpointId: 'wait-form' }
    ])
    assert.deepEqual(Object.keys(submissions[0].answer), ['city', 'season'])
  } finally {
    app.unmount()
  }
})

test('跳过的题以空字符串提交，而不是从答案里消失', async () => {
  // 服务端校验「回答必须覆盖等待点全部问题并保持顺序」，缺键会被整条拒绝。
  const submissions = []
  const host = makeNode('root')
  const app = renderer.createApp(() =>
    h(Modal, {
      visible: true,
      questions: [CITY, SEASON],
      onSubmit: (answer) => submissions.push(answer)
    })
  )
  try {
    app.mount(host)
    await nextTick()
    const skipButtons = () => skipItemButtons(host)
    assert.equal(skipButtons().length, 2, '表单模式下每题都可跳过')

    // 第一题正常作答，第二题跳过
    findAll(host, (n) => n.props.placeholder === '请输入你的回答…')[0].props.onInput({
      target: { value: '杭州' }
    })
    await nextTick()
    skipButtons()[1].props.onClick()
    await nextTick()
    assert.ok(findAll(host, (n) => trim(n) === '已跳过').length === 1)
    assert.ok(
      findAll(host, (n) => n.type === 'button' && trim(n) === '取消跳过').length === 1,
      '可取消跳过'
    )

    const submit = formSubmitButton(host)
    assert.equal(submit.props.disabled, false)
    submit.props.onClick()
    assert.deepEqual(submissions, [{ city: '杭州', season: '' }])
  } finally {
    app.unmount()
  }
})

test('全部跳过也能提交，答案覆盖每一道题', async () => {
  const submissions = []
  const host = makeNode('root')
  const app = renderer.createApp(() =>
    h(Modal, {
      visible: true,
      questions: [CITY, SEASON],
      onSubmit: (answer) => submissions.push(answer)
    })
  )
  try {
    app.mount(host)
    await nextTick()
    for (const button of skipItemButtons(host)) button.props.onClick()
    await nextTick()
    const submit = formSubmitButton(host)
    assert.equal(submit.props.disabled, false)
    submit.props.onClick()
    assert.deepEqual(submissions, [{ city: '', season: '' }])
  } finally {
    app.unmount()
  }
})

test('跳过后再作答，该题恢复正常提交', async () => {
  const submissions = []
  const host = makeNode('root')
  const app = renderer.createApp(() =>
    h(Modal, { visible: true, questions: [CITY], onSubmit: (answer) => submissions.push(answer) })
  )
  try {
    app.mount(host)
    await nextTick()
    // 单题是翻页模式，跳过按钮是「跳过」
    const skip = findAll(
      host,
      (n) => n.type === 'button' && n.props.class === 'btn btn-skip' && trim(n) === '跳过'
    )[0]
    skip.props.onClick()
    assert.deepEqual(submissions, [{ city: '' }], '最后一题点跳过即提交')

    // 新的一次：先不跳过，直接作答
    submissions.length = 0
    app.unmount()
    const host2 = makeNode('root')
    const app2 = renderer.createApp(() =>
      h(Modal, { visible: true, questions: [CITY], onSubmit: (answer) => submissions.push(answer) })
    )
    app2.mount(host2)
    await nextTick()
    findAll(host2, (n) => n.props.placeholder === '请输入你的回答…')[0].props.onInput({
      target: { value: '杭州' }
    })
    await nextTick()
    findAll(
      host2,
      (n) => n.type === 'button' && n.props.class === 'btn btn-approve'
    )[0].props.onClick()
    assert.deepEqual(submissions, [{ city: '杭州' }])
    app2.unmount()
  } finally {
    app.unmount()
  }
})

test('选项说明过长时提供「展开详情」，点击后说明获得 expanded 类', async () => {
  const long = '第一行\n第二行\n第三行\n第四行\n第五行'
  const questions = [
    {
      ...SEASON,
      options: [
        { label: '春天', value: 'spring', description: long },
        { label: '夏天', value: 'summer', description: '一句话' }
      ]
    }
  ]
  const host = makeNode('root')
  const app = renderer.createApp(() => h(Modal, { visible: true, questions }))
  try {
    app.mount(host)
    await nextTick()
    const toggles = findAll(
      host,
      (n) => n.type === 'button' && n.props.class === 'option-details-toggle'
    )
    assert.equal(toggles.length, 1, '只有长说明才有开关')
    const description = findAll(host, (n) => n.props.id === toggles[0].props['aria-controls'])[0]
    assert.ok(description)
    assert.equal(description.props.class.includes('expanded'), false)
    assert.equal(toggles[0].props['aria-expanded'], false)

    click(toggles[0])
    await nextTick()
    assert.equal(
      findAll(host, (n) => n.props.id === description.props.id)[0].props.class.includes('expanded'),
      true
    )
    assert.equal(
      findAll(host, (n) => n.type === 'button' && n.props.class === 'option-details-toggle')[0]
        .props['aria-expanded'],
      true
    )
  } finally {
    app.unmount()
  }
})

test('页眉保留关闭叉，可访问名称为「关闭问题」；没有「停止本轮」文字按钮', async () => {
  const cancels = []
  const host = makeNode('root')
  const app = renderer.createApp(() =>
    h(Modal, {
      visible: true,
      questions: [SEASON],
      waitpointId: 'wait-x',
      onCancel: (id) => cancels.push(id)
    })
  )
  try {
    app.mount(host)
    await nextTick()
    const close = findAll(host, (n) => n.props['aria-label'] === '关闭问题')
    assert.equal(close.length, 1)
    assert.equal(findAll(host, (n) => n.type === 'button' && trim(n) === '停止本轮').length, 0)
    // 关闭叉走取消，并带上 waitpointId
    close[0].props.onClick()
    assert.deepEqual(cancels, ['wait-x'])
  } finally {
    app.unmount()
  }
})

test('问题标题前显示题型标签', async () => {
  const host = makeNode('root')
  const app = renderer.createApp(() => h(Modal, { visible: true, questions: [CITY, SEASON] }))
  try {
    app.mount(host)
    await nextTick()
    const titles = findAll(host, (n) => n.props.class === 'question-title').map(trim)
    assert.deepEqual(titles, ['问答题：城市？', '单选题：季节？'])
  } finally {
    app.unmount()
  }
})

test('推荐项的中文标记同样触发高亮，且只高亮首个选项', async () => {
  const host = makeNode('root')
  const labeled = {
    ...SEASON,
    options: [
      { label: '春天（推荐）', value: 'spring' },
      { label: '夏天（推荐）', value: 'summer' }
    ]
  }
  const app = renderer.createApp(() => h(Modal, { visible: true, questions: [labeled] }))
  try {
    app.mount(host)
    await nextTick()
    const labels = findAll(host, (n) => n.props.class === 'option-label recommended')
    assert.equal(labels.length, 1)
    assert.equal(trim(labels[0]), '春天（推荐）')
  } finally {
    app.unmount()
  }
})

test('表单模式下任务被请求停止时：提交与跳过入口禁用', async () => {
  const host = makeNode('root')
  const app = renderer.createApp(() =>
    h(Modal, { visible: true, questions: [CITY, SEASON], submitDisabled: true })
  )
  try {
    app.mount(host)
    await nextTick()
    assert.equal(formSubmitButton(host).props.disabled, true)
    assert.ok(
      findAll(host, (n) => n.type === 'button' && n.props.class === 'btn btn-skip').every(
        (n) => n.props.disabled === true
      )
    )
    // 输入控件保持可用，与上游一致（上游在 submitDisabled 时只封提交入口，见其模板的 :disabled="isProcessing"）。
    // 文本框是 <textarea>（vnode 标签名），单选框是 <input type="radio">（HTML type 在 props 上）
    const inputs = findAll(host, (n) => n.type === 'textarea' || n.props.type === 'radio')
    // 城市文本框 1 + 季节单选 2 + 季节的自填文本框 1（allow_other 为真时额外渲染）
    assert.equal(inputs.length, 4)
    assert.equal(inputs.filter((n) => n.props.disabled === false).length, 4)
  } finally {
    app.unmount()
  }
})

test('表单模式下显示提交失败的原因，并关联到弹窗的 aria-describedby', async () => {
  const host = makeNode('root')
  const error = ref('')
  const app = renderer.createApp(() =>
    h(Modal, { visible: true, questions: [CITY, SEASON], error: error.value })
  )
  try {
    app.mount(host)
    await nextTick()
    assert.equal(findAll(host, (n) => n.props.role === 'alert').length, 0)
    error.value = '回答必须覆盖等待点全部问题并保持顺序'
    await nextTick()
    const alert = findAll(host, (n) => n.props.role === 'alert')[0]
    assert.equal(trim(alert), '回答必须覆盖等待点全部问题并保持顺序')
    const dialog = findAll(host, (n) => n.props.role === 'dialog')[0]
    assert.ok(dialog.props['aria-describedby'].split(' ').includes(alert.props.id))
  } finally {
    app.unmount()
  }
})

test('visible 为 false 时不渲染弹窗', async () => {
  const host = makeNode('root')
  const app = renderer.createApp(() => h(Modal, { visible: false, questions: [CITY] }))
  try {
    app.mount(host)
    await nextTick()
    assert.equal(findAll(host, (n) => n.props.role === 'dialog').length, 0)
  } finally {
    app.unmount()
  }
})

test('teardown', async () => {
  await server.close()
  delete globalThis.window
})
