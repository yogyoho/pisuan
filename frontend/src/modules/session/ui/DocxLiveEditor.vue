<template>
  <section class="docx-live" :class="{ 'is-compact': compact }">
    <header class="docx-live__bar">
      <div class="docx-live__title">
        <FileText :size="14" />
        <span :title="title">{{ title || '未命名文档' }}</span>
      </div>
      <div class="docx-live__meta">
        <span class="docx-live__pill" :class="statusClass">{{ statusText }}</span>
        <span class="docx-live__count">{{ paragraphCount }} 段</span>
        <button
          v-if="!compact"
          class="docx-live__btn"
          :title="autoScroll ? '关闭跟随' : '开启跟随'"
          :aria-pressed="autoScroll"
          @click="autoScroll = !autoScroll"
        >
          <ArrowDownToLine :size="13" />
        </button>
        <button class="docx-live__btn" :title="saving ? '保存中…' : '保存到文件'" :disabled="saving" @click="save">
          <Save :size="13" />
        </button>
        <button class="docx-live__btn" title="重新加载" @click="reload">
          <RotateCw :size="13" />
        </button>
      </div>
    </header>

    <div ref="stageRef" class="docx-live__stage">
      <div v-if="loading" class="docx-live__hint">正在加载文档…</div>
      <div v-else-if="error" class="docx-live__hint is-error">{{ error }}</div>
      <iframe
        v-else
        ref="frameRef"
        class="docx-live__frame"
        :srcdoc="html"
        sandbox="allow-same-origin"
        title="文档预览"
        @load="onFrameLoad"
      />
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowDownToLine, FileText, RotateCw, Save } from '@lucide/vue'
import { docxLiveApi } from '@/apis/docx_live_api'
import { useUserStore } from '@/modules/identity'

const props = defineProps({
  /** 已存在的会话 id；给出则直接接管，不再新建 */
  sessionId: { type: String, default: '' },
  /** 需要新建会话时的源文件路径 */
  docPath: { type: String, default: '' },
  title: { type: String, default: '' },
  /** 关联的对话线程，便于回溯 */
  threadId: { type: String, default: '' },
  compact: { type: Boolean, default: false }
})

const emit = defineEmits(['ready', 'patched', 'saved', 'error', 'paragraph-instruct'])

const html = ref('')
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const paragraphCount = ref(0)
const connected = ref(false)
const autoScroll = ref(true)
const activeSessionId = ref(props.sessionId)

const stageRef = ref(null)
const frameRef = ref(null)

let abortController = null
let retryTimer = null
let retryDelay = 1500

// 段落编辑状态：lastTexts 记录服务端已知的段落文本（判断用户是否真的改了），
// undoStack 是会话内撤销栈（每项 {index, before, after}），文档重建时一并清空。
const lastTexts = new Map()
const undoStack = []
let conflictBarTimer = null

const statusText = computed(() => {
  if (loading.value) return '加载中'
  if (error.value) return '已断开'
  return connected.value ? '实时同步' : '未连接'
})

const statusClass = computed(() => {
  if (error.value) return 'is-error'
  return connected.value ? 'is-live' : 'is-idle'
})

const loadHtml = async () => {
  if (!activeSessionId.value) return
  const res = await fetch(docxLiveApi.htmlUrl(activeSessionId.value), {
    headers: { ...useUserStore().getAuthHeaders(), Accept: 'text/html' }
  })
  if (!res.ok) throw new Error(`HTML 渲染失败：${res.status}`)
  html.value = await res.text()
}

const loadState = async () => {
  const state = await docxLiveApi.getState(activeSessionId.value)
  paragraphCount.value = state.paragraphs || 0
  return state
}

const ensureSession = async () => {
  if (activeSessionId.value) return
  if (!props.docPath) throw new Error('缺少 docPath，无法打开文档')
  const opened = await docxLiveApi.open({
    doc_path: props.docPath,
    title: props.title || undefined,
    thread_id: props.threadId || undefined
  })
  activeSessionId.value = opened.session_id
  paragraphCount.value = opened.paragraphs || 0
  emit('ready', opened)
}

const reload = async () => {
  error.value = ''
  loading.value = true
  try {
    await ensureSession()
    await Promise.all([loadHtml(), loadState()])
  } catch (e) {
    error.value = e?.message || '加载失败'
    emit('error', error.value)
  } finally {
    loading.value = false
  }
}

const save = async () => {
  if (!activeSessionId.value || saving.value) return
  saving.value = true
  try {
    const result = await docxLiveApi.save(activeSessionId.value)
    emit('saved', result)
  } catch (e) {
    error.value = e?.message || '保存失败'
    emit('error', error.value)
  } finally {
    saving.value = false
  }
}

const normText = (value) => (value == null ? '' : String(value).replace(/\u200b/g, ''))

/** 读段落纯文本：clone 后摘掉注入的 AI 按钮，避免按钮文字混进正文。 */
const readParagraphText = (el) => {
  if (!el) return ''
  const clone = el.cloneNode(true)
  clone.querySelectorAll('.eia-editbtn').forEach((node) => node.remove())
  return normText(clone.textContent)
}

const syncFromDom = () => {
  const doc = frameRef.value?.contentDocument
  if (!doc) return
  lastTexts.clear()
  undoStack.length = 0
  doc.querySelectorAll('[data-p]').forEach((el) => {
    const index = Number(el.getAttribute('data-p'))
    if (!Number.isInteger(index) || index < 0) return
    lastTexts.set(index, readParagraphText(el))
  })
}

/** 段落写回请求。409 时返回解析好的 detail，供调用方恢复最新内容。 */
const requestEdit = async (edits) => {
  const res = await fetch(docxLiveApi.paragraphsUrl(activeSessionId.value), {
    method: 'PATCH',
    headers: { ...useUserStore().getAuthHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify({ edits, by: 'user' })
  })
  let payload = null
  if (res.status === 409) payload = await res.json().catch(() => null)
  return { res, payload }
}

const flashConflict = (doc, el) => {
  el.classList.remove('eia-conflictflash')
  void el.offsetWidth
  el.classList.add('eia-conflictflash')
  setTimeout(() => el.classList.remove('eia-conflictflash'), 2800)
}

const showConflictBar = (doc) => {
  let bar = doc.querySelector('.eia-conflictbar')
  if (!bar) {
    bar = doc.createElement('div')
    bar.className = 'eia-conflictbar'
    doc.body.appendChild(bar)
  }
  bar.textContent = '该段已被 AI 更新，已为你加载最新内容'
  clearTimeout(conflictBarTimer)
  conflictBarTimer = setTimeout(() => bar?.remove(), 4000)
}

/**
 * 提交一段编辑：整段替换 + base_rev 乐观锁。
 * 409 → 该段刷新为服务端最新内容并黄条提示；其他错误 → 回滚 DOM 防止本地漂移。
 */
const commitEdit = async (el, index, newText, { baseRev, remember } = {}) => {
  const doc = frameRef.value?.contentDocument
  const prevText = lastTexts.has(index) ? lastTexts.get(index) : readParagraphText(el)
  const rev = baseRev ?? Number(el?.dataset.rev || 0)
  try {
    const { res, payload } = await requestEdit([{ p: index, text: newText, base_rev: rev }])
    if (res.status === 409) {
      const conflict = payload?.detail?.conflicts?.[0]
      if (el && doc) {
        if (conflict && typeof conflict.text === 'string') el.textContent = conflict.text
        if (conflict && typeof conflict.rev === 'number') el.dataset.rev = String(conflict.rev)
        lastTexts.set(index, readParagraphText(el))
        flashConflict(doc, el)
        showConflictBar(doc)
        ensureEditButton(el, doc)
      }
      return
    }
    if (!res.ok) throw new Error(`保存编辑失败：${res.status}`)
    const data = await res.json()
    const nextRev = data?.revs?.[String(index)]
    if (el && nextRev !== undefined) el.dataset.rev = String(nextRev)
    lastTexts.set(index, normText(data?.contents?.[String(index)] ?? newText))
    if (remember) undoStack.push(remember)
  } catch (e) {
    if (el) el.textContent = prevText
    lastTexts.set(index, prevText)
    error.value = e?.message || '保存编辑失败'
    emit('error', error.value)
  }
}

/** 会话内撤销：弹最近一次提交，把该段恢复为 before 文本（沿用同一写回通道）。 */
const undoLastEdit = () => {
  if (!undoStack.length) return
  const entry = undoStack.pop()
  const doc = frameRef.value?.contentDocument
  const el = doc?.querySelector(`[data-p="${entry.index}"]`)
  if (!el) {
    emit('error', '该段落已不存在，无法撤销')
    return
  }
  commitEdit(el, entry.index, entry.before)
}

/** 增量应用：只把受影响的段落标黄，不整篇重渲染，保住滚动位置。 */
const applyPatch = async (payload) => {
  const touched = Array.isArray(payload?.touched) ? payload.touched : []
  if (typeof payload?.paragraphs === 'number') paragraphCount.value = payload.paragraphs

  const contentEl = frameRef.value?.contentDocument
  if (!contentEl) {
    await loadHtml()
    return
  }

  // 段落数变化或结构变动（增删段）时，DOM 索引已漂移，需整体重渲染。
  const shouldRebuild = touched.some((index) => !contentEl.querySelector(`[data-p="${index}"]`))
  if (shouldRebuild) {
    await loadHtml()
    await nextTick()
    highlight(touched)
  } else {
    const contents = payload?.contents || {}
    const revs = payload?.revs || {}
    for (const [key, text] of Object.entries(contents)) {
      const el = contentEl.querySelector(`[data-p="${key}"]`)
      if (!el) continue
      if (el.isContentEditable && contentEl.activeElement === el) {
        // 用户正在编辑该段：不打断输入，提交时由服务端版本检查兜底。
        continue
      }
      el.textContent = text
      lastTexts.set(Number(key), normText(text))
      if (revs[key] !== undefined) el.dataset.rev = String(revs[key])
      ensureEditButton(el, contentEl)
    }
    highlight(touched)
  }

  if (autoScroll.value && touched.length) {
    const target = contentEl.querySelector(`[data-p="${touched[0]}"]`)
    target?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }
  emit('patched', payload)
}

/** 段落指令交互的操作条样式注入 iframe 文档，随文档销毁自动回收。
 * 编辑态样式（hover/focus/冲突）由后端 html.py 下发，这里只管操作条。 */
const ACTION_BAR_STYLE = `
body{position:relative}
.eia-actbar{position:absolute;z-index:99;background:#fff;border:1px solid #d9d9d9;border-radius:8px;box-shadow:0 4px 16px rgba(0,0,0,.14);padding:8px;width:320px;box-sizing:border-box;font-family:system-ui,-apple-system,sans-serif}
.eia-actbar__tip{font-size:12px;color:#555;margin:0 0 6px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.eia-actbar textarea{width:100%;height:46px;box-sizing:border-box;border:1px solid #d9d9d9;border-radius:4px;font-size:12px;line-height:1.5;padding:4px 6px;resize:vertical;font-family:inherit}
.eia-actbar__row{display:flex;gap:6px;margin-top:6px}
.eia-actbar button{border:1px solid #d9d9d9;background:#fff;border-radius:4px;font-size:12px;padding:3px 10px;cursor:pointer;color:#333}
.eia-actbar button:hover{border-color:#1677ff;color:#1677ff}
.eia-actbar .eia-picked{outline:2px solid #1677ff;outline-offset:2px}
`

const ensureActionBarStyle = (doc) => {
  if (doc.getElementById('eia-actbar-style')) return
  const style = doc.createElement('style')
  style.id = 'eia-actbar-style'
  style.textContent = ACTION_BAR_STYLE
  doc.head.appendChild(style)
}

const closeActionBar = () => {
  const doc = frameRef.value?.contentDocument
  doc?.querySelector('.eia-actbar')?.remove()
  doc?.querySelector('.eia-picked')?.classList.remove('eia-picked')
}

/** 给段落注入悬浮「AI」按钮（打开指令操作条）；幂等，增量 patch 后可单段补挂。 */
const ensureEditButton = (el, doc) => {
  if (!el || !doc || el.querySelector('.eia-editbtn')) return
  const button = doc.createElement('button')
  button.type = 'button'
  button.className = 'eia-editbtn'
  button.textContent = 'AI'
  button.title = '让 AI 改写 / 扩写 / 删除此段'
  // 阻止 mousedown，避免点击按钮时把光标落进正文
  button.addEventListener('mousedown', (event) => event.preventDefault())
  el.appendChild(button)
}

const injectEditButtons = (doc) => {
  doc.querySelectorAll('[data-p]').forEach((el) => {
    const index = Number(el.getAttribute('data-p'))
    if (!Number.isInteger(index) || index < 0) return
    ensureEditButton(el, doc)
  })
}

/** 当前光标所在的可编辑段落；不在任何段落内返回 null。 */
const paragraphOfSelection = (doc) => {
  const sel = doc.defaultView?.getSelection?.()
  if (!sel || !sel.anchorNode) return null
  const node = sel.anchorNode.nodeType === 3 ? sel.anchorNode.parentElement : sel.anchorNode
  const para = node?.closest?.('[data-p]')
  if (!para || para.tagName === 'TABLE') return null
  const index = Number(para.getAttribute('data-p'))
  if (!Number.isInteger(index) || index < 0) return null
  return para
}

/** 组装发给 agent 的指令：带上段落索引与原文摘录，模型可直接调 docx_replace_paragraph。 */
const composeInstruct = (act, index, snippet, note) => {
  const seg = `第 ${index} 段（原文：${snippet}${snippet.length >= 80 ? '…' : ''}）`
  if (act === 'rewrite') {
    return `请用 docx_replace_paragraph 替换编辑器文档${seg}。改写要求：${note || '润色该段表述，保持事实与数据不变'}`
  }
  if (act === 'expand') {
    return `请用 docx_replace_paragraph 替换编辑器文档${seg}。扩写要求：${note || '充实该段细节，不得编造数据'}`
  }
  if (act === 'delete') {
    return `请删除编辑器文档${seg}。若工具不支持整段删除，就把该段文字清空并在回复中说明。`
  }
  return ''
}

const openActionBar = (doc, win, paragraph, index) => {
  closeActionBar()
  paragraph.classList.add('eia-picked')

  const bar = doc.createElement('div')
  bar.className = 'eia-actbar'

  const tip = doc.createElement('p')
  tip.className = 'eia-actbar__tip'
  const snippet = readParagraphText(paragraph).trim().slice(0, 80)
  tip.textContent = `第 ${index} 段：${snippet || '（空段）'}`
  bar.appendChild(tip)

  const input = doc.createElement('textarea')
  input.placeholder = '要怎么改这一段？可留空'
  bar.appendChild(input)

  const row = doc.createElement('div')
  row.className = 'eia-actbar__row'
  for (const [act, label, primary] of [
    ['rewrite', '改写', true],
    ['expand', '扩写', false],
    ['delete', '删除此段', false],
    ['cancel', '取消', false]
  ]) {
    const button = doc.createElement('button')
    button.type = 'button'
    button.textContent = label
    if (primary) button.classList.add('is-primary')
    button.addEventListener('click', (event) => {
      event.stopPropagation()
      if (act === 'cancel') {
        closeActionBar()
        return
      }
      const text = composeInstruct(act, index, snippet, input.value.trim())
      closeActionBar()
      if (text) emit('paragraph-instruct', text)
    })
    row.appendChild(button)
  }
  bar.appendChild(row)
  bar.addEventListener('click', (event) => event.stopPropagation())
  bar.addEventListener('mousedown', (event) => event.stopPropagation())

  const rect = paragraph.getBoundingClientRect()
  const scrollY = win.scrollY || 0
  const scrollX = win.scrollX || 0
  bar.style.top = `${rect.bottom + scrollY + 6}px`
  const left = Math.max(8, Math.min(rect.left + scrollX, (win.innerWidth || 800) - 332))
  bar.style.left = `${left}px`
  doc.body.appendChild(bar)
}

/** 在 iframe 文档上挂编辑交互；文档重建（loadHtml）后需重新绑定。
 * 直接编辑：段落 contenteditable（由 html.py 下发），失焦即提交；
 * AI 指令：悬浮段落点「AI」按钮；Ctrl/Cmd+Z 撤销最近一次提交。 */
const onFrameLoad = () => {
  bindParagraphInteraction()
  syncFromDom()
}

const bindParagraphInteraction = () => {
  const doc = frameRef.value?.contentDocument
  if (!doc || doc.__eiaParagraphBound) return
  doc.__eiaParagraphBound = true
  ensureActionBarStyle(doc)
  injectEditButtons(doc)

  doc.addEventListener('mousedown', (event) => {
    const target = event.target
    // 点到段落正文（非操作条）时收起操作条，不阻挡原生光标行为
    if (!(target instanceof doc.defaultView.HTMLElement)) return
    if (target.closest('.eia-actbar') || target.classList.contains('eia-editbtn')) return
    if (target.closest('[data-p]')) closeActionBar()
  })

  doc.addEventListener('click', (event) => {
    const target = event.target
    if (!(target instanceof doc.defaultView.HTMLElement)) return
    if (!target.classList.contains('eia-editbtn')) return
    event.preventDefault()
    event.stopPropagation()
    const paragraph = target.closest('[data-p]')
    const index = paragraph?.getAttribute('data-p')
    if (paragraph && index !== null && Number(index) >= 0) {
      openActionBar(doc, doc.defaultView, paragraph, index)
    }
  })

  doc.addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === 'z') {
      event.preventDefault()
      undoLastEdit()
      return
    }
    // 段内 Enter 视为提交（docx 段落是写作单元，换行请用新段）
    if (event.key === 'Enter' && !event.shiftKey) {
      const para = paragraphOfSelection(doc)
      if (para) {
        event.preventDefault()
        para.blur()
      }
    }
  })

  doc.addEventListener('paste', (event) => {
    if (!paragraphOfSelection(doc)) return
    event.preventDefault()
    const text = event.clipboardData?.getData('text/plain') ?? ''
    doc.defaultView.document.execCommand('insertText', false, text)
  })

  doc.addEventListener('focusout', (event) => {
    const el = event.target
    if (!(el instanceof doc.defaultView.HTMLElement)) return
    if (el.classList.contains('eia-editbtn')) return
    const para = el.closest('[data-p]')
    if (!para || para.tagName === 'TABLE') return
    const index = Number(para.getAttribute('data-p'))
    if (!Number.isInteger(index) || index < 0) return
    const newText = readParagraphText(para)
    const prev = lastTexts.get(index)
    if (normText(prev) === newText) return
    commitEdit(para, index, newText, {
      remember: { index, before: normText(prev ?? ''), after: newText }
    })
  })
}

const highlight = (touched) => {
  const doc = frameRef.value?.contentDocument
  if (!doc) return
  for (const index of touched) {
    const el = doc.querySelector(`[data-p="${index}"]`)
    if (!el) continue
    el.classList.remove('eia-flash')
    // 强制重排以重启动画
    void el.offsetWidth
    el.classList.add('eia-flash')
  }
}

const connect = async () => {
  if (!activeSessionId.value) return
  disconnect()
  abortController = new AbortController()
  try {
    const res = await docxLiveApi.streamEvents(activeSessionId.value, 0, {
      signal: abortController.signal
    })
    if (!res.ok || !res.body) throw new Error(`事件流连接失败：${res.status}`)
    connected.value = true
    retryDelay = 1500
    await consume(res.body)
  } catch (e) {
    if (e?.name === 'AbortError') return
    connected.value = false
    scheduleReconnect()
  }
}

/** 手写 SSE 解析，避免引入 EventSource（其不支持自定义鉴权头）。 */
const consume = async (body) => {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let eventType = 'message'
  let dataLines = []

  const flush = async () => {
    if (!dataLines.length) return
    const raw = dataLines.join('\n')
    dataLines = []
    let payload
    try {
      payload = JSON.parse(raw)
    } catch {
      return
    }
    if (eventType === 'patch' && payload?.type === 'apply') {
      await applyPatch(payload.payload)
    }
  }

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''
      for (const rawLine of lines) {
        const line = rawLine.replace(/\r$/, '')
        if (!line) {
          await flush()
          eventType = 'message'
          continue
        }
        if (line.startsWith(':')) continue
        if (line.startsWith('event:')) eventType = line.slice(6).trim() || 'message'
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
      }
    }
  } finally {
    try {
      reader.releaseLock()
    } catch {
      /* ignore */
    }
  }
  connected.value = false
  scheduleReconnect()
}

const scheduleReconnect = () => {
  clearTimeout(retryTimer)
  retryTimer = setTimeout(() => {
    connect()
    retryDelay = Math.min(retryDelay * 1.6, 15000)
  }, retryDelay)
}

const disconnect = () => {
  clearTimeout(retryTimer)
  retryTimer = null
  abortController?.abort()
  abortController = null
  connected.value = false
}

watch(
  () => props.sessionId,
  (next) => {
    if (next && next !== activeSessionId.value) {
      activeSessionId.value = next
      reload().then(connect)
    }
  }
)

onMounted(async () => {
  await reload()
  await connect()
})

onBeforeUnmount(disconnect)

defineExpose({ reload, save, applyPatch, sessionId: activeSessionId })
</script>

<style scoped>
.docx-live {
  display: flex;
  flex-direction: column;
  flex: 1 1 auto;
  width: 100%;
  min-width: 0;
  height: 100%;
  min-height: 0;
  background: var(--ant-color-bg-container, #fff);
}

.docx-live__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--ant-color-border-secondary, #f0f0f0);
  flex: 0 0 auto;
}

.docx-live__title {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 13px;
  font-weight: 500;
}

.docx-live__title span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.docx-live__meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
  font-size: 12px;
}

.docx-live__pill {
  padding: 1px 8px;
  border-radius: 999px;
  border: 1px solid var(--ant-color-border, #d9d9d9);
  font-size: var(--type-caption-size);
  font-weight: var(--type-weight-medium);
  line-height: 18px;
}

.docx-live__pill.is-live {
  color: #389e0d;
  border-color: #b7eb8f;
  background: #f6ffed;
}

.docx-live__pill.is-error {
  color: #cf1322;
  border-color: #ffa39e;
  background: #fff1f0;
}

.docx-live__count {
  color: var(--color-text-secondary);
}

.docx-live__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border: 1px solid var(--ant-color-border, #d9d9d9);
  border-radius: 4px;
  background: transparent;
  cursor: pointer;
  color: inherit;
}

.docx-live__btn:hover {
  border-color: var(--ant-color-primary, #1677ff);
  color: var(--ant-color-primary, #1677ff);
}

.docx-live__stage {
  flex: 1 1 auto;
  min-height: 0;
  overflow: hidden;
  background: var(--gray-100);
}

.docx-live__frame {
  display: block;
  width: 100%;
  height: 100%;
  border: 0;
  background: var(--gray-0);
}

.docx-live__hint {
  padding: 24px;
  text-align: center;
  font-size: var(--type-dense-size);
  font-weight: var(--type-weight-regular);
  color: var(--color-text-secondary);
}

.docx-live__hint.is-error {
  color: #cf1322;
}
</style>
