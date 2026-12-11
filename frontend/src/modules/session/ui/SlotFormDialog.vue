<template>
  <Teleport to="body">
    <Transition name="slot-form">
      <div v-if="visible" class="slot-form-overlay">
        <section
          ref="modalElement"
          class="slot-form-modal"
          role="dialog"
          aria-modal="true"
          aria-labelledby="slot-form-title"
          :aria-describedby="error ? errorId : undefined"
          tabindex="-1"
        >
          <header class="slot-form-head">
            <span class="slot-form-icon" aria-hidden="true">
              <ClipboardList :size="19" />
            </span>
            <div class="slot-form-heading">
              <div v-if="formKicker" class="slot-form-kicker">{{ formKicker }}</div>
              <h2 id="slot-form-title" class="slot-form-title">{{ formTitle }}</h2>
            </div>
            <div class="slot-form-head-right">
              <span v-if="sectionTitle" class="slot-section-pill">
                <b v-if="sectionNo">{{ sectionNo }}</b>
                {{ sectionTitle }}
              </span>
              <button
                type="button"
                class="slot-icon-button"
                aria-label="关闭表单"
                :disabled="isSubmitting"
                @click="requestClose"
              >
                <X :size="18" />
              </button>
            </div>
          </header>

          <div class="slot-form-body">
            <aside class="slot-context">
              <div class="slot-section-mark">
                <span v-if="sectionNo" class="slot-section-no">{{ sectionNo }}</span>
                <span class="slot-tag is-warning">待补数据</span>
              </div>
              <h3 class="slot-section-title">{{ sectionTitle || '插槽填写' }}</h3>
              <div v-if="form.breadcrumb?.length" class="slot-breadcrumb">
                <template v-for="(crumb, index) in form.breadcrumb" :key="`${crumb}-${index}`">
                  <span v-if="index > 0" class="slot-breadcrumb-sep" aria-hidden="true">/</span>
                  <span>{{ crumb }}</span>
                </template>
              </div>

              <div v-if="form.template?.name" class="slot-template-card">
                <div class="slot-template-head">
                  <BookOpen :size="14" aria-hidden="true" />
                  <span>{{ form.template.name }}</span>
                  <span class="slot-tag is-success">已选定</span>
                </div>
                <ol v-if="form.template.stages?.length" class="slot-template-stages">
                  <li v-for="stage in form.template.stages" :key="stage">{{ stage }}</li>
                </ol>
                <div v-if="form.template.slotCount !== undefined" class="slot-template-foot">
                  <Info :size="12" aria-hidden="true" />
                  结构化模板，共 {{ form.template.slotCount }} 个插槽
                </div>
              </div>

              <template v-if="prefilledQuestions.length">
                <div class="slot-context-head">
                  已自动填入
                  <span class="slot-context-count">{{ prefilledQuestions.length }} 项</span>
                </div>
                <div
                  v-for="questionItem in prefilledQuestions"
                  :key="questionItem.questionId"
                  class="slot-auto-row"
                  :class="{ 'is-missing': isRequiredMissing(questionItem) }"
                >
                  <div class="slot-auto-top">
                    <span>{{ questionItem.question }}</span>
                    <span v-if="questionItem.origin" class="slot-tag is-origin">
                      {{ originLabel(questionItem.origin) }}
                    </span>
                    <span v-if="questionItem.confidence" class="slot-tag is-success">
                      {{ questionItem.confidence }}置信度
                    </span>
                    <button type="button" class="slot-link-button" @click="toggleEdit(questionItem)">
                      {{ isEditing(questionItem.questionId) ? '收起' : '修改' }}
                    </button>
                  </div>
                  <div
                    v-if="!isEditing(questionItem.questionId)"
                    class="slot-auto-value"
                    :class="{ 'is-empty': !valueOf(questionItem) }"
                  >
                    {{ valueOf(questionItem) || '（空）' }}
                    <span v-if="questionItem.unit && valueOf(questionItem)" class="slot-unit">
                      {{ questionItem.unit }}
                    </span>
                  </div>
                  <span
                    v-else
                    class="slot-input-shell"
                    :class="{ 'is-invalid': isRequiredMissing(questionItem) }"
                  >
                    <input
                      :ref="(element) => setInputRef(element, questionItem.questionId)"
                      :value="values[questionItem.questionId] || ''"
                      type="text"
                      :placeholder="questionItem.example || '请输入'"
                      :disabled="isSubmitting"
                      autocomplete="off"
                      :aria-label="questionItem.question"
                      @input="handleInput(questionItem.questionId, $event)"
                      @keydown.enter="handleEnter"
                    />
                  </span>
                </div>

                <div class="slot-context-note">
                  <Info :size="12" aria-hidden="true" />
                  自动填入只使用高置信度且可溯源的数据，提交前可在这里核对来源。
                </div>
              </template>
            </aside>

            <div class="slot-form-panel">
              <div class="slot-form-intro">
                <div>
                  <h3>
                    待补充数据
                    <span class="slot-count">{{ pendingQuestions.length }} 项</span>
                  </h3>
                  <p>填写后直接提交，不会作为对话消息发送。</p>
                </div>
                <span v-if="prefilledQuestions.length" class="slot-ready-badge">
                  <Check :size="12" aria-hidden="true" />
                  {{ prefilledQuestions.length }} 项已就绪
                </span>
              </div>

              <div class="slot-field-grid">
                <label
                  v-for="questionItem in pendingQuestions"
                  :key="questionItem.questionId"
                  class="slot-field"
                  :class="{ 'is-wide': questionItem.wide }"
                >
                  <span class="slot-field-label">
                    <span>{{ questionItem.question }}</span>
                    <span v-if="questionItem.required !== false" class="slot-required">*</span>
                    <span v-if="questionItem.unit" class="slot-unit">{{ questionItem.unit }}</span>
                    <span v-if="questionItem.required === false" class="slot-optional">选填</span>
                  </span>
                  <span
                    class="slot-input-shell"
                    :class="{ 'is-invalid': isRequiredMissing(questionItem) }"
                  >
                    <input
                      :ref="(element) => setInputRef(element, questionItem.questionId)"
                      :value="values[questionItem.questionId] || ''"
                      type="text"
                      :placeholder="questionItem.example || '请输入'"
                      :disabled="isSubmitting"
                      autocomplete="off"
                      @input="handleInput(questionItem.questionId, $event)"
                      @keydown.enter="handleEnter"
                    />
                  </span>
                  <span v-if="questionItem.help" class="slot-field-help">
                    {{ questionItem.help }}
                  </span>
                </label>
              </div>

              <div v-if="form.note" class="slot-form-note">
                <Info :size="12" aria-hidden="true" />
                {{ form.note }}
              </div>
            </div>
          </div>

          <footer class="slot-form-foot">
            <div class="slot-foot-summary">
              <Check :size="14" aria-hidden="true" />
              <span>
                <b>{{ filledRequired }} / {{ requiredTotal }} 项必填</b>
                <template v-if="optionalTotal"> · {{ optionalTotal }} 项选填</template>
              </span>
              <span v-if="showMissing && missingRequired.length" class="slot-foot-missing">
                还差 {{ missingRequired.length }} 项
              </span>
              <!-- 提交失败等来自对话页的原因（上游任务模型的契约），同一张表单可直接重试 -->
              <span v-if="error" :id="errorId" class="slot-foot-error" role="alert">
                {{ error }}
              </span>
            </div>
            <div class="slot-foot-actions">
              <button
                type="button"
                class="slot-btn is-secondary"
                :disabled="isSubmitting"
                @click="requestClose"
              >
                {{ cancelLabel }}
              </button>
              <button
                type="button"
                class="slot-btn is-primary"
                :class="{ 'is-disabled': !canSubmit || submitDisabled }"
                :aria-disabled="!canSubmit || isSubmitting || submitDisabled"
                :disabled="isSubmitting || submitDisabled"
                @click="handleSubmit"
              >
                {{ submitLabel }}
                <ArrowRight :size="15" aria-hidden="true" />
              </button>
            </div>
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import { ArrowRight, BookOpen, Check, ClipboardList, Info, X } from '@lucide/vue'
import { mapQuestionsForDisplay, normalizeSlotForm } from '@/modules/session/model/questionUtils'

const props = defineProps({
  visible: { type: Boolean, default: false },
  questions: { type: Array, default: () => [] },
  form: { type: Object, default: null },
  formKey: { type: String, default: '' },
  // [pisuan-custom] 接入上游任务模型所需的两个契约，与上游的 HumanApprovalModal 一致：
  // error 是提交失败等原因（等待点保留时显示在表单里）；submitDisabled 表示任务已无法继续
  // （如对话的工作目录不可用），此时只能取消。
  error: { type: String, default: '' },
  submitDisabled: { type: Boolean, default: false }
})

const errorId = `slot-form-error-${useId()}`

const emit = defineEmits(['submit', 'cancel'])

const ORIGIN_LABELS = {
  template: '模板',
  kb: '知识库',
  conversation: '对话上文',
  user: '用户确认'
}

const values = ref({})
const editingQuestionIds = ref([])
const isSubmitting = ref(false)
const showMissing = ref(false)
const inputElements = new Map()
const modalElement = ref(null)
let previousBodyOverflow = ''
let bodyScrollLocked = false
let activeFormKey = null
let previouslyFocused = null

const normalizedQuestions = computed(() => mapQuestionsForDisplay(props.questions))
const form = computed(() => normalizeSlotForm(props.form) || {})
const formTitle = computed(() => form.value.title || '填写表单')
const formKicker = computed(() => form.value.kicker || '')
const submitLabel = computed(() => form.value.submitLabel || '提交')
const cancelLabel = computed(() => form.value.cancelLabel || '取消')
const prefilledQuestions = computed(() =>
  normalizedQuestions.value.filter((question) => question.value)
)
const pendingQuestions = computed(() =>
  normalizedQuestions.value.filter((question) => !question.value)
)
const requiredQuestions = computed(() =>
  normalizedQuestions.value.filter((question) => question.required !== false)
)
const optionalQuestions = computed(() =>
  normalizedQuestions.value.filter((question) => question.required === false)
)
const requiredTotal = computed(() => requiredQuestions.value.length)
const optionalTotal = computed(() => optionalQuestions.value.length)
const missingRequired = computed(() =>
  requiredQuestions.value.filter((question) => isMissing(question))
)
const filledRequired = computed(() => requiredTotal.value - missingRequired.value.length)
const canSubmit = computed(() => missingRequired.value.length === 0)
const sectionParts = computed(() => {
  const raw = String(form.value.section || '').trim()
  const matched = raw.match(/^(\d+(?:\.\d+)*)[\s、.．-]+(.+)$/)
  return matched ? { no: matched[1], title: matched[2].trim() } : { no: '', title: raw }
})
const sectionNo = computed(() => sectionParts.value.no)
const sectionTitle = computed(() => sectionParts.value.title)

const valueOf = (questionItem) =>
  String(values.value[questionItem.questionId] || '').trim()

const isMissing = (questionItem) => !valueOf(questionItem)
const isRequiredMissing = (questionItem) =>
  showMissing.value && questionItem.required !== false && isMissing(questionItem)

const isEditing = (questionId) => editingQuestionIds.value.includes(questionId)

const toggleEdit = (questionItem) => {
  const questionId = questionItem.questionId
  editingQuestionIds.value = isEditing(questionId)
    ? editingQuestionIds.value.filter((id) => id !== questionId)
    : [...editingQuestionIds.value, questionId]
  if (!isEditing(questionId)) return
  nextTick(() => inputElements.get(questionId)?.focus())
}

const originLabel = (origin) => ORIGIN_LABELS[origin] || origin

const setInputRef = (element, questionId) => {
  if (element) inputElements.set(questionId, element)
  else inputElements.delete(questionId)
}

const handleInput = (questionId, event) => {
  values.value[questionId] = event.target.value
}

const lockBodyScroll = (locked) => {
  if (typeof document === 'undefined') return
  if (locked === bodyScrollLocked) return
  if (locked) {
    previousBodyOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    bodyScrollLocked = true
    return
  }
  document.body.style.overflow = previousBodyOverflow
  previousBodyOverflow = ''
  bodyScrollLocked = false
}

const focusFirstMissing = () => {
  const target = missingRequired.value[0]
  if (!target) return
  if (prefilledQuestions.value.includes(target) && !isEditing(target.questionId)) {
    toggleEdit(target)
  }
  nextTick(() => {
    const element = inputElements.get(target.questionId)
    element?.focus()
    element?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
  })
}

const resetForm = () => {
  const nextValues = {}
  normalizedQuestions.value.forEach((questionItem) => {
    nextValues[questionItem.questionId] = questionItem.value || ''
  })
  values.value = nextValues
  editingQuestionIds.value = []
  showMissing.value = false
  isSubmitting.value = false
}

const handleSubmit = () => {
  if (isSubmitting.value || props.submitDisabled) return
  if (!canSubmit.value) {
    showMissing.value = true
    focusFirstMissing()
    return
  }

  // 每一项都出现在答案里，选填项留空提交空字符串：服务端要求回答覆盖等待点的全部问题
  // 并保持顺序，缺键会被整条拒绝。空答案由模型按「未填写」理解。
  const answer = {}
  normalizedQuestions.value.forEach((questionItem) => {
    answer[questionItem.questionId] = valueOf(questionItem)
  })
  isSubmitting.value = true
  emit('submit', answer)
}

const handleEnter = (event) => {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  handleSubmit()
}

const requestClose = () => {
  if (isSubmitting.value) return
  emit('cancel')
}

const handleEscape = (event) => {
  if (event?.isComposing || event?.keyCode === 229) return
  requestClose()
}

const handleDocumentKeydown = (event) => {
  if (event.key === 'Escape') handleEscape(event)
}

let escapeHandlerAttached = false

const attachEscape = () => {
  if (
    escapeHandlerAttached ||
    typeof document === 'undefined' ||
    typeof document.addEventListener !== 'function'
  ) {
    return
  }
  document.addEventListener('keydown', handleDocumentKeydown)
  escapeHandlerAttached = true
}

const detachEscape = () => {
  if (!escapeHandlerAttached) return
  document.removeEventListener('keydown', handleDocumentKeydown)
  escapeHandlerAttached = false
}

const restoreFocus = () => {
  previouslyFocused?.focus?.({ preventScroll: true })
  previouslyFocused = null
}

watch(
  () => [props.visible, props.formKey],
  ([visible, formKey]) => {
    lockBodyScroll(visible)
    if (!visible) {
      detachEscape()
      isSubmitting.value = false
      restoreFocus()
      return
    }
    attachEscape()
    if (!previouslyFocused && typeof document !== 'undefined') {
      previouslyFocused = document.activeElement
    }
    if (formKey !== activeFormKey) {
      resetForm()
      activeFormKey = formKey
    } else {
      isSubmitting.value = false
    }
    nextTick(() => {
      const firstEmpty = normalizedQuestions.value.find((questionItem) => isMissing(questionItem))
      const target = inputElements.get(firstEmpty?.questionId) || modalElement.value
      target?.focus?.({ preventScroll: true })
    })
  },
  { immediate: true }
)

// 对话页回传了原因（如提交失败）而等待点仍在：解除提交中状态，同一张表单可以直接重试。
watch(
  () => props.error,
  (error) => {
    if (error) isSubmitting.value = false
  }
)

onBeforeUnmount(() => {
  detachEscape()
  lockBodyScroll(false)
  restoreFocus()
})
</script>

<style scoped lang="less">
.slot-form-overlay {
  position: fixed;
  inset: 0;
  z-index: 1250;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 28px;
  background: rgba(0, 0, 0, 0.48);
  backdrop-filter: blur(3px);
}

.slot-form-modal {
  display: flex;
  flex-direction: column;
  width: min(960px, 100%);
  height: min(720px, calc(100vh - 48px));
  height: min(720px, calc(100dvh - 48px));
  overflow: hidden;
  border: 1px solid var(--gray-200);
  border-radius: 16px;
  background: var(--gray-0);
  box-shadow: 0 28px 72px var(--shadow-4);

  &:focus {
    outline: none;
  }
}

.slot-form-head {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 20px;
  border-bottom: 1px solid var(--gray-100);
}

.slot-form-icon {
  display: grid;
  flex: 0 0 38px;
  width: 38px;
  height: 38px;
  place-items: center;
  border-radius: 10px;
  background: var(--main-50);
  color: var(--main-600);
}

.slot-form-kicker {
  color: var(--main-600);
  font-size: var(--type-caption-size);
  font-weight: 600;
  letter-spacing: 0.09em;
  line-height: 1.5;
}

.slot-form-title {
  margin: 0;
  color: var(--color-text);
  font-size: 16px;
  font-weight: 600;
  line-height: 1.4;
}

.slot-form-head-right {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.slot-section-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 26px;
  padding: 0 10px;
  border: 1px solid var(--gray-200);
  border-radius: 999px;
  background: var(--gray-25);
  color: var(--color-text-secondary);
  font-size: 11px;
  font-weight: 500;
  white-space: nowrap;

  b {
    color: var(--main-700);
    font-family: var(--font-mono);
    font-size: var(--type-caption-size);
  }
}

.slot-icon-button {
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
    background: var(--gray-100);
    color: var(--color-text);
  }

  &:focus-visible {
    outline: 2px solid var(--main-color);
    outline-offset: 1px;
  }

  &:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }
}

.slot-form-body {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 306px minmax(0, 1fr);
}

.slot-context {
  min-height: 0;
  padding: 20px;
  overflow: auto;
  border-right: 1px solid var(--gray-100);
  background: var(--gray-25);
  scrollbar-width: thin;
  scrollbar-color: var(--gray-200) transparent;
}

.slot-section-mark {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-bottom: 6px;
}

.slot-section-no {
  display: inline-grid;
  place-items: center;
  min-width: 44px;
  height: 32px;
  padding: 0 9px;
  border-radius: 8px;
  background: var(--main-600);
  color: var(--gray-0);
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.slot-section-title {
  margin: 0;
  color: var(--color-text);
  font-size: var(--type-section-size);
  font-weight: var(--type-weight-semibold);
  line-height: 1.4;
}

.slot-breadcrumb {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  margin-top: 4px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.6;
}

.slot-breadcrumb-sep {
  color: var(--gray-400);
  font-family: var(--font-mono);
}

.slot-template-card {
  margin-top: 16px;
  padding: 12px;
  border: 1px solid var(--gray-150);
  border-radius: 11px;
  background: var(--gray-0);
}

.slot-template-head {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--color-text);
  font-size: 12px;
  font-weight: 600;

  > svg {
    color: var(--main-600);
  }

  .slot-tag {
    margin-left: auto;
  }
}

.slot-template-stages {
  display: flex;
  flex-direction: column;
  gap: 0;
  margin: 10px 0 0;
  padding: 0;
  list-style: none;

  li {
    position: relative;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 4px 0 4px 16px;
    color: var(--color-text-secondary);
    font-size: 11px;
    line-height: 1.45;

    &::before {
      position: absolute;
      top: 11px;
      left: 2px;
      width: 5px;
      height: 5px;
      border-radius: 50%;
      background: var(--main-300);
      content: '';
    }

    & + li::after {
      position: absolute;
      top: -5px;
      left: 4px;
      width: 1px;
      height: 10px;
      background: var(--main-100);
      content: '';
    }
  }
}

.slot-template-foot {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 9px;
  padding-top: 9px;
  border-top: 1px solid var(--gray-100);
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}

.slot-context-head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 18px 0 8px;
  color: var(--color-text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.slot-context-count {
  color: var(--color-text-tertiary);
  font-weight: 400;
}

.slot-auto-row {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 9px 10px;
  border: 1px solid var(--gray-150);
  border-radius: 8px;
  background: var(--gray-0);

  & + & {
    margin-top: 6px;
  }

  &.is-missing {
    border-color: var(--color-error-500);
  }
}

.slot-auto-top {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}

.slot-auto-value {
  color: var(--color-text);
  font-size: var(--type-dense-size);
  font-weight: var(--type-weight-regular);
  line-height: 1.45;

  &.is-empty {
    color: var(--color-text-tertiary);
  }
}

.slot-context-note {
  display: flex;
  gap: 6px;
  margin-top: 18px;
  padding: 9px 10px;
  border-radius: 8px;
  background: var(--gray-0);
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.55;

  > svg {
    flex: 0 0 auto;
    margin-top: 1px;
    color: var(--main-500);
  }
}

.slot-form-panel {
  min-height: 0;
  padding: 20px 24px;
  overflow: auto;
  scrollbar-width: thin;
  scrollbar-color: var(--gray-200) transparent;
}

.slot-form-intro {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 16px;

  h3 {
    display: flex;
    align-items: center;
    gap: 7px;
    margin: 0;
    color: var(--color-text);
    font-size: 14px;
    font-weight: 600;
    line-height: 1.4;
  }

  p {
    margin: 2px 0 0;
    color: var(--color-text-tertiary);
    font-size: 11px;
    line-height: 1.5;
  }
}

.slot-count {
  display: inline-grid;
  place-items: center;
  min-width: 20px;
  height: 18px;
  padding: 0 6px;
  border-radius: 999px;
  background: var(--color-warning-50);
  color: var(--color-warning-900);
  font-size: var(--type-caption-size);
  font-weight: 600;
}

.slot-ready-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 24px;
  margin-left: auto;
  padding: 0 8px;
  border-radius: 999px;
  background: var(--color-success-50);
  color: var(--color-success-700);
  font-size: var(--type-caption-size);
  font-weight: 600;
  white-space: nowrap;
}

.slot-field-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px 18px;
}

.slot-field {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;

  &.is-wide {
    grid-column: 1 / -1;
  }
}

.slot-field-label {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
}

.slot-required {
  color: var(--color-error-500);
}

.slot-optional {
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  font-weight: 400;
}

.slot-unit {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--gray-100);
  color: var(--color-text-tertiary);
  font-family: var(--font-mono);
  font-size: var(--type-caption-size);
  font-weight: 500;
}

.slot-input-shell {
  display: flex;
  align-items: center;
  height: 40px;
  padding: 0 11px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-0);
  transition:
    border-color 0.16s ease,
    box-shadow 0.16s ease;

  &:focus-within {
    border-color: var(--main-color);
    box-shadow: 0 0 0 2px var(--main-50);
  }

  &.is-invalid {
    border-color: var(--color-error-500);
  }

  input {
    width: 100%;
    padding: 0;
    border: 0;
    outline: none;
    background: transparent;
    color: var(--color-text);
    font-family: inherit;
    font-size: 13px;
    line-height: 1.4;

    &::placeholder {
      color: var(--color-text-tertiary);
    }
  }
}

.slot-field-help {
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.5;
}

.slot-form-note {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 18px;
  padding: 9px 10px;
  border: 1px dashed var(--gray-200);
  border-radius: 8px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.55;

  > svg {
    flex: 0 0 auto;
    margin-top: 1px;
    color: var(--main-500);
  }
}

.slot-form-foot {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 20px;
  border-top: 1px solid var(--gray-100);
  background: var(--gray-25);
}

.slot-foot-summary {
  display: flex;
  flex-wrap: wrap;
  min-width: 0;
  align-items: center;
  gap: 7px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);

  > svg {
    flex: 0 0 auto;
    color: var(--color-success-700);
  }

  b {
    color: var(--color-text-secondary);
    font-weight: 600;
  }
}

.slot-foot-missing {
  color: var(--color-error-500);
}

// 对话页回传的原因（提交失败等），独占摘要区的一行
.slot-foot-error {
  flex: 1 1 100%;
  color: var(--color-error-700);
  font-size: var(--type-meta-size);
  line-height: 1.5;
}

.slot-foot-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.slot-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  white-space: normal;
  text-align: center;
  gap: 6px;
  min-height: 34px;
  padding: 7px 14px;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color 0.16s ease,
    border-color 0.16s ease,
    opacity 0.16s ease;

  &:focus-visible {
    outline: 2px solid var(--main-color);
    outline-offset: 2px;
  }

  &:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }

  &.is-secondary {
    border: 1px solid var(--gray-200);
    background: var(--gray-0);
    color: var(--color-text);

    &:hover:not(:disabled) {
      background: var(--gray-100);
    }
  }

  &.is-primary {
    border: 1px solid var(--main-color);
    background: var(--main-color);
    color: var(--gray-0);

    &:hover:not(:disabled) {
      border-color: var(--main-700);
      background: var(--main-700);
    }

    &.is-disabled {
      opacity: 0.55;
      cursor: not-allowed;
    }
  }
}

.slot-tag {
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 0 6px;
  border-radius: 4px;
  background: var(--gray-100);
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  font-weight: 500;
  white-space: nowrap;

  &.is-origin {
    background: var(--main-50);
    color: var(--main-700);
  }

  &.is-success {
    background: var(--color-success-50);
    color: var(--color-success-700);
  }

  &.is-warning {
    background: var(--color-warning-50);
    color: var(--color-warning-900);
  }
}

.slot-link-button {
  margin-left: auto;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: var(--main-color);
  font-size: var(--type-caption-size);
  cursor: pointer;

  &:hover {
    text-decoration: underline;
  }

  &:focus-visible {
    outline: 2px solid var(--main-color);
    outline-offset: 2px;
  }
}

.slot-form-enter-active,
.slot-form-leave-active {
  transition: opacity 0.18s ease;
}

.slot-form-enter-from,
.slot-form-leave-to {
  opacity: 0;
}

.slot-form-enter-from .slot-form-modal,
.slot-form-leave-to .slot-form-modal {
  transform: translateY(10px) scale(0.99);
}

.slot-form-modal {
  transition: transform 0.18s ease;
}

@media (max-width: 900px) {
  .slot-form-overlay {
    padding: 0;
  }

  .slot-form-modal {
    width: 100%;
    height: 100vh;
    height: 100dvh;
    border: 0;
    border-radius: 0;
  }

  .slot-form-body {
    grid-template-columns: 1fr;
    overflow: auto;
  }

  .slot-context {
    overflow: visible;
    border-right: 0;
    border-bottom: 1px solid var(--gray-100);
    padding: 16px;
  }

  .slot-template-card,
  .slot-context-note {
    display: none;
  }

  .slot-form-panel {
    overflow: visible;
    padding: 16px;
  }

  .slot-field-grid {
    grid-template-columns: 1fr;
  }

  .slot-ready-badge,
  .slot-section-pill {
    display: none;
  }

  .slot-icon-button {
    width: 40px;
    height: 40px;
  }

  .slot-link-button {
    min-height: 32px;
    padding: 4px 0;
    font-size: 11px;
  }
}

@media (max-width: 520px) {
  .slot-form-head {
    padding: 12px 16px;
  }

  .slot-form-foot {
    padding: 10px 16px;
  }

  .slot-foot-summary {
    display: none;
  }

  .slot-foot-actions {
    width: 100%;
  }

  .slot-btn {
    flex: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .slot-form-enter-active,
  .slot-form-leave-active,
  .slot-form-modal,
  .slot-input-shell,
  .slot-btn {
    transition: none;
  }
}
</style>
