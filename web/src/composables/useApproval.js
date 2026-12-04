import { reactive } from 'vue'
import { normalizeQuestions, normalizeSlotForm } from '@/utils/questionUtils'
import { parseRecommendation } from '@/utils/recommendationUtils'
import { hasPendingInterruptPayload } from '@/utils/toolApproval'

const APPROVAL_REQUIRED_STATUSES = new Set([
  'ask_user_question_required',
  'human_approval_required'
])

const extractQuestionPayload = (chunk) => {
  const interruptInfo = chunk?.interrupt_info || {}
  const rawQuestions = chunk?.questions || interruptInfo?.questions || []
  const source = chunk?.source || interruptInfo?.source || 'interrupt'
  const questions = normalizeQuestions(rawQuestions)
  const form = normalizeSlotForm(chunk?.form || interruptInfo?.form)

  return {
    questions,
    source,
    form
  }
}

const extractToolApprovalPayload = (chunk) => {
  const approval = chunk?.approval || chunk?.interrupt_info?.approval || {}
  const actionRequests = Array.isArray(approval.action_requests) ? approval.action_requests : []
  const reviewConfigs = Array.isArray(approval.review_configs) ? approval.review_configs : []
  // action_requests 与 review_configs 一一对应，前端只消费 action_requests
  if (!actionRequests.length || actionRequests.length !== reviewConfigs.length) return null
  return { actionRequests }
}

const isSlotFormPayload = (payload) =>
  payload.questions.length > 0 && payload.questions.every((question) => question.kind === 'slot')

export const extractPendingInterrupt = (chunk, threadId) => {
  if (chunk?.status === 'human_approval_required') {
    const approval = extractToolApprovalPayload(chunk)
    if (!approval) return null
    return {
      kind: 'tool_approval',
      ...approval,
      status: chunk.status,
      threadId: chunk?.thread_id || threadId,
      interruptedRunId: chunk?.run_id || null
    }
  }
  const payload = extractQuestionPayload(chunk)
  if (!payload.questions.length) return null

  const slotForm = isSlotFormPayload(payload)
  const recommendation = slotForm ? null : parseRecommendation(payload.questions)

  return {
    kind: slotForm ? 'slot_form' : recommendation ? 'template_recommendation' : 'question',
    recommendationStage: recommendation?.stage || '',
    questions: payload.questions,
    form: payload.form,
    source: payload.source,
    status: chunk?.status || '',
    threadId: chunk?.thread_id || threadId,
    interruptedRunId: chunk?.run_id || null
  }
}

export function useApproval({ getThreadState, fetchThreadMessages }) {
  const approvalState = reactive({
    showModal: false,
    questions: [],
    form: null,
    kind: '',
    recommendationStage: '',
    actionRequests: [],
    status: '',
    threadId: null,
    interruptedRunId: null
  })

  const applyInterruptToApprovalState = (pendingInterrupt, fallbackThreadId) => {
    approvalState.showModal = true
    approvalState.questions = pendingInterrupt.questions || []
    approvalState.form = pendingInterrupt.form || null
    approvalState.kind = pendingInterrupt.kind || 'question'
    approvalState.recommendationStage = pendingInterrupt.recommendationStage || ''
    approvalState.actionRequests = pendingInterrupt.actionRequests || []
    approvalState.status = pendingInterrupt.status || ''
    approvalState.threadId = pendingInterrupt.threadId || fallbackThreadId
    approvalState.interruptedRunId = pendingInterrupt.interruptedRunId || null
  }

  const clearApprovalState = () => {
    approvalState.showModal = false
    approvalState.questions = []
    approvalState.form = null
    approvalState.kind = ''
    approvalState.recommendationStage = ''
    approvalState.actionRequests = []
    approvalState.status = ''
    approvalState.threadId = null
    approvalState.interruptedRunId = null
  }

  const processApprovalInStream = (chunk, threadId, currentAgentId) => {
    if (!APPROVAL_REQUIRED_STATUSES.has(chunk.status)) {
      return false
    }

    const threadState = getThreadState(threadId)
    if (!threadState) return false

    const pendingInterrupt = extractPendingInterrupt(chunk, threadId)
    if (!pendingInterrupt) return false

    threadState.isStreaming = false
    threadState.pendingInterrupt = pendingInterrupt

    applyInterruptToApprovalState(pendingInterrupt, threadId)

    fetchThreadMessages({ agentId: currentAgentId, threadId })

    return true
  }

  const restoreInterruptFromThreadState = (threadId) => {
    const threadState = getThreadState(threadId)
    const pendingInterrupt = threadState?.pendingInterrupt
    if (!hasPendingInterruptPayload(pendingInterrupt)) return false

    threadState.isStreaming = false
    threadState.replyLoadingVisible = false
    threadState.pendingRequestId = null
    applyInterruptToApprovalState(pendingInterrupt, threadId)
    return true
  }

  const hideApprovalState = () => {
    clearApprovalState()
  }

  const resetApprovalState = () => {
    const threadState = getThreadState(approvalState.threadId)
    if (threadState) {
      threadState.pendingInterrupt = null
    }
    clearApprovalState()
  }

  return {
    approvalState,
    processApprovalInStream,
    restoreInterruptFromThreadState,
    hideApprovalState,
    resetApprovalState
  }
}
