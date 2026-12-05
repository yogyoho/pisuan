/**
 * 逐节写作推荐卡的识别与说明解析。
 *
 * `ask_user_question` 的候选项只保证 label/value/description；
 * 这里从真实 description 中提取可验证的份数、原文、插槽和结构，
 * 解析不到时保持为空，由界面降级展示。
 */

const MORE_VALUES = new Set(['__more__', 'next_page', 'see_more', 'more', 'show_more'])
const STOP_VALUES = new Set(['__stop__', 'stop', 'pause'])
const FALLBACK_VALUES = new Set([
  'switch_group',
  'skip_group',
  'none',
  'no_template',
  'regular',
  'skip'
])

const FIELD_LABELS = [
  '来源',
  '结构',
  '预览',
  '完整模板',
  '插槽清单',
  '插槽',
  '适用',
  '匹配',
  '所属子节',
  '模板原文',
  '原文',
  '详情'
]

const SECTION_VALUE_RE = /^\s*(\d+(?:\.\d+)*)(?:\s+|$)/
const TEMPLATE_VALUE_RE = /^\s*TPL_/i

const normalizeText = (value) => String(value || '').replace(/\r\n?/g, '\n').trim()

const toNumber = (value) => {
  const number = Number(value)
  return Number.isFinite(number) ? number : null
}

const hasRecommendationMark = (label) =>
  /[（(]\s*(?:推荐|recommended)\s*[）)]/i.test(String(label || ''))

const stripRecommendationMark = (label) =>
  String(label || '')
    .replace(/[（(]\s*(?:推荐|recommended)\s*[）)]/gi, '')
    .trim()

const isMoreOption = (option) => {
  const value = String(option?.value || '').trim()
  const label = stripRecommendationMark(option?.label)
  return MORE_VALUES.has(value) || /^(?:看|查看|浏览|加载)?其余|更多|下一页/.test(label)
}

const isStopOption = (option) => {
  const value = String(option?.value || '').trim()
  const label = stripRecommendationMark(option?.label)
  return STOP_VALUES.has(value) || /^(?:先停一下|暂停|结束|稍后)/.test(label)
}

const isFallbackOption = (option) => {
  const value = String(option?.value || '').trim()
  const label = stripRecommendationMark(option?.label)
  return (
    FALLBACK_VALUES.has(value) ||
    /^都不用|^不用模板|^不套用|^按常规写法|^换一组/.test(label)
  )
}

const isSectionValue = (value) => SECTION_VALUE_RE.test(String(value || ''))

const parseSectionLabel = (label) => {
  const cleaned = stripRecommendationMark(label)
    .replace(/^(?:写|选择|选|继续写|开始写)\s*/, '')
    .trim()
  const match = cleaned.match(/^(\d+(?:\.\d+)*)\s*(.*)$/)
  if (!match) return { sectionNo: '', sectionTitle: '' }
  return {
    sectionNo: match[1],
    sectionTitle: match[2].replace(/^[、.．:：\-—\s]+/, '').trim()
  }
}

const isSectionOption = (option) => {
  if (!option || isMoreOption(option) || isStopOption(option) || isFallbackOption(option)) {
    return false
  }
  const value = String(option.value || '').trim()
  const label = stripRecommendationMark(option.label)
  return isSectionValue(value) || /^(?:写|选择|选|继续写|开始写)?\s*\d+(?:\.\d+)*\s+/.test(label)
}

const MORE_SECTION_PREFIX_RE =
  /^(?:(?:翻到下一页|下一页|继续列出|列出|另列|还有|另有|其余|剩余)[，,：:\s]*)+/
const MORE_SECTION_ENTRY_RE =
  /(?:^|[、，,；;\n]\s*)(\d+(?:\.\d+)+)\s*([\s\S]*?)(?=(?:[、，,；;\n]\s*)\d+(?:\.\d+)+|$)/g

/**
 * 从「查看其余」选项说明中提取尚未展示的子节名称。
 *
 * 后端分页说明可能写成「继续列出 6.1.4、6.1.5.2 矿区矿井水…」，
 * 子节标题本身也可能含「、」（如「2015、2020年和2030年」）或小数；
 * 因此只在开头或分隔符后的下一条子节编号前切分，解析不到时保持为空。
 */
export const parseMoreSections = (description) => {
  const text = normalizeText(description).replace(MORE_SECTION_PREFIX_RE, '')
  if (!text) return []

  const seen = new Set()
  const sections = []
  for (const match of text.matchAll(MORE_SECTION_ENTRY_RE)) {
    if (seen.has(match[1])) continue
    seen.add(match[1])
    sections.push({
      sectionNo: match[1],
      sectionTitle: match[2]
        .replace(/^[、.．:：\-—…\s]+/, '')
        .replace(/[。；;，,…、\s]+$/, '')
        .trim()
    })
  }
  return sections
}

const isTemplateOption = (option) => {
  if (!option || isMoreOption(option) || isStopOption(option) || isFallbackOption(option)) {
    return false
  }
  const value = String(option.value || '').trim()
  const description = normalizeText(option.description)
  return TEMPLATE_VALUE_RE.test(value) || (!isSectionValue(value) && /模板原文|完整模板/.test(description))
}

/**
 * 从说明文本中提取标记字段，遇到下一个行首标记停止。
 */
const extractField = (text, label) => {
  const separatorIndex = text.search(new RegExp(`${label}[：:]`))
  if (separatorIndex < 0) return ''

  const markerEnd = text.indexOf('：', separatorIndex)
  const colonEnd = text.indexOf(':', separatorIndex)
  const start = (markerEnd >= 0 && (colonEnd < 0 || markerEnd < colonEnd) ? markerEnd : colonEnd) + 1
  if (start <= 0) return ''

  let end = text.length
  for (const nextLabel of FIELD_LABELS) {
    if (nextLabel === label) continue
    for (const separator of ['：', ':']) {
      const nextIndex = text.indexOf(`\n${nextLabel}${separator}`, start)
      if (nextIndex >= 0 && nextIndex < end) end = nextIndex
    }
  }
  return text.slice(start, end).trim()
}

const extractSingleLineField = (text, label) => {
  const value = extractField(text, label)
  if (!value) return ''
  return value.split('\n')[0].split('。')[0].split('｜')[0].trim()
}

const extractQuotes = (text) => {
  const quotes = []
  for (const line of text.split('\n')) {
    const match = line.trim().match(/^(?:原文|模板原文)[：:]\s*(.*)$/)
    if (match && match[1].trim()) quotes.push(match[1].trim())
  }
  return quotes
}

const splitSlots = (raw) => {
  if (!raw) return []
  const value = raw.trim().replace(/^[:：]\s*/, '')
  if (!value || /^\d+\s*(?:项|个)$/.test(value)) return []
  return value
    .split(/[、，,；;／/]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

const extractSlots = (text) => {
  const slotList = text.match(/插槽清单[：:]\s*([^\n]+)/)
  if (slotList) return splitSlots(slotList[1])

  const slotLine = text.match(/插槽[：:]\s*([^\n]+)/)
  if (!slotLine) return []
  if (/^\s*\d+\s*(?:项|个)/.test(slotLine[1])) return []
  return splitSlots(slotLine[1])
}

const extractSlotCount = (text, slots) => {
  const match =
    text.match(/(?:插槽清单|插槽|槽位)\s*[:：]?\s*(\d+)\s*(?:项|个)/i) ||
    text.match(/(?:原|共)\s*(\d+)\s*(?:个)?\s*插槽/i) ||
    text.match(/(\d+)\s*个?\s*插槽/i)
  if (match) return toNumber(match[1])
  if (/无插槽/.test(text)) return 0
  return slots.length || null
}

const extractTemplateCount = (text) => {
  const match =
    text.match(/(\d+)\s*份模板/) ||
    text.match(/候选\s*(\d+)\s*份/) ||
    text.match(/模板\s*(\d+)\s*份/)
  return match ? toNumber(match[1]) : null
}

const extractSampleCount = (text) => {
  const match = text.match(/(\d+)\s*个\s*(?:样例节|来源节)/)
  return match ? toNumber(match[1]) : null
}

const extractStructure = (text) => {
  const match = text.match(/结构[：:]\s*([^\n。]+)/)
  return match ? match[1].trim() : ''
}

const splitStages = (structure) => {
  if (!structure) return []
  return structure
    .split(/\s*(?:→|->|⇒|—>)\s*/)
    .map((item) => item.trim())
    .filter(Boolean)
}

const extractReason = (text) => {
  const match = text.match(/(?:匹配|适用)[：:]\s*([^\n]+)/)
  return match ? match[1].trim() : ''
}

const extractSummary = (lines) => {
  const line = lines.find((item) => {
    if (FIELD_LABELS.some((label) => item.startsWith(`${label}：`) || item.startsWith(`${label}:`))) {
      return false
    }
    return !/^详情[：:]/.test(item)
  })
  return line ? line.split('。')[0].trim() : ''
}

const extractNotes = (text) => {
  const notes = []
  const blocks = text.split(/\n\s*\n/)
  if (blocks.length > 1) {
    for (const line of blocks.slice(1).join('\n\n').split('\n')) {
      const trimmed = line.trim()
      if (trimmed && !/^详情[：:]/.test(trimmed)) notes.push(trimmed)
    }
  }
  for (const line of text.split('\n')) {
    const trimmed = line.trim()
    if (/^(?:另|两份|三份|以上)/.test(trimmed) && !notes.includes(trimmed)) notes.push(trimmed)
  }
  return notes
}

const inferTemplateKind = (label, parsed) => {
  const combined = `${label} ${parsed.fullTemplate} ${parsed.preview}`
  if (parsed.slotCount === 0) return '无插槽'
  if (/\|/.test(parsed.fullTemplate) || /表\s*\d|一览表|表格|题注|表头/.test(combined)) return '表格'
  return '叙述段'
}

/**
 * 解析选项说明中的公共字段。
 */
export const parseOptionDescription = (description) => {
  const text = normalizeText(description)
  const lines = text.split('\n').map((line) => line.trim()).filter(Boolean)
  const fullTemplate =
    extractField(text, '模板原文') || extractField(text, '完整模板')
  const preview = extractSingleLineField(text, '预览')
  const quotes = extractQuotes(text)
  const structure = extractStructure(text)
  const slots = extractSlots(text)
  const slotCount = extractSlotCount(text, slots)
  const templateCount = extractTemplateCount(text)
  const sampleCount = extractSampleCount(text)
  const notes = extractNotes(text)

  return {
    summary: extractSummary(lines),
    quotes,
    notes,
    fullTemplate,
    preview: preview || quotes[0] || '',
    structure,
    stages: splitStages(structure),
    source: extractSingleLineField(text, '来源'),
    section: extractSingleLineField(text, '所属子节'),
    reason: extractReason(text),
    slots,
    slotCount: slotCount === 0 ? 0 : slotCount,
    templateCount,
    sampleCount
  }
}

/**
 * 解析子节候选卡中的单个选项。
 */
export const parseSectionOption = (option) => {
  const label = stripRecommendationMark(option?.label)
  const parsed = parseOptionDescription(option?.description)
  const section = parseSectionLabel(label)
  return {
    ...option,
    label,
    rawLabel: String(option?.label || ''),
    recommended: hasRecommendationMark(option?.label),
    ...section,
    ...parsed
  }
}

/**
 * 解析模板候选卡中的单个选项。
 */
export const parseTemplateOption = (option) => {
  const label = stripRecommendationMark(option?.label)
  const parsed = parseOptionDescription(option?.description)
  const kindLabel = inferTemplateKind(label, parsed)
  return {
    ...option,
    label,
    rawLabel: String(option?.label || ''),
    recommended: hasRecommendationMark(option?.label),
    ...parsed,
    source: parsed.source || (TEMPLATE_VALUE_RE.test(String(option?.value || '')) ? '模板库' : ''),
    kindLabel
  }
}

/**
 * 判断一组问题是否属于逐节写作的候选推荐卡。
 */
export const detectRecommendation = (questions) => {
  if (!Array.isArray(questions) || questions.length !== 1) return null
  const question = questions[0]
  const options = Array.isArray(question?.options) ? question.options : []
  if (!options.length || question?.multiSelect) return null

  const contentOptions = options.filter(
    (option) => !isMoreOption(option) && !isStopOption(option)
  )
  const sectionOptions = contentOptions.filter(isSectionOption)
  const templateOptions = contentOptions.filter(isTemplateOption)
  const text = String(question?.question || '')
  const sectionCopy = sectionOptions.some((option) =>
    /份模板|候选\s*\d+\s*份|样例节|来源节|原文[：:]/.test(String(option?.description || ''))
  )

  if (
    sectionOptions.length &&
    !templateOptions.length &&
    (/子节|选节|逐节|接着写|先写|下一节|章节|写法/.test(text) || sectionCopy)
  ) {
    return { stage: 'section', question }
  }

  if (
    templateOptions.length &&
    (/模板|用哪份|写法/.test(text) ||
      templateOptions.some((option) => /模板原文|完整模板|插槽/.test(String(option?.description || ''))))
  ) {
    return { stage: 'template', question }
  }

  return null
}

/**
 * 识别并解析推荐卡，返回界面可直接消费的结构。
 */
export const parseRecommendation = (questions) => {
  const detection = detectRecommendation(questions)
  if (!detection) return null

  const parse = detection.stage === 'section' ? parseSectionOption : parseTemplateOption
  const options = detection.question.options.map(parse)
  const contentOptions = options.filter(
    (option) => !isMoreOption(option) && !isStopOption(option)
  )

  return {
    stage: detection.stage,
    question: { ...detection.question, options },
    options,
    contentOptions,
    sectionOptions: contentOptions.filter((option) => !isFallbackOption(option)),
    templateOptions: contentOptions.filter((option) => !isFallbackOption(option)),
    fallbackOption: contentOptions.find(isFallbackOption) || null,
    moreOption: options.find(isMoreOption) || null,
    stopOption: options.find(isStopOption) || null
  }
}

export {
  hasRecommendationMark,
  isFallbackOption,
  isMoreOption,
  isSectionOption,
  isStopOption,
  isTemplateOption,
  parseSectionLabel,
  stripRecommendationMark
}
