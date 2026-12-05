/** 将标准问题字段映射为组件显示模型，不解析兼容格式或生成回答 ID。

[pisuan-custom] kind === 'slot' 的问题项（插槽填写表单）额外带上 slot 字段：这些字段由后端
ask_user_question 的插槽表单扩展给出，已在服务端入口校验，这里只做映射、不清洗。
 */
const SLOT_TEXT_FIELDS = ['unit', 'example', 'help', 'origin', 'confidence']

export const mapQuestionsForDisplay = (questions) => {
  if (!Array.isArray(questions)) return []

  return questions
    .filter((item) => item && typeof item.question === 'string')
    .map((item) => {
      const isSlot = item.kind === 'slot'
      const options = isSlot || !Array.isArray(item.options) ? [] : item.options
      const multiSelect = item.multi_select === true
      let answerMode = 'text'
      if (options.length) answerMode = multiSelect ? 'multiple' : 'single'
      const mapped = {
        questionId: item.question_id,
        question: item.question,
        options,
        multiSelect,
        allowOther: item.allow_other !== false,
        operation: item.operation || '',
        answerMode
      }
      if (isSlot) {
        mapped.kind = 'slot'
        mapped.required = item.required !== false
        mapped.wide = item.wide === true
        for (const field of SLOT_TEXT_FIELDS) {
          if (typeof item[field] === 'string' && item[field].trim()) mapped[field] = item[field]
        }
        if (typeof item.value === 'string' && item.value.trim()) mapped.value = item.value
      }
      return mapped
    })
}

/**
 * 规范化插槽表单的章节、模板与提交文案
 */
export const normalizeSlotForm = (rawForm) => {
  if (!rawForm || typeof rawForm !== 'object' || Array.isArray(rawForm)) return null

  const form = {}
  for (const [sourceKey, targetKey] of [
    ['title', 'title'],
    ['kicker', 'kicker'],
    ['section', 'section'],
    ['note', 'note'],
    ['submit_label', 'submitLabel'],
    ['submitLabel', 'submitLabel'],
    ['cancel_label', 'cancelLabel'],
    ['cancelLabel', 'cancelLabel']
  ]) {
    const value = String(rawForm[sourceKey] || '').trim()
    if (value && !form[targetKey]) form[targetKey] = value
  }

  if (Array.isArray(rawForm.breadcrumb)) {
    const breadcrumb = rawForm.breadcrumb.map((item) => String(item || '').trim()).filter(Boolean)
    if (breadcrumb.length) form.breadcrumb = breadcrumb
  }

  const template = rawForm.template
  if (template && typeof template === 'object' && !Array.isArray(template)) {
    const normalizedTemplate = {}
    const name = String(template.name || '').trim()
    if (name) normalizedTemplate.name = name
    if (Array.isArray(template.stages)) {
      const stages = template.stages.map((item) => String(item || '').trim()).filter(Boolean)
      if (stages.length) normalizedTemplate.stages = stages
    }
    const slotCount = Number(template.slot_count ?? template.slotCount)
    if (Number.isInteger(slotCount) && slotCount >= 0) normalizedTemplate.slotCount = slotCount
    if (Object.keys(normalizedTemplate).length) form.template = normalizedTemplate
  }

  return Object.keys(form).length ? form : null
}

/** 判断问题是否已有可提交答案。 */
export const isQuestionAnswered = (
  question,
  selectedValues = [],
  text = '',
  customAnswer = false
) => {
  const normalizedText = String(text || '').trim()
  if (question?.answerMode === 'text') return Boolean(normalizedText)
  if (question?.allowOther && customAnswer) return Boolean(normalizedText)
  return Array.isArray(selectedValues) && selectedValues.length > 0
}

/** 构建单题的 resume 答案。 */
export const buildQuestionAnswer = (
  question,
  selectedValues = [],
  text = '',
  customAnswer = false
) => {
  const normalizedText = String(text || '').trim()
  if (question?.answerMode === 'text') return normalizedText

  const selected = Array.isArray(selectedValues) ? selectedValues : []
  if (question?.allowOther && customAnswer) {
    return {
      type: 'other',
      text: normalizedText,
      selected
    }
  }
  return question?.multiSelect ? selected : selected[0]
}
