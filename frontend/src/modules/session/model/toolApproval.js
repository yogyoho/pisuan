// 这两个相对导入带 .js：本模块被 test/unit/toolApproval*.test.js 用 Node 原生加载。
import { mapQuestionsForDisplay } from './questionUtils.js'
import { parseRecommendation } from './recommendationUtils.js'

export const TOOL_APPROVAL_MODES = ['default', 'always_trust']
export const TOOL_APPROVAL_MODE_STORAGE_KEY = 'pisuan_tool_approval_mode'
export const DEFAULT_TOOL_APPROVAL_MODE = 'always_trust'

export const isToolApprovalMode = (value) => TOOL_APPROVAL_MODES.includes(value)

export const resolveToolApprovalMode = ({ hasThread, threadMode, savedMode }) => {
  const selectedMode = hasThread ? threadMode : savedMode
  return isToolApprovalMode(selectedMode) ? selectedMode : DEFAULT_TOOL_APPROVAL_MODE
}

const resolveStorage = (storage) =>
  storage || (typeof window !== 'undefined' ? window.localStorage : null)

export const readToolApprovalModePreference = (storage) => {
  const targetStorage = resolveStorage(storage)
  if (!targetStorage) return null

  try {
    const value = targetStorage.getItem(TOOL_APPROVAL_MODE_STORAGE_KEY)
    return isToolApprovalMode(value) ? value : null
  } catch {
    return null
  }
}

export const writeToolApprovalModePreference = (mode, storage) => {
  if (!isToolApprovalMode(mode)) return false
  const targetStorage = resolveStorage(storage)
  if (!targetStorage) return false

  try {
    targetStorage.setItem(TOOL_APPROVAL_MODE_STORAGE_KEY, mode)
    return true
  } catch {
    return false
  }
}

export const buildToolApprovalDecisions = (selectedDecisions, actionCount) =>
  Array.from({ length: actionCount }, (_, index) =>
    selectedDecisions[index] === 'approve'
      ? { type: 'approve' }
      : { type: 'reject', message: '用户拒绝执行该操作' }
  )

export const formatToolApprovalArgs = (args) =>
  typeof args === 'string' ? args : JSON.stringify(args ?? {}, null, 2)

const parseToolApprovalArgs = (args) => {
  if (typeof args !== 'string') return args ?? {}

  try {
    return JSON.parse(args)
  } catch {
    return args
  }
}

export const getToolApprovalSummary = (request) => {
  const name = request?.name
  const args = parseToolApprovalArgs(request?.args)

  if (typeof args === 'string') return args
  if (args === null || typeof args !== 'object') return String(args ?? '')
  if (name === 'execute') return String(args.command || args.cmd || formatToolApprovalArgs(args))
  if (name === 'stop_command' && typeof args.command_id === 'string') return args.command_id
  if (name === 'write_file' || name === 'edit_file') {
    return String(args.file_path || args.path || formatToolApprovalArgs(args))
  }

  return formatToolApprovalArgs(args).replace(/\s+/g, ' ').trim()
}

// [pisuan-custom] 问答有三种呈现，按问题的形状判别（来自 localized 的 useApproval）：
// 全部是 slot 的问题由插槽填写表单呈现，逐节写作的候选推荐卡由推荐对话框呈现，其余是通用问答。
// parseRecommendation 读的是显示模型的字段名（如 multiSelect），所以先映射再识别；
// 返回给调用方的 questions 仍是等待点里的原数组，提交时也以服务端的等待点为准。
const answerPresentation = (questions) => {
  if (questions.every((question) => question.kind === 'slot')) {
    return { kind: 'slot_form', recommendationStage: '' }
  }
  const recommendation = parseRecommendation(mapQuestionsForDisplay(questions))
  return {
    kind: recommendation ? 'template_recommendation' : 'question',
    recommendationStage: recommendation?.stage || ''
  }
}

/** 将持久等待点转换为其 Thread 的审批或问答。 */
export const pendingInterruptFromWaitpoint = (waitpoint, threadId) => {
  if (!waitpoint?.id || !waitpoint.run_id) return null
  const target = { threadId, interruptedRunId: waitpoint.run_id, waitpointId: waitpoint.id }
  if (waitpoint.kind === 'approval' && waitpoint.calls?.length) {
    return { ...target, kind: 'tool_approval', actionRequests: waitpoint.calls }
  }
  if (waitpoint.kind === 'answer' && waitpoint.questions?.length) {
    return {
      ...target,
      ...answerPresentation(waitpoint.questions),
      questions: waitpoint.questions,
      form: waitpoint.form || null
    }
  }
  return null
}

export const hasPendingInterruptPayload = (pendingInterrupt) => {
  if (!pendingInterrupt) return false
  if (pendingInterrupt.kind === 'tool_approval') {
    return (
      Array.isArray(pendingInterrupt.actionRequests) && pendingInterrupt.actionRequests.length > 0
    )
  }
  return Array.isArray(pendingInterrupt.questions) && pendingInterrupt.questions.length > 0
}

export const isThreadWaitingForUserAction = (threadState) =>
  threadState?.turnStatus === 'requires_action' ||
  hasPendingInterruptPayload(threadState?.pendingInterrupt)

export const isRunInterruptedConflict = (error) =>
  error?.response?.status === 409 && error?.response?.data?.detail?.code === 'run_interrupted'
