import assert from 'node:assert/strict'
import test from 'node:test'

import { createRenderer, h, nextTick } from 'vue'
import { createServer } from 'vite'
import { compileScript, parse } from 'vue/compiler-sfc'
import { readFileSync } from 'node:fs'

const makeNode = (type) => {
  const node = { type, children: [], props: {}, style: {}, parent: null, text: '' }
  node.focus = () => {
    node.focused = true
  }
  return node
}

const renderer = createRenderer({
  createElement: makeNode,
  createText(text) {
    return { ...makeNode('text'), text }
  },
  createComment(text) {
    return { ...makeNode('comment'), text }
  },
  insert(child, parent, anchor = null) {
    child.parent = parent
    const index = anchor ? parent.children.indexOf(anchor) : -1
    if (index < 0) parent.children.push(child)
    else parent.children.splice(index, 0, child)
  },
  remove(child) {
    const index = child.parent?.children.indexOf(child) ?? -1
    if (index >= 0) child.parent.children.splice(index, 1)
  },
  setText(node, text) {
    node.text = text
  },
  setElementText(node, text) {
    node.text = text
    node.children = []
  },
  parentNode: (node) => node.parent,
  nextSibling: (node) => node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
  patchProp(node, key, _oldValue, value) {
    node.props[key] = value
  }
})

const findAll = (node, predicate, matches = []) => {
  if (predicate(node)) matches.push(node)
  for (const child of node.children || []) {
    findAll(child, predicate, matches)
  }
  return matches
}

const find = (node, predicate) => findAll(node, predicate)[0]

const textContent = (node) =>
  [node.text, ...(node.children || []).map((child) => textContent(child))].join('')

const createModalServer = () =>
  createServer({
    server: { middlewareMode: true, hmr: false },
    appType: 'custom',
    plugins: [
      {
        name: 'human-approval-modal-test',
        resolveId(id) {
          if (id === 'virtual:human-approval-modal-test') return `\0${id}`
        },
        load(id) {
          if (id !== '\0virtual:human-approval-modal-test') return
          const source = readFileSync(
            new URL('../../src/components/HumanApprovalModal.vue', import.meta.url),
            'utf8'
          )
          const { descriptor } = parse(source)
          return compileScript(descriptor, {
            id: 'human-approval-modal-test',
            inlineTemplate: true
          }).content
        }
      }
    ]
  })

const loadModal = async (server) => {
  const module = await server.ssrLoadModule('virtual:human-approval-modal-test')
  return module.default
}

const submitButton = (host) =>
  find(host, (node) => node.type === 'button' && textContent(node).trim() === '提交')

test('多个插槽在单页表单中一次填写，并可逐项跳过', async () => {
  globalThis.window = {
    getComputedStyle: () => ({
      lineHeight: '20',
      paddingTop: '0',
      paddingBottom: '0',
      borderTopWidth: '0',
      borderBottomWidth: '0'
    })
  }

  const server = await createModalServer()
  let app
  try {
    const HumanApprovalModal = await loadModal(server)
    const submissions = []
    const questions = [
      { question_id: 'destination', question: '你想去哪个城市？' },
      { question_id: 'season', question: '你最喜欢哪个季节？' }
    ]

    const host = makeNode('root')
    app = renderer.createApp(() =>
      h(HumanApprovalModal, {
        visible: true,
        questions,
        onSubmit: (answer) => submissions.push(answer)
      })
    )
    app.mount(host)
    await nextTick()

    assert.ok(
      find(host, (node) => String(node.props.class || '').split(' ').includes('question-form'))
    )
    assert.equal(findAll(host, (node) => node.props.placeholder === '请输入你的回答…').length, 2)
    assert.match(textContent(host), /你想去哪个城市/)
    assert.match(textContent(host), /你最喜欢哪个季节/)
    assert.equal(
      find(
        host,
        (node) => node.type === 'button' && textContent(node).trim() === '下一步'
      ),
      undefined
    )
    assert.equal(submitButton(host).props.disabled, true)

    const textareas = findAll(host, (node) => node.props.placeholder === '请输入你的回答…')
    textareas[0].props.onInput({ target: { value: '  杭州  ' } })
    textareas[1].props.onInput({ target: { value: '  春天  ' } })
    await nextTick()

    const submit = submitButton(host)
    assert.equal(submit.props.disabled, false)
    submit.props.onClick()
    assert.deepEqual(submissions, [{ destination: '杭州', season: '春天' }])

    app.unmount()
    submissions.length = 0

    const skippedHost = makeNode('root')
    app = renderer.createApp(() =>
      h(HumanApprovalModal, {
        visible: true,
        questions,
        onSubmit: (answer) => submissions.push(answer)
      })
    )
    app.mount(skippedHost)
    await nextTick()

    const skipButtons = findAll(
      skippedHost,
      (node) => node.type === 'button' && textContent(node).trim() === '跳过此项'
    )
    assert.equal(skipButtons.length, 2)
    skipButtons[0].props.onClick()
    await nextTick()
    assert.match(textContent(skippedHost), /已跳过/)

    const remainingTextareas = findAll(
      skippedHost,
      (node) => node.props.placeholder === '请输入你的回答…'
    )
    remainingTextareas[1].props.onInput({ target: { value: '春天' } })
    await nextTick()

    submitButton(skippedHost).props.onClick()
    assert.deepEqual(submissions, [{ season: '春天' }])
  } finally {
    app?.unmount()
    await server.close()
    delete globalThis.window
  }
})

test('单个选择题保留推荐高亮与自行填写答案格式', async () => {
  globalThis.window = {
    getComputedStyle: () => ({
      lineHeight: '20',
      paddingTop: '0',
      paddingBottom: '0',
      borderTopWidth: '0',
      borderBottomWidth: '0'
    })
  }

  const server = await createModalServer()
  let app
  try {
    const HumanApprovalModal = await loadModal(server)
    const submissions = []
    const questions = [
      {
        question_id: 'season',
        question: '你最喜欢哪个季节？',
        options: [
          {
            label: '春天（推荐）',
            value: 'spring',
            description:
              '来源：模板库｜插槽：3 项\n结构：温度 → 降水 → 风场\n预览：温暖湿润，四季分明\n\n详情：\n完整模板：春季气温回升……\n插槽清单：平均气温、降水量、主导风向'
          },
          { label: '夏天', value: 'summer' }
        ]
      }
    ]

    const host = makeNode('root')
    app = renderer.createApp(() =>
      h(HumanApprovalModal, {
        visible: true,
        questions,
        onSubmit: (answer) => submissions.push(answer)
      })
    )
    app.mount(host)
    await nextTick()

    assert.equal(
      find(host, (node) => String(node.props.class || '').split(' ').includes('question-form')),
      undefined
    )
    const recommended = find(host, (node) => node.props.class === 'option-label recommended')
    assert.ok(recommended)
    assert.match(textContent(host), /温暖湿润/)
    assert.match(textContent(host), /完整模板/)

    const detailToggle = find(
      host,
      (node) => node.type === 'button' && node.props.class === 'option-details-toggle'
    )
    assert.ok(detailToggle)
    assert.equal(detailToggle.props['aria-expanded'], false)
    const springRadio = find(
      host,
      (node) => node.type === 'input' && node.props.value === 'spring'
    )
    assert.equal(springRadio.props.checked, false)
    detailToggle.props.onClick({
      stopPropagation() {},
      preventDefault() {}
    })
    await nextTick()
    assert.equal(detailToggle.props['aria-expanded'], true)
    assert.match(
      find(
        host,
        (node) => String(node.props.class || '').split(' ').includes('option-description')
      ).props.class,
      /expanded/
    )
    assert.equal(springRadio.props.checked, false)

    const customAnswer = find(host, (node) => node.props.placeholder === '或自行填写回答')
    customAnswer.props.onInput({ target: { value: '  秋天  ' } })
    await nextTick()

    submitButton(host).props.onClick()
    assert.deepEqual(submissions, [
      { season: { type: 'other', text: '秋天', selected: [] } }
    ])
  } finally {
    app?.unmount()
    await server.close()
    delete globalThis.window
  }
})
