/**
 * 验证 docx 编辑器自动打开的判定逻辑（不依赖浏览器）。
 *
 * 覆盖三个真实风险点：
 * 1. 只读大纲不触发面板弹出；写入类工具触发
 * 2. 同一线程只打开一次；换线程后可再次打开
 * 3. 会话晚于 tool_call 事件建出来时，轮询仍能拿到
 *
 * 运行：node web/scripts/docx_live_panel_check.mjs
 */

const results = []
const check = (name, condition, detail = '') => {
  results.push({ name, ok: Boolean(condition), detail })
  console.log(`${condition ? 'PASS' : 'FAIL'}  ${name}${detail ? `  (${detail})` : ''}`)
}

// ---- 与 src/utils/docxLivePanel.js 保持等价的纯函数 ----
const DOCX_LIVE_TOOL_NAMES = [
  'docx_write_section',
  'docx_append_section',
  'docx_replace_paragraph',
  'docx_read_outline'
]
const MUTATING = new Set([
  'docx_write_section',
  'docx_append_section',
  'docx_replace_paragraph'
])
const isDocxLiveToolName = (n) => DOCX_LIVE_TOOL_NAMES.includes(String(n || ''))
const isDocxLiveMutatingTool = (n) => MUTATING.has(String(n || ''))
const docxSectionKey = (id) => `docx:${id}`

// 与 AgentChatComponent 中的 watch 回调等价
const scanShouldOpen = (messages, handled = new Set()) => {
  let shouldOpen = false
  for (const message of messages) {
    if (message?.type !== 'ai' || !Array.isArray(message.tool_calls)) continue
    for (const toolCall of message.tool_calls) {
      const name = toolCall?.name || toolCall?.function?.name
      if (!isDocxLiveToolName(name) || !isDocxLiveMutatingTool(name)) continue
      const callId = toolCall?.id ? String(toolCall.id) : ''
      if (callId) {
        if (handled.has(callId)) continue
        handled.add(callId)
      }
      shouldOpen = true
    }
  }
  return shouldOpen
}

// ---- 1. 工具分类 ----
check(
  'read_outline 归入已知工具但不触发打开',
  isDocxLiveToolName('docx_read_outline') && !isDocxLiveMutatingTool('docx_read_outline')
)
check(
  '三个写入类工具都触发打开',
  ['docx_write_section', 'docx_append_section', 'docx_replace_paragraph'].every(
    (n) => isDocxLiveToolName(n) && isDocxLiveMutatingTool(n)
  )
)
check('非 docx 工具不触发', !isDocxLiveToolName('present_artifacts'))

// ---- 2. 消息扫描 ----
const handled = new Set()
const firstRun = [
  { type: 'human' },
  {
    type: 'ai',
    tool_calls: [{ id: 'c1', name: 'docx_read_outline', args: {} }]
  }
]
check('仅有 read_outline 时不打开', scanShouldOpen(firstRun, handled) === false)

const withWrite = [
  ...firstRun,
  {
    type: 'ai',
    tool_calls: [{ id: 'c2', name: 'docx_append_section', args: { text: '标题', heading_level: 1 } }]
  }
]
check('出现写入调用时打开', scanShouldOpen(withWrite, handled) === true)
check('同一 call_id 不重复触发', scanShouldOpen(withWrite, handled) === false)

// ---- 3. 线程级去重 ----
const opened = new Set()
const tryOpen = (threadId, messages, handledSet) => {
  if (opened.has(threadId)) return false
  if (!scanShouldOpen(messages, handledSet)) return false
  opened.add(threadId)
  return true
}
const handledA = new Set()
check('线程 A 首次打开', tryOpen('thread-a', withWrite, handledA) === true)
check('线程 A 再次不重开', tryOpen('thread-a', withWrite, handledA) === false)
check('线程 B 单独打开', tryOpen('thread-b', withWrite, new Set()) === true)

// ---- 4. 会话轮询：先 404 后成功 ----
const pollLike = async (responses, { attempts = 5 } = {}) => {
  for (let index = 0; index < attempts; index += 1) {
    if (responses[index] !== undefined) return responses[index]
  }
  return null
}
const late = await pollLike([undefined, undefined, { session_id: 's1', title: '报告' }])
check('会话晚于事件建出时轮询仍能拿到', late?.session_id === 's1')
const never = await pollLike([undefined, undefined, undefined, undefined, undefined])
check('始终没有会话时返回 null', never === null)

// ---- 5. section key 命名空间不与文件 tab 冲突 ----
check('docx section key 前缀独立', docxSectionKey('s1') === 'docx:s1' && !docxSectionKey('s1').startsWith('file:'))

const failed = results.filter((item) => !item.ok)
console.log(`\n${results.length - failed.length}/${results.length} passed`)
if (failed.length) process.exitCode = 1
