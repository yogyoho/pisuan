/**
 * docx 在线编辑工件的面板接入（pisuan 扩展）。
 *
 * 独立成模块的原因：这部分只服务「agent 用到 docx 工具 -> 自动打开编辑器」这一条支线，
 * 与文件预览的 tab / cache / 轮询逻辑完全无关，放在一起会互相干扰。
 */
import { docxLiveApi } from '@/apis/docx_live_api'

/** agent 侧会触发编辑器打开的写作工具名。 */
export const DOCX_LIVE_TOOL_NAMES = [
  'docx_write_section',
  'docx_append_section',
  'docx_replace_paragraph',
  'docx_read_outline'
]

/** 只有真正改动文档的工具才需要把面板弹出来；只读大纲不打扰用户。 */
const DOCX_LIVE_MUTATING_TOOL_NAMES = new Set([
  'docx_write_section',
  'docx_append_section',
  'docx_replace_paragraph'
])

export const isDocxLiveToolName = (name) => DOCX_LIVE_TOOL_NAMES.includes(String(name || ''))

export const isDocxLiveMutatingTool = (name) => DOCX_LIVE_MUTATING_TOOL_NAMES.has(String(name || ''))

export const DOCX_SECTION_TYPE = 'docx'

export const docxSectionKey = (sessionId) => `docx:${sessionId}`

/**
 * 按线程轮询查编辑会话。
 *
 * 工具在 worker 进程里落笔、建会话、写线程索引，与浏览器的 tool_call 事件之间
 * 没有顺序保证（事件常常先到），所以这里必须容忍「暂时查不到」，短间隔重试若干次。
 */
export const pollDocxSessionByThread = async (
  threadId,
  { attempts = 12, intervalMs = 800 } = {}
) => {
  if (!threadId) return null
  for (let index = 0; index < attempts; index += 1) {
    try {
      const state = await docxLiveApi.getByThread(threadId)
      if (state?.session_id) return state
    } catch {
      // 404 是正常态：会话还没建出来，继续等
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs))
  }
  return null
}
