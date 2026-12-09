<template>
  <transition name="slide-up">
    <div
      v-if="visible"
      class="approval-modal"
      :class="{ 'is-tool-approval': isToolApproval, 'is-question-dialog': !isToolApproval }"
      role="dialog"
      tabindex="-1"
      :aria-labelledby="titleId"
      :aria-describedby="descriptionIds"
      :aria-busy="isProcessing"
    >
      <div class="approval-content">
        <div v-if="isToolApproval" class="tool-approval-block">
          <div class="approval-header tool-approval-header">
            <div class="tool-approval-context">
              <span class="tool-approval-icon">
                <component :is="activeToolIcon" :size="17" />
              </span>
              <span>{{ toolDisplayName(activeToolRequest?.name) }}</span>
              <code>{{ activeToolRequest?.name }}</code>
            </div>
            <span v-if="actionRequests.length > 1" class="tool-progress-label">
              {{ activeToolIndex + 1 }} / {{ actionRequests.length }}
            </span>
          </div>

          <div
            v-if="actionRequests.length > 1"
            class="tool-approval-progress"
            aria-label="审批进度"
          >
            <span
              v-for="(_, index) in actionRequests"
              :key="index"
              class="tool-progress-step"
              :class="{
                active: index === activeToolIndex,
                completed: Boolean(toolDecisions[index])
              }"
            >
              {{ index + 1 }}
            </span>
          </div>

          <h4 :id="titleId" class="tool-approval-question">
            {{ toolApprovalQuestion }}
          </h4>

          <div
            v-if="activeToolRequest"
            class="tool-args-disclosure"
            :class="{ 'is-expanded': toolArgsExpanded }"
          >
            <button
              :id="summaryId"
              type="button"
              class="tool-args-trigger"
              :aria-expanded="toolArgsExpanded"
              :aria-controls="toolArgsExpanded ? argsId : undefined"
              @click="toolArgsExpanded = !toolArgsExpanded"
            >
              <code>{{ toolApprovalSummary }}</code>
              <ChevronDown
                :size="15"
                class="tool-args-chevron"
                :class="{ 'is-expanded': toolArgsExpanded }"
              />
            </button>
            <transition name="tool-args-expand">
              <div v-if="toolArgsExpanded" class="tool-args-panel">
                <pre :id="argsId" class="tool-args-expanded">{{
                  formattedToolArgs
                }}</pre>
              </div>
            </transition>
          </div>
        </div>

        <div v-else class="question-dialog-header">
          <div class="question-dialog-heading">
            <CircleHelp :size="19" aria-hidden="true" />
            <span>问题</span>
          </div>
          <div class="question-dialog-navigation">
            <template v-if="!isFormMode">
              <button
                type="button"
                class="question-icon-button"
                aria-label="上一题"
                :disabled="isProcessing || activeQuestionIndex === 0"
                @click="setActiveQuestion(activeQuestionIndex - 1)"
              >
                <ChevronLeft :size="19" />
              </button>
              <span class="question-progress" aria-live="polite">
                {{ activeQuestionIndex + 1 }} / {{ normalizedQuestions.length }}
              </span>
              <button
                type="button"
                class="question-icon-button"
                aria-label="下一题"
                :disabled="isProcessing || activeQuestionIndex >= normalizedQuestions.length - 1"
                @click="setActiveQuestion(activeQuestionIndex + 1)"
              >
                <ChevronRight :size="19" />
              </button>
            </template>
            <span v-else class="question-progress" aria-live="polite">
              {{ normalizedQuestions.length }} 项
            </span>
            <button
              type="button"
              class="question-icon-button question-close-button"
              aria-label="关闭问题"
              :disabled="isProcessing"
              @click="handleCancel"
            >
              <X :size="19" />
            </button>
          </div>
        </div>

        <div
          v-if="!isToolApproval && normalizedQuestions.length"
          class="question-block"
          :class="{ 'question-form': isFormMode }"
        >
          <div
            v-for="(questionItem, questionIndex) in displayedQuestions"
            :key="questionItem.questionId || questionIndex"
            class="question-form-item"
          >
            <h4
              :id="questionIndex === 0 ? titleId : undefined"
              :ref="(element) => setQuestionTitleRef(element, questionIndex)"
              class="question-title"
              tabindex="-1"
            >
              <span>{{ getQuestionTypeLabel(questionItem) }}：</span>{{ questionItem.question }}
            </h4>

            <div v-if="questionItem.operation" class="approval-operation">
              <span class="label">操作：</span>
              <span class="operation-text">{{ questionItem.operation }}</span>
            </div>

            <div v-if="questionItem.answerMode !== 'text'" class="question-options">
              <label
                v-for="(optionItem, optionIndex) in questionItem.options"
                :key="`${questionItem.questionId}-${optionItem.value}-${optionIndex}`"
                class="option-item"
                :class="{
                  selected: getSelected(questionItem.questionId).includes(optionItem.value)
                }"
              >
                <input
                  v-if="questionItem.multiSelect"
                  type="checkbox"
                  :value="optionItem.value"
                  :checked="getSelected(questionItem.questionId).includes(optionItem.value)"
                  :disabled="isProcessing"
                  @change="toggleSelect(questionItem.questionId, optionItem.value)"
                />
                <input
                  v-else
                  type="radio"
                  :name="`${formId}-option-${questionItem.questionId}`"
                  :value="optionItem.value"
                  :checked="getSelected(questionItem.questionId)[0] === optionItem.value"
                  :disabled="isProcessing"
                  @change="setSingle(questionItem.questionId, optionItem.value)"
                />
                <span class="option-index" aria-hidden="true">{{ optionIndex + 1 }}</span>
                <div class="option-content">
                  <span
                    class="option-label"
                    :class="{ recommended: isRecommendedOption(optionItem, optionIndex) }"
                  >
                    {{ optionItem.label }}
                  </span>
                  <span
                    v-if="optionItem.description"
                    :id="`${formId}-option-desc-${questionIndex}-${optionIndex}`"
                    class="option-description"
                    :class="{
                      expanded: isOptionExpanded(questionItem.questionId, optionIndex)
                    }"
                  >
                    {{ optionItem.description }}
                  </span>
                  <button
                    v-if="optionHasDetails(optionItem)"
                    type="button"
                    class="option-details-toggle"
                    :aria-expanded="isOptionExpanded(questionItem.questionId, optionIndex)"
                    :aria-controls="`${formId}-option-desc-${questionIndex}-${optionIndex}`"
                    @click.stop.prevent="
                      toggleOptionDetails(questionItem.questionId, optionIndex)
                    "
                  >
                    {{
                      isOptionExpanded(questionItem.questionId, optionIndex)
                        ? '收起详情'
                        : '展开详情'
                    }}
                  </button>
                </div>
              </label>
            </div>

            <div
              class="question-response-bar"
              :class="{
                'free-text-answer': questionItem.answerMode === 'text',
                'other-input': questionItem.answerMode !== 'text',
                selected:
                  questionItem.answerMode !== 'text' && isCustomAnswerSelected(questionItem)
              }"
            >
              <template v-if="questionItem.answerMode === 'text'">
                <label class="visually-hidden" :for="`${formId}-answer-${questionItem.questionId}`">
                  回答 {{ questionItem.question }}
                </label>
                <textarea
                  :id="`${formId}-answer-${questionItem.questionId}`"
                  :ref="(element) => setAnswerTextareaRef(element, questionIndex)"
                  :value="answerTexts[questionItem.questionId] || ''"
                  :disabled="isProcessing"
                  rows="2"
                  placeholder="请输入你的回答…"
                  @input="handleTextInput(questionItem.questionId, $event)"
                ></textarea>
              </template>
              <template v-else-if="questionItem.allowOther">
                <PencilLine :size="17" aria-hidden="true" />
                <label class="visually-hidden" :for="`${formId}-other-${questionItem.questionId}`">
                  自行填写回答
                </label>
                <textarea
                  :id="`${formId}-other-${questionItem.questionId}`"
                  :ref="(element) => setOtherTextareaRef(element, questionIndex)"
                  :value="answerTexts[questionItem.questionId] || ''"
                  :disabled="isProcessing"
                  rows="1"
                  placeholder="或自行填写回答"
                  @focus="selectOtherAnswer(questionItem.questionId)"
                  @input="handleTextInput(questionItem.questionId, $event)"
                ></textarea>
              </template>
              <span v-else class="response-bar-spacer" aria-hidden="true"></span>
              <div
                class="question-inline-actions"
                :class="{ 'is-floating-actions': !isFormMode }"
              >
                <template v-if="isFormMode">
                  <span v-if="isQuestionSkipped(questionItem)" class="question-skip-state">
                    已跳过
                  </span>
                  <button
                    class="btn btn-skip"
                    :disabled="isProcessing || submitDisabled"
                    @click="toggleSkipQuestion(questionItem.questionId)"
                  >
                    {{ isQuestionSkipped(questionItem) ? '取消跳过' : '跳过此项' }}
                  </button>
                </template>
                <template v-else>
                  <button
                    class="btn btn-skip"
                    @click="handleSkip"
                    :disabled="isProcessing || submitDisabled"
                  >
                    跳过
                  </button>
                  <button
                    class="btn btn-approve"
                    @click="handlePrimaryAction"
                    :disabled="isPrimaryButtonDisabled"
                  >
                    {{ primaryButtonText }}
                  </button>
                </template>
              </div>
            </div>
          </div>
          <div v-if="isFormMode" class="question-form-actions">
            <button
              class="btn btn-approve"
              :disabled="isSubmitDisabled || submitDisabled"
              @click="handleSubmit"
            >
              提交
            </button>
          </div>
        </div>
      </div>

      <div v-if="isToolApproval" class="approval-actions tool-approval-actions">
        <button
          ref="toolSecondaryButtonRef"
          type="button"
          class="btn btn-reject"
          :disabled="isProcessing"
          @click="submitDisabled ? handleCancel() : handleToolDecision('reject')"
        >
          {{ submitDisabled ? '停止本轮任务' : '拒绝' }}
        </button>
        <button
          v-if="!submitDisabled"
          ref="toolApproveButtonRef"
          type="button"
          class="btn btn-approve"
          :disabled="isProcessing"
          @click="handleToolDecision('approve')"
        >
          允许
        </button>
      </div>

      <p v-if="error" :id="errorId" class="approval-error" role="alert">{{ error }}</p>

      <div v-if="isProcessing" class="approval-processing">
        <span class="processing-spinner"></span>
        处理中...
      </div>
    </div>
  </transition>
</template>

<script setup>
import { computed, nextTick, ref, useId, watch } from 'vue'
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  PencilLine,
  Wrench,
  X
} from '@lucide/vue'
import {
  buildQuestionAnswer as buildQuestionAnswerValue,
  isQuestionAnswered as hasQuestionAnswer,
  mapQuestionsForDisplay
} from '@/modules/session/model/questionUtils'
import { getToolIcon } from '@/modules/session/ui/tools/toolRegistry'
import {
  buildToolApprovalDecisions,
  formatToolApprovalArgs,
  getToolApprovalSummary
} from '@/modules/session/model/toolApproval'

const TOOL_DISPLAY_NAMES = {
  write_file: '写入文件',
  edit_file: '编辑文件',
  execute: '执行命令',
  stop_command: '停止命令'
}

// 推荐项标记：ask_user_question 的工具描述允许模型在首个选项的 label 末尾加推荐标记，
// 中文界面用「（推荐）」，也兼容 "(Recommended)" 与半角括号写法。
const RECOMMENDED_MARKS = ['(Recommended)', '（推荐）', '(推荐)']
const isRecommendedOption = (optionItem, optionIndex) =>
  optionIndex === 0 && RECOMMENDED_MARKS.some((mark) => String(optionItem.label).includes(mark))

const props = defineProps({
  visible: { type: Boolean, default: false },
  processing: { type: Boolean, default: false },
  submitDisabled: { type: Boolean, default: false },
  questions: { type: Array, default: () => [] },
  kind: { type: String, default: 'question' },
  actionRequests: { type: Array, default: () => [] },
  waitpointId: { type: String, default: '' },
  error: { type: String, default: '' }
})

const emit = defineEmits(['submit', 'cancel'])
const formId = `turn-action-${useId()}`
const titleId = `${formId}-title`
const summaryId = `${formId}-summary`
const argsId = `${formId}-args`
const errorId = `${formId}-error`

const isProcessing = computed(() => props.processing)
const activeQuestionIndex = ref(0)
const selectedValues = ref({})
const answerTexts = ref({})
const skippedQuestionIds = ref([])
const expandedOptionKeys = ref([])
const customAnswerQuestionIds = ref([])
const otherTextareaRef = ref(null)
const answerTextareaRef = ref(null)
const questionTitleRef = ref(null)
const toolSecondaryButtonRef = ref(null)
const toolApproveButtonRef = ref(null)
const toolArgsExpanded = ref(false)
const toolDecisions = ref({})
const activeToolIndex = ref(0)
const OTHER_TEXTAREA_MAX_ROWS = 4

const normalizedQuestions = computed(() => {
  return mapQuestionsForDisplay(props.questions)
})
// [pisuan-custom] 问答的两种呈现（来自 localized 的界面定制）：多题时铺成一张表单、一次提交；
// 单题时一题一屏。上游始终一题一屏。
const isFormMode = computed(() => normalizedQuestions.value.length > 1)
const displayedQuestions = computed(() => {
  if (isFormMode.value) return normalizedQuestions.value
  return activeQuestion.value ? [activeQuestion.value] : []
})
const isToolApproval = computed(() => props.kind === 'tool_approval')
const activeToolRequest = computed(() => props.actionRequests[activeToolIndex.value] || null)
const descriptionIds = computed(() =>
  [
    isToolApproval.value && activeToolRequest.value ? summaryId : '',
    props.error ? errorId : ''
  ].filter(Boolean).join(' ') || undefined
)
const activeToolIcon = computed(() => getToolIcon(activeToolRequest.value?.name) || Wrench)
const toolApprovalQuestion = computed(() => {
  if (activeToolRequest.value?.name === 'execute') return '是否允许执行以下命令？'
  if (activeToolRequest.value?.name === 'stop_command') return '是否允许停止此命令？'
  if (activeToolRequest.value?.name === 'write_file') return '是否允许写入此文件？'
  if (activeToolRequest.value?.name === 'edit_file') return '是否允许编辑此文件？'
  return '是否允许执行此工具操作？'
})
const toolApprovalSummary = computed(() => getToolApprovalSummary(activeToolRequest.value))

const activeQuestion = computed(() => {
  if (normalizedQuestions.value.length === 0) return null
  const index = Math.min(activeQuestionIndex.value, normalizedQuestions.value.length - 1)
  return normalizedQuestions.value[index]
})

const getQuestionTypeLabel = (questionItem) => {
  if (questionItem?.answerMode === 'text') return '问答题'
  return questionItem?.multiSelect ? '多选题' : '单选题'
}

const resetForm = () => {
  activeQuestionIndex.value = 0
  selectedValues.value = {}
  answerTexts.value = {}
  skippedQuestionIds.value = []
  expandedOptionKeys.value = []
  customAnswerQuestionIds.value = []
  toolArgsExpanded.value = false
  toolDecisions.value = {}
  activeToolIndex.value = 0
}

// 表单模式下同一种 ref 对应多个元素（每题一个），只保留第一题的，供初始聚焦使用。
const setQuestionTitleRef = (element, index) => {
  if (index === 0) questionTitleRef.value = element
}

const setAnswerTextareaRef = (element, index) => {
  if (index === 0) answerTextareaRef.value = element
}

const setOtherTextareaRef = (element, index) => {
  if (index === 0) otherTextareaRef.value = element
}

// 支持 field-sizing: content 时，textarea 自适应与限高由 CSS 承担，以下 JS 仅服务旧浏览器。
const supportsFieldSizing = typeof CSS !== 'undefined' && CSS.supports('field-sizing', 'content')

const adjustOtherTextareaHeight = () => {
  // 表单模式每题的文本框各自自适应，不做整卡限高
  if (isFormMode.value) return
  if (supportsFieldSizing) return
  const textarea =
    activeQuestion.value?.answerMode === 'text' ? answerTextareaRef.value : otherTextareaRef.value
  if (!textarea) return

  const style = window.getComputedStyle(textarea)
  const lineHeight = Number.parseFloat(style.lineHeight) || 20
  const paddingY =
    (Number.parseFloat(style.paddingTop) || 0) + (Number.parseFloat(style.paddingBottom) || 0)
  const borderY =
    (Number.parseFloat(style.borderTopWidth) || 0) +
    (Number.parseFloat(style.borderBottomWidth) || 0)
  const maxHeight = lineHeight * OTHER_TEXTAREA_MAX_ROWS + paddingY + borderY

  textarea.style.height = 'auto'
  textarea.style.maxHeight = `${maxHeight}px`
  textarea.style.height = `${Math.min(textarea.scrollHeight, maxHeight)}px`
  textarea.style.overflowY = textarea.scrollHeight > maxHeight ? 'auto' : 'hidden'
}

const focusActiveQuestion = () => {
  // 表单模式聚焦到首个问题标题，而不是直接落到某个文本框
  if (isFormMode.value) {
    questionTitleRef.value?.focus()
    return
  }
  if (activeQuestion.value?.answerMode === 'text') {
    answerTextareaRef.value?.focus()
    return
  }
  questionTitleRef.value?.focus()
}

const markQuestionAnswered = (questionId) => {
  skippedQuestionIds.value = skippedQuestionIds.value.filter((id) => id !== questionId)
}

const handleTextInput = (questionId, event) => {
  answerTexts.value[questionId] = event.target.value
  // 按被输入的那道题判断，而不是 activeQuestion：表单模式下 activeQuestion 只是第一题，
  // 给后面的选择题输入自填文本时也必须标记为「自行填写」。
  const edited = normalizedQuestions.value.find((item) => item.questionId === questionId)
  if (edited && edited.answerMode !== 'text') {
    selectOtherAnswer(questionId)
  }
  markQuestionAnswered(questionId)
  adjustOtherTextareaHeight()
}

const selectOtherAnswer = (questionId) => {
  const question = normalizedQuestions.value.find((item) => item.questionId === questionId)
  if (!question || question.answerMode === 'text' || !question.allowOther) return

  if (!question.multiSelect) selectedValues.value[questionId] = []
  if (!customAnswerQuestionIds.value.includes(questionId)) {
    customAnswerQuestionIds.value = [...customAnswerQuestionIds.value, questionId]
  }
  markQuestionAnswered(questionId)
}

const setActiveQuestion = (index) => {
  if (isProcessing.value) return
  if (index < 0 || index >= normalizedQuestions.value.length) return
  activeQuestionIndex.value = index
  nextTick(() => {
    adjustOtherTextareaHeight()
    focusActiveQuestion()
  })
}

const syncAnswersWithQuestions = () => {
  const nextSelectedValues = {}
  const nextOtherTexts = {}
  const eligibleCustomAnswerIds = new Set(
    normalizedQuestions.value
      .filter((question) => question.answerMode !== 'text' && question.allowOther)
      .map((question) => question.questionId)
  )

  normalizedQuestions.value.forEach((questionItem) => {
    const questionId = questionItem.questionId

    const previousSelected = Array.isArray(selectedValues.value[questionId])
      ? selectedValues.value[questionId]
      : []
    const validSelected = previousSelected.filter((value) =>
      questionItem.options.some((option) => option?.value === value)
    )

    if (questionItem.multiSelect) {
      nextSelectedValues[questionId] = validSelected
    } else {
      const current = validSelected[0]
      if (current) {
        nextSelectedValues[questionId] = [current]
      } else {
        nextSelectedValues[questionId] = []
      }
    }

    const text = String(answerTexts.value[questionId] || '').trim()
    if (text) {
      nextOtherTexts[questionId] = text
    }
  })

  const validQuestionIds = new Set(normalizedQuestions.value.map((question) => question.questionId))

  selectedValues.value = nextSelectedValues
  answerTexts.value = nextOtherTexts
  customAnswerQuestionIds.value = customAnswerQuestionIds.value.filter((id) =>
    eligibleCustomAnswerIds.has(id)
  )
  skippedQuestionIds.value = skippedQuestionIds.value.filter((id) => validQuestionIds.has(id))
  expandedOptionKeys.value = []
}

const getSelected = (questionId) => {
  const selected = selectedValues.value[questionId]
  return Array.isArray(selected) ? selected : []
}

const isCustomAnswerSelected = (questionItem) =>
  customAnswerQuestionIds.value.includes(questionItem.questionId)

// 选项说明折叠：说明较长时默认只露 3 行，点「展开详情」看全文
const optionDetailsKey = (questionId, optionIndex) => `${questionId}::${optionIndex}`

const isOptionExpanded = (questionId, optionIndex) =>
  expandedOptionKeys.value.includes(optionDetailsKey(questionId, optionIndex))

const toggleOptionDetails = (questionId, optionIndex) => {
  const key = optionDetailsKey(questionId, optionIndex)
  expandedOptionKeys.value = expandedOptionKeys.value.includes(key)
    ? expandedOptionKeys.value.filter((item) => item !== key)
    : [...expandedOptionKeys.value, key]
}

const optionHasDetails = (optionItem) => {
  const description = String(optionItem?.description || '')
  return description.split('\n').filter((line) => line.trim()).length > 3 || description.length > 180
}

watch(
  () => props.visible,
  (newVal) => {
    if (newVal) {
      activeQuestionIndex.value = 0
      activeToolIndex.value = 0
      toolArgsExpanded.value = false
      nextTick(() => {
        adjustOtherTextareaHeight()
        if (isToolApproval.value) {
          toolSecondaryButtonRef.value?.focus()
        } else {
          focusActiveQuestion()
        }
      })
      return
    }

    if (!newVal) {
      resetForm()
    }
  },
  { immediate: true }
)

watch(() => props.submitDisabled, (disabled) => {
  if (disabled && toolApproveButtonRef.value === document.activeElement) {
    void nextTick(() => toolSecondaryButtonRef.value?.focus())
  }
})

watch(
  normalizedQuestions,
  () => {
    syncAnswersWithQuestions()
    if (activeQuestionIndex.value >= normalizedQuestions.value.length) {
      activeQuestionIndex.value = Math.max(0, normalizedQuestions.value.length - 1)
    }
    nextTick(() => {
      adjustOtherTextareaHeight()
    })
  },
  { immediate: true, deep: true }
)

const toggleSelect = (questionId, value) => {
  if (isProcessing.value) return

  customAnswerQuestionIds.value = customAnswerQuestionIds.value.filter((id) => id !== questionId)
  const current = getSelected(questionId)
  if (current.includes(value)) {
    selectedValues.value[questionId] = current.filter((item) => item !== value)
  } else {
    selectedValues.value[questionId] = [...current, value]
  }
  markQuestionAnswered(questionId)
  nextTick(() => {
    adjustOtherTextareaHeight()
  })
}

const setSingle = (questionId, value) => {
  if (isProcessing.value) return
  selectedValues.value[questionId] = [value]
  customAnswerQuestionIds.value = customAnswerQuestionIds.value.filter((id) => id !== questionId)
  markQuestionAnswered(questionId)
  nextTick(() => {
    adjustOtherTextareaHeight()
  })
}

const isQuestionAnswered = (questionItem) => {
  return hasQuestionAnswer(
    questionItem,
    getSelected(questionItem.questionId),
    answerTexts.value[questionItem.questionId],
    isCustomAnswerSelected(questionItem)
  )
}

const isQuestionSkipped = (questionItem) =>
  skippedQuestionIds.value.includes(questionItem.questionId)

const isQuestionComplete = (questionItem) =>
  isQuestionAnswered(questionItem) || isQuestionSkipped(questionItem)

const isSubmitDisabled = computed(() => {
  if (isProcessing.value || props.submitDisabled) return true
  if (normalizedQuestions.value.length === 0) return true

  return normalizedQuestions.value.some((questionItem) => !isQuestionComplete(questionItem))
})

const isLastQuestion = computed(() => {
  if (normalizedQuestions.value.length === 0) return true
  return activeQuestionIndex.value >= normalizedQuestions.value.length - 1
})

const isCurrentQuestionAnswered = computed(() => {
  if (!activeQuestion.value) return false
  return isQuestionAnswered(activeQuestion.value)
})

const primaryButtonText = computed(() =>
  isFormMode.value || isLastQuestion.value ? '提交' : '下一步'
)

const isPrimaryButtonDisabled = computed(() => {
  if (isProcessing.value || props.submitDisabled) return true
  if (isFormMode.value) return isSubmitDisabled.value
  if (!activeQuestion.value) return true

  if (isLastQuestion.value) {
    return isSubmitDisabled.value
  }

  return !isCurrentQuestionAnswered.value
})

const getQuestionAnswer = (questionItem) => {
  return buildQuestionAnswerValue(
    questionItem,
    getSelected(questionItem.questionId),
    answerTexts.value[questionItem.questionId],
    isCustomAnswerSelected(questionItem)
  )
}

// 跳过的题提交空字符串而不是从答案里删键：服务端要求回答覆盖等待点的全部问题并保持顺序，
// 缺键会被整条拒绝（「回答必须覆盖等待点全部问题并保持顺序」）。空答案由模型自行理解。
const SKIPPED_ANSWER = ''

const buildAnswer = () => {
  const answer = {}
  normalizedQuestions.value.forEach((questionItem) => {
    if (isQuestionSkipped(questionItem) && !isQuestionAnswered(questionItem)) {
      answer[questionItem.questionId] = SKIPPED_ANSWER
    } else if (isQuestionAnswered(questionItem)) {
      answer[questionItem.questionId] = getQuestionAnswer(questionItem)
    }
  })
  return answer
}

const handleSubmit = () => {
  if (isSubmitDisabled.value) return
  emit('submit', buildAnswer(), props.waitpointId)
}

const handlePrimaryAction = () => {
  if (isPrimaryButtonDisabled.value) return

  if (isFormMode.value || isLastQuestion.value) {
    handleSubmit()
    return
  }

  setActiveQuestion(activeQuestionIndex.value + 1)
}

const handleSkip = () => {
  if (isProcessing.value || props.submitDisabled || !activeQuestion.value) return

  const questionId = activeQuestion.value.questionId
  if (!skippedQuestionIds.value.includes(questionId)) {
    skippedQuestionIds.value = [...skippedQuestionIds.value, questionId]
  }

  if (isLastQuestion.value) {
    handleSubmit()
    return
  }

  setActiveQuestion(activeQuestionIndex.value + 1)
}

const toggleSkipQuestion = (questionId) => {
  if (isProcessing.value || props.submitDisabled) return

  if (skippedQuestionIds.value.includes(questionId)) {
    skippedQuestionIds.value = skippedQuestionIds.value.filter((id) => id !== questionId)
    return
  }
  skippedQuestionIds.value = [...skippedQuestionIds.value, questionId]
}

const handleCancel = () => {
  if (isProcessing.value) return
  emit('cancel', props.waitpointId)
}

const handleToolDecision = (decision) => {
  if (isProcessing.value || props.submitDisabled || !activeToolRequest.value) return

  const nextDecisions = { ...toolDecisions.value, [activeToolIndex.value]: decision }
  toolDecisions.value = nextDecisions

  if (activeToolIndex.value < props.actionRequests.length - 1) {
    toolArgsExpanded.value = false
    activeToolIndex.value += 1
    return
  }

  emit('submit', {
    decisions: buildToolApprovalDecisions(nextDecisions, props.actionRequests.length)
  }, props.waitpointId)
}

const toolDisplayName = (name) => TOOL_DISPLAY_NAMES[name] || '工具调用'

const formattedToolArgs = computed(() => formatToolApprovalArgs(activeToolRequest.value?.args))
</script>

<style scoped lang="less">
.approval-modal {
  background: var(--gray-0);
  border-radius: 12px 12px;
  box-shadow: 0 -4px 16px rgba(0, 0, 0, 0.12);
  margin: 0 auto 8px;
  max-width: 800px;
  min-width: 360px;
  width: fit-content;
  border: 1px solid var(--gray-200);

  &.is-question-dialog {
    align-self: stretch;
    width: 100%;
    max-width: none;
    min-width: 0;
    margin: 0;
    border-radius: 24px;
    box-shadow: 0 6px 18px var(--shadow-1);
    // 段落模板推荐的候选项描述较长，题目+选项整体会高过视口，底部提交按钮被挤出屏幕。
    // 这里给弹窗整体加高度上限，并让内容区自己滚动；头部（题号/关闭）固定不滚。
    display: flex;
    flex-direction: column;
    max-height: min(72vh, 640px);
    overflow: hidden;
  }

  &.is-tool-approval {
    align-self: stretch;
    display: flex;
    flex-direction: column;
    justify-content: center;
    width: 100%;
    max-width: none;
    min-width: 0;
    margin: 0;
    border-radius: 13px;
    box-shadow:
      0 12px 32px var(--shadow-1),
      0 2px 8px var(--shadow-1);
  }
}

.approval-content {
  padding: 16px 20px;
}

// [pisuan-custom] 问题弹窗改为纵向 flex：内容区独占剩余高度并可滚动，
// min-height:0 是关键——否则 flex 子项按内容撑开，max-height 无法真正生效。
.is-question-dialog .approval-content {
  padding: 13px 16px 12px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  flex: 1 1 auto;
}

.question-dialog-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 12px;
  flex: 0 0 auto;
}

.question-dialog-heading,
.question-dialog-navigation {
  display: flex;
  align-items: center;
}

.question-dialog-heading {
  gap: 8px;
  color: var(--color-text-secondary);
  font-size: var(--type-dense-size);
  font-weight: var(--type-weight-medium);
}

.question-dialog-navigation {
  gap: 4px;
}

.question-progress {
  min-width: 54px;
  color: var(--color-text-secondary);
  font-size: 13px;
  text-align: center;
}

.question-icon-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;

  &:hover:not(:disabled) {
    background: var(--gray-50);
    color: var(--color-text);
  }

  &:focus-visible {
    outline: 2px solid var(--main-color);
    outline-offset: 1px;
  }

  &:disabled {
    color: var(--gray-300);
    cursor: not-allowed;
  }
}

.question-close-button {
  margin-left: 4px;
}

.approval-header {
  display: flex;
  justify-content: flex-start;
  align-items: center;
  margin-bottom: 12px;
}

.approval-header h4 {
  margin: 0;
  font-size: var(--type-section-size);
  font-weight: var(--type-weight-semibold);
  color: var(--color-text);
  text-align: left;
}

.question-block {
  min-height: 0;
  // 单题模式（isFormMode=false）不会套用 .question-form，需要在这里单独开启滚动，
  // 否则段落模板推荐这类「一题带 5 个长选项」的内容仍会把弹窗顶出视口。
  flex: 1 1 auto;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.question-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding-right: 4px;
  // 高度上限交由外层弹窗（72vh）控制，这里只负责在剩余空间内滚动，
  // 避免两层高度上限互相打架导致提前截断。
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.question-form-item {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.question-form-item + .question-form-item {
  padding-top: 14px;
  border-top: 1px solid var(--gray-100);
}

.question-form-actions {
  display: flex;
  justify-content: flex-end;
  padding-top: 2px;
}

.question-skip-state {
  color: var(--color-text-secondary);
  font-size: 12px;
  white-space: nowrap;
}

.question-title {
  margin: 0 0 10px;
  color: var(--color-text);
  font-size: 14px;
  font-weight: 500;
  line-height: 1.8;
  overflow-wrap: anywhere;

  &:focus {
    outline: none;
  }

  span {
    font-weight: 600;
  }
}

.tool-approval-header {
  justify-content: space-between;
  margin-bottom: 10px;
}

.tool-approval-context {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: var(--color-text-secondary);
  font-size: 13px;
  font-weight: 500;

  code {
    overflow: hidden;
    color: var(--color-text-tertiary);
    font-size: 11px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.tool-approval-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
}

.tool-approval-progress {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
}

.tool-progress-step {
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  border: 1px solid var(--gray-150);
  background: var(--gray-25);
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;

  &.active {
    border-color: var(--main-300);
    background: var(--main-50);
    color: var(--main-700);
  }

  &.completed {
    border-color: var(--gray-300);
    background: var(--gray-100);
    color: var(--color-text);
  }
}

.tool-progress-label {
  color: var(--color-text-secondary);
  font-size: 12px;
}

.tool-approval-question {
  margin: 0 0 12px;
  color: var(--color-text);
  font-size: var(--type-section-size);
  font-weight: var(--type-weight-semibold);
  line-height: var(--type-leading-snug);
}

.tool-args-disclosure {
  width: 100%;
  border: 1px solid var(--gray-150);
  border-radius: 8px;
  background: var(--gray-25);
  overflow: hidden;

  &.is-expanded .tool-args-trigger {
    border-bottom: 1px solid var(--gray-150);
  }
}

.tool-args-trigger {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 42px;
  padding: 10px 12px;
  border: 0;
  background: transparent;
  color: var(--color-text-secondary);
  text-align: left;
  cursor: pointer;

  > span,
  > svg {
    flex-shrink: 0;
  }

  code {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    color: var(--color-text);
    font-family: var(--font-mono);
    font-size: var(--type-dense-size);
    line-height: 1.55;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  &:hover {
    border-color: var(--gray-300);
    background: var(--gray-50);
  }

  &:focus-visible {
    outline: 2px solid var(--main-color);
    outline-offset: -2px;
  }
}

.tool-args-chevron {
  transition: transform 0.2s ease;

  &.is-expanded {
    transform: rotate(180deg);
  }
}

.tool-args-panel {
  max-height: 300px;
  overflow: hidden;
}

.tool-args-expanded {
  box-sizing: border-box;
  max-height: 300px;
  margin: 0;
  padding: 12px;
  overflow: auto;
  background: var(--gray-10);
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: var(--type-meta-size);
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.tool-args-expand-enter-active,
.tool-args-expand-leave-active {
  transition:
    max-height 0.22s ease,
    opacity 0.18s ease;
}

.tool-args-expand-enter-from,
.tool-args-expand-leave-to {
  max-height: 0;
  opacity: 0;
}

.tool-args-expand-enter-to,
.tool-args-expand-leave-from {
  max-height: 300px;
  opacity: 1;
}

.approval-operation {
  background: var(--gray-50);
  padding: 10px 12px;
  border-radius: 6px;
  font-size: 13px;
  line-height: 1.5;
  display: flex;
  gap: 6px;
  margin-bottom: 10px;
}

.approval-operation .label {
  color: var(--gray-600);
  font-weight: 500;
  flex-shrink: 0;
}

.approval-operation .operation-text {
  color: var(--gray-800);
  word-break: break-word;
}

.question-options {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.option-item {
  display: flex;
  align-items: center;
  gap: 12px;
  box-sizing: border-box;
  width: 100%;
  min-height: 40px;
  padding: 4px 8px;
  border: 1px solid transparent;
  border-radius: 7px;
  color: var(--color-text);
  font-size: 14px;
  cursor: pointer;

  input {
    position: absolute;
    width: 1px;
    height: 1px;
    opacity: 0;
    pointer-events: none;
  }

  &:hover {
    background: var(--gray-25);
  }

  &:focus-within {
    border-color: var(--main-color);
    outline: 2px solid var(--main-50);
  }

  &:has(.option-details-toggle:focus) {
    border-color: transparent;
    outline: none;
  }

  &.selected {
    background: var(--main-10);

    .option-index {
      border-color: var(--main-color);
      background: var(--main-color);
      color: var(--gray-0);
    }
  }
}

.option-index {
  display: inline-flex;
  flex: 0 0 30px;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border: 1px solid var(--gray-200);
  border-radius: 999px;
  background: var(--gray-25);
  color: var(--color-text-secondary);
  font-size: 13px;
}

.option-content {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.option-label {
  line-height: 1.4;
  color: var(--color-text);

  &.recommended {
    color: var(--main-color);
    font-weight: 600;
  }
}

.option-description {
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.45;
  word-break: break-word;
  white-space: pre-line;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;

  &.expanded {
    display: block;
    max-height: 260px;
    overflow-y: auto;
    -webkit-line-clamp: unset;
  }
}

.option-details-toggle {
  align-self: flex-start;
  margin-top: 2px;
  padding: 4px 0;
  border: 0;
  background: transparent;
  color: var(--main-color);
  font-size: 12px;
  line-height: 1.5;
  cursor: pointer;

  &:hover {
    text-decoration: underline;
  }

  &:focus-visible {
    outline: 2px solid var(--main-color);
    outline-offset: 2px;
  }
}

.question-response-bar {
  box-sizing: border-box;
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 42px;
  margin-top: 4px;
  padding: 4px 5px 4px 14px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--color-text-secondary);
  transition:
    background-color 0.18s ease,
    border-color 0.18s ease;

  &:hover {
    background: var(--gray-25);
  }
}

.question-response-bar textarea {
  flex: 1;
  min-width: 0;
  background: transparent;
  color: var(--color-text);
  border: 0;
  padding: 5px 10px;
  font-size: 13px;
  line-height: 1.5;
  font-family: inherit;
  outline: none;
  resize: none;
  overflow-y: hidden;
  box-sizing: border-box;
}

.question-response-bar textarea::placeholder {
  color: var(--color-text-secondary);
  opacity: 1;
}

.question-response-bar textarea:focus {
  outline: none;
}

.question-response-bar:focus-within {
  border-color: var(--main-color);
  background: var(--gray-25);
  box-shadow: 0 0 0 2px var(--main-50);
}

.other-input.selected {
  border-color: var(--main-300);
  background: var(--main-10);
}

.free-text-answer {
  align-items: flex-end;
  min-height: 70px;
  border-color: var(--gray-150);
  background: var(--gray-0);

  textarea {
    min-height: 54px;
    max-height: 112px;
    font-size: 14px;
    overflow-y: auto;
  }
}

.response-bar-spacer {
  flex: 1;
}

.question-inline-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 6px;

  .btn {
    min-width: 64px;
    min-height: 34px;
    padding: 5px 12px;
    border-radius: 6px;
  }

  // [pisuan-custom] 单题模式下内容区会独立滚动，把「跳过/提交」吸附在底部，
  // 免得候选多时用户要滚到最底部才能提交（原来这行被顶出视口）。
  &.is-floating-actions {
    position: sticky;
    bottom: 0;
    z-index: 1;
    margin-top: 4px;
    padding: 8px 0 4px;
    background: var(--gray-0);
  }
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.approval-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 10px 20px 14px;
}

.tool-approval-actions {
  justify-content: flex-end;
  padding-top: 4px;

  .btn {
    flex: 0 0 auto;
    min-width: 82px;
  }
}

.btn {
  flex: 0 0 auto;
  min-width: 76px;
  min-height: 34px;
  padding: 7px 16px;
  border: none;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn:focus-visible {
  outline: 2px solid var(--main-color);
  outline-offset: 2px;
}

.btn-reject {
  border: 1px solid var(--gray-200);
  background: var(--gray-25);
  color: var(--gray-700);
}

.btn-skip {
  border: 1px solid var(--gray-200);
  background: var(--gray-0);
  color: var(--color-text);
}

.btn-skip:hover:not(:disabled) {
  border-color: var(--gray-300);
  background: var(--gray-25);
}

.btn-reject:hover:not(:disabled) {
  background: var(--gray-200);
}

.btn-approve {
  background: var(--main-color);
  color: var(--gray-0);
}

.btn-approve:hover:not(:disabled) {
  background: var(--main-700);
}

.approval-processing {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 10px;
  color: var(--gray-600);
  font-size: 13px;
  background: var(--gray-25);
  border-top: 1px solid var(--gray-100);
}

.processing-spinner {
  width: 14px;
  height: 14px;
  border: 2px solid var(--gray-300);
  border-top-color: var(--main-color);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.slide-up-enter-active,
.slide-up-leave-active {
  transition: all 0.25s ease;
}

.slide-up-enter-from {
  opacity: 0;
  transform: translateY(20px);
}

.slide-up-leave-to {
  opacity: 0;
  transform: translateY(20px);
}

@media (max-width: 520px) {
  .approval-modal {
    width: calc(100vw - 12px);
    min-width: 0;
  }

  .approval-modal.is-tool-approval {
    width: 100%;
  }

  .approval-content {
    padding: 12px 16px;
  }

  .question-dialog-header {
    margin-bottom: 10px;
  }

  .question-dialog-heading {
    font-size: 13px;
  }

  .question-icon-button {
    width: 40px;
    height: 40px;
  }

  .question-progress {
    min-width: 46px;
    font-size: 12px;
  }

  .question-title,
  .approval-header h4 {
    font-size: 14px;
  }

  .approval-operation {
    font-size: 12px;
    padding: 8px 10px;
  }

  .approval-actions {
    padding: 10px 16px 12px;
    gap: 8px;
  }

  .question-response-bar {
    padding-right: 4px;
  }

  .question-inline-actions {
    gap: 6px;

    .btn {
      min-width: 58px;
      min-height: 40px;
      padding: 6px 10px;
    }
  }

  .tool-approval-context code {
    display: none;
  }

  .btn {
    min-height: 32px;
    padding: 6px 14px;
    font-size: 12px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .slide-up-enter-active,
  .slide-up-leave-active {
    transition: none;
  }

  .processing-spinner {
    animation-duration: 1.5s;
  }

  .tool-args-chevron,
  .tool-args-expand-enter-active,
  .tool-args-expand-leave-active {
    transition: none;
  }
}
</style>
