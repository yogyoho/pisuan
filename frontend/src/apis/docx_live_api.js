import { apiGet, apiPost } from './base'
import { useUserStore } from '@/modules/identity'

/**
 * docx 在线编辑 API（pisuan 扩展，与主链路独立）
 * 权限要求：任何已登录用户
 */
export const docxLiveApi = {
  /** 为一个 docx 建编辑会话 */
  open: (payload) => apiPost('/api/docx-live/open', payload),

  /** 会话状态：大纲、段落数、事件游标 */
  getState: (sessionId) => apiGet(`/api/docx-live/${sessionId}/state`),

  /**
   * 按对话线程查当前绑定的编辑会话。
   * agent 的写作工具落笔时会自动建会话并绑定线程，前端凭 thread_id 反查即可。
   */
  getByThread: (threadId) => apiGet(`/api/docx-live/by-thread/${threadId}`),

  /** 应用一次文档操作 */
  patch: (sessionId, op, params = {}) =>
    apiPost(`/api/docx-live/${sessionId}/patch`, { op, params }),

  /** 落盘为真正的 docx；targetPath 省略则写回原路径 */
  save: (sessionId, targetPath) =>
    apiPost(`/api/docx-live/${sessionId}/save`, targetPath ? { target_path: targetPath } : {}),

  /** 快照下载地址（供 iframe / fetch 使用） */
  snapshotUrl: (sessionId) => `/api/docx-live/${sessionId}/snapshot`,

  /** 用户直接编辑正文的写回端点（PATCH，段落级乐观锁） */
  paragraphsUrl: (sessionId) => `/api/docx-live/${sessionId}/paragraphs`,

  /** 渲染后 HTML 的地址（iframe srcdoc 拉取用） */
  htmlUrl: (sessionId) => `/api/docx-live/${sessionId}/html`,

  /**
   * 订阅增量事件（SSE）。
   * 与 agent run 事件流完全独立，不共享游标语义。
   * @returns {Promise<Response>}
   */
  streamEvents: (sessionId, afterSeq = 0, options = {}) => {
    const { signal } = options
    const query = afterSeq > 0 ? `?after=${afterSeq}` : ''
    return fetch(`/api/docx-live/${sessionId}/events${query}`, {
      method: 'GET',
      headers: { ...useUserStore().getAuthHeaders(), Accept: 'text/event-stream' },
      signal
    })
  }
}
