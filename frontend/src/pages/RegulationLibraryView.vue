<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import DOMPurify from 'dompurify'
import { copyTextToClipboard } from '@/shared/lib/clipboard'
import { ArrowRight, CircleHelp, Download, Info, RefreshCw, ShieldCheck } from '@lucide/vue'
import { regulationApi } from '@/apis/regulation-library'
import { createTableEditor, toTableHtml } from '@/shared/lib/tableEditor'
import {
  regulationStatusClass,
  regulationStatusLabel,
  regulationTableRoleClass,
  regulationTableRoleLabel,
  pdfDirectIndicatorStatusClass,
  pdfDirectIndicatorStatusLabel
} from '@/modules/regulation-library/model/regulationLibrary'

// 标准规范库加工工作台：UI 配方对齐环评域「语料元数据标注」。
const router = useRouter()
const loading = ref(false)
const loaded = ref(false)
const selectedFileIds = ref([])
const items = ref([])
const summary = ref({
  documents: 0,
  enriched: 0,
  indicators: 0,
  verified: 0,
  status_counts: {}
})
const keyword = ref('')
const boundKbId = ref('')
const status = ref('')
const settingOpen = ref(false)
const savingBinding = ref(false)
const kbList = ref([])
const bindingForm = ref({ kb_id: '' })
const page = ref(1)
const pageSize = ref(20)
const detailOpen = ref(false)
const detailLoading = ref(false)
const detail = ref(null)
const detailTab = ref('tables')
const directDetailForRecord = ref(null)
const detailRecord = ref(null)
const tableEditingId = ref(null)
const tableEditSaving = ref(false)
const tableOriginalViewIds = ref(new Set())
const tableEditor = shallowRef(null)
const tableEditHtmlStr = ref('')
const reparseLoadingId = ref(null)
const latestRecordJob = ref(null)
// 该文件的全部直连任务(新→旧),供运行历史 tab 使用
const recordJobHistory = ref([])
const detailDirectLoading = ref(false)
const detailDirectError = ref('')
const directOpen = ref(false)
const directCreating = ref(false)
const retryingFailedPages = ref(false)
const directLoading = ref(false)
const directLoaded = ref(false)
const directError = ref('')
const directJobs = ref([])
const directTotal = ref(0)
const cancelingDirectIds = reactive(new Set())
const directDetailOpen = ref(false)
const directDetailLoading = ref(false)
const directDetail = ref(null)
let directDisposed = false
let directRequestId = 0
let directTimer = null
let detailDirectRequestId = 0
let detailDirectTimer = null

// 直连任务状态桶：摘要分段条与图例的数据源；partial/conflict/canceled 等归入「其他」
const DIRECT_JOB_BUCKET_DEFS = [
  { key: 'success', statuses: ['success'], label: '成功' },
  { key: 'running', statuses: ['running'], label: '加工中' },
  { key: 'queued', statuses: ['queued'], label: '排队' },
  { key: 'failed', statuses: ['failed'], label: '失败' },
  { key: 'other', statuses: ['partial', 'conflict', 'canceled'], label: '其他' }
]

const directJobBuckets = computed(() => {
  const counts = {}
  for (const job of directJobs.value) {
    const def = DIRECT_JOB_BUCKET_DEFS.find((d) => d.statuses.includes(job.status))
    const key = def ? def.key : 'other'
    counts[key] = (counts[key] || 0) + 1
  }
  const listed = directJobs.value.length || 1
  return DIRECT_JOB_BUCKET_DEFS.map((def) => ({
    key: def.key,
    label: def.label,
    count: counts[def.key] || 0,
    percent: Math.round(((counts[def.key] || 0) / listed) * 100)
  })).filter((bucket) => bucket.count > 0)
})
const hasActiveDirectJobs = computed(() =>
  directJobs.value.some((job) => ['queued', 'running'].includes(job.status))
)

const emptySummary = {
  documents: 0,
  enriched: 0,
  indicators: 0,
  verified: 0,
  status_counts: {}
}

const statusCounts = computed(() => summary.value.status_counts || {})
// 直连口径状态 chip：与后端 REGULATION_RUN_STATUS_ORDER 对齐
const DIRECT_STATUS_CHIPS = [
  { key: 'not_extracted', label: '未提取' },
  { key: 'queued', label: '已排队' },
  { key: 'running', label: '加工中' },
  { key: 'success', label: '加工成功' },
  { key: 'partial', label: '部分成功' },
  { key: 'failed', label: '加工失败' },
  { key: 'conflict', label: '存在冲突' },
  { key: 'canceled', label: '已取消' }
]
const statusChips = computed(() => [
  { key: '', label: '全部', count: summary.value.documents },
  ...DIRECT_STATUS_CHIPS.map((chip) => ({
    key: chip.key,
    label: chip.label,
    count: statusCounts.value[chip.key] || 0
  }))
])
const pendingCount = computed(() => summary.value.documents - summary.value.enriched)
const enrichedRatio = computed(() => {
  if (!summary.value.documents) return '0%'
  return `${Math.round((summary.value.enriched / summary.value.documents) * 100)}%`
})
const isFiltered = computed(() => Boolean(status.value || keyword.value))
const emptyDesc = computed(() => (isFiltered.value ? '当前筛选无匹配规范' : '规范文档为空'))


const selectedIdSet = computed(() => new Set(selectedFileIds.value))
const currentPageSelectedIds = computed(() =>
  items.value.filter((record) => selectedIdSet.value.has(record.file_id)).map((record) => record.file_id)
)
const currentPageAllSelected = computed(
  () => items.value.length > 0 && currentPageSelectedIds.value.length === items.value.length
)
const currentPageSelectionIndeterminate = computed(
  () => currentPageSelectedIds.value.length > 0 && !currentPageAllSelected.value
)
const activeDirectStatuses = new Set(['queued', 'running'])
const hasActiveRecordDirectJob = computed(() =>
  activeDirectStatuses.has(latestRecordJob.value?.status)
)

const clearSelection = () => {
  selectedFileIds.value = []
}

let documentRecordsById = new Map()
let listRequestId = 0

const fetchList = async () => {
  const requestId = ++listRequestId
  loading.value = true
  try {
    if (!boundKbId.value) {
      items.value = []
      summary.value = emptySummary
      return
    }
    const params = {
      kb_id: boundKbId.value,
      page: page.value,
      page_size: pageSize.value
    }
    if (keyword.value) params.keyword = keyword.value
  if (status.value) params.status = status.value
    const res = await regulationApi.listDocuments(params)
    if (requestId !== listRequestId) return
    items.value = res.items || []
    summary.value = res.summary || emptySummary
    const nextDocumentRecords = new Map(documentRecordsById)
    for (const record of items.value) nextDocumentRecords.set(record.file_id, record)
    documentRecordsById = nextDocumentRecords
  } catch (e) {
    if (requestId !== listRequestId) return
    message.error('加载规范文档失败: ' + (e.message || '未知错误'))
  } finally {
    if (requestId === listRequestId) {
      loading.value = false
      loaded.value = true
    }
  }
}

const setStatus = (value) => {
  if (status.value === value) return
  status.value = value
  page.value = 1
  clearSelection()
  fetchList()
}

const clearFilters = () => {
  keyword.value = ''
  status.value = ''
  page.value = 1
  clearSelection()
  fetchList()
}

const onSearch = () => {
  page.value = 1
  clearSelection()
  fetchList()
}

const onKeywordInput = (e) => {
  if (!e.target.value) clearFilters()
}

const onPageChange = (value, size) => {
  if (size !== pageSize.value) {
    page.value = 1
    pageSize.value = size
    clearSelection()
  } else {
    page.value = value
  }
  fetchList()
}

const onSizeChange = (value) => {
  page.value = 1
  pageSize.value = value
  clearSelection()
  fetchList()
}

const formatTime = (value) => {
  if (!value) return '—'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

// 同日任务只显示时钟，跨日回退完整时间，保持任务行紧凑
const formatClock = (value) => {
  if (!value) return '—'
  const date = new Date(value)
  const now = new Date()
  const sameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate()
  return sameDay ? date.toLocaleTimeString('zh-CN', { hour12: false }) : formatTime(value)
}

// 已结束任务的耗时徽标；开始或结束缺失时不展示
const jobDurationLabel = (job) => {
  if (!job.started_at || !job.finished_at) return ''
  const seconds = Math.round((new Date(job.finished_at) - new Date(job.started_at)) / 1000)
  if (!Number.isFinite(seconds) || seconds < 0) return ''
  if (seconds < 60) return `${seconds}s`
  return `${Math.floor(seconds / 60)}m${seconds % 60}s`
}

// 运行中任务的已耗时文案；随 5s 轮询刷新
const jobElapsedLabel = (job) => {
  if (!job.started_at) return '等待执行'
  const seconds = Math.max(0, Math.round((Date.now() - new Date(job.started_at)) / 1000))
  if (seconds < 60) return `已运行 ${seconds}s`
  return `已运行 ${Math.floor(seconds / 60)} 分 ${seconds % 60}s`
}

const togglePageSelection = (event) => {
  const nextPageIds = event.target.checked
    ? items.value
        .filter((record) => !selectedIdSet.value.has(record.file_id))
        .map((record) => record.file_id)
    : currentPageSelectedIds.value
  if (!nextPageIds.length) return
  if (event.target.checked) {
    selectedFileIds.value = [...selectedFileIds.value, ...nextPageIds]
  } else {
    const removing = new Set(nextPageIds)
    selectedFileIds.value = selectedFileIds.value.filter((fileId) => !removing.has(fileId))
  }
}

const toggleFileSelection = (record) => {
  if (selectedIdSet.value.has(record.file_id)) {
    selectedFileIds.value = selectedFileIds.value.filter((fileId) => fileId !== record.file_id)
  } else {
    selectedFileIds.value = [...selectedFileIds.value, record.file_id]
  }
}

const stopDirectPolling = () => {
  if (directTimer) {
    clearTimeout(directTimer)
    directTimer = null
  }
}

const scheduleDirectPolling = () => {
  stopDirectPolling()
  if (!directOpen.value || !hasActiveDirectJobs.value) return
  directTimer = setTimeout(() => {
    directTimer = null
    fetchDirectJobs()
  }, 5000)
}

const fetchDirectJobs = async () => {
  if (directDisposed || !boundKbId.value || !directOpen.value) return
  const requestId = ++directRequestId
  directLoading.value = true
  try {
    const res = await regulationApi.listPdfExtractJobs({
      kb_id: boundKbId.value,
      limit: 50
    })
    if (requestId !== directRequestId) return
    directJobs.value = res.items || []
    directTotal.value = Number.isInteger(res.total) ? res.total : directJobs.value.length
    directLoaded.value = true
    directError.value = ''
  } catch (e) {
    if (requestId !== directRequestId) return
    directError.value = e.message || '加载原文直连抽取任务失败'
  } finally {
    if (!directDisposed && requestId === directRequestId) {
      directLoading.value = false
      scheduleDirectPolling()
    }
  }
}

const openDirectJobs = () => {
  directOpen.value = true
  directJobs.value = []
  directLoaded.value = false
  directError.value = ''
  fetchDirectJobs()
}

const closeDirectJobs = () => {
  directOpen.value = false
  directRequestId += 1
  directLoading.value = false
  stopDirectPolling()
}

const refreshDirectJobs = () => fetchDirectJobs()

const createDirectJobs = async (fileIds) => {
  if (!fileIds.length || directCreating.value) return
  const records = fileIds.map((fileId) => documentRecordsById.get(fileId)).filter(Boolean)
  const docCodes = {}
  for (const record of records) {
    const docCode = record.doc_codes?.[0] || record.suggested_doc_code
    if (docCode) docCodes[record.file_id] = docCode
  }

  directCreating.value = true
  try {
    // 不传 engine_id：由后端读取「系统设置 - OCR 配置」的默认 OCR 解析引擎
    await regulationApi.createPdfExtractJobs({
      file_ids: [...fileIds],
      doc_codes: docCodes,
      max_pages: 4
    })
    message.success('原文直连抽取任务已提交，可在「任务记录」中查看进度')
    clearSelection()
    await fetchList()
  } catch (e) {
    message.error(e.message || '创建原文直连抽取任务失败')
  } finally {
    directCreating.value = false
  }
}

// 确认框内的任务范围；行内按钮只带单份，不改动用户已勾选集合
const directConfirmOpen = ref(false)
const directConfirmIds = ref([])
const directConfirmRecords = computed(() =>
  directConfirmIds.value.map((fileId) => documentRecordsById.get(fileId)).filter(Boolean)
)
const directConfirmDocCode = (record) =>
  record.doc_codes?.[0] || record.suggested_doc_code || '待补充'

// 全部为已抽取过的文档时提示「重新抽取」，否则按首次抽取表述
const directConfirmTitle = computed(() => {
  const records = directConfirmRecords.value
  const re = records.filter(hasDirectExtracted)
  return re.length && re.length === records.length ? '确认重新抽取' : '确认原文直连抽取'
})

const openDirectConfirm = (ids) => {
  const scope = ids || [...selectedFileIds.value]
  if (!scope.length) return
  const missing = scope
    .map((fileId) => documentRecordsById.get(fileId))
    .filter((record) => record && !record.doc_codes?.[0] && !record.suggested_doc_code)
    .map((record) => record.filename || record.file_id)
  if (missing.length) {
    message.error(`以下文件缺少标准号，请先补充：${missing.join('、')}`)
    return
  }
  directConfirmIds.value = scope
  directConfirmOpen.value = true
}

const closeDirectConfirm = () => {
  directConfirmOpen.value = false
}

const confirmDirectExtraction = async () => {
  directConfirmOpen.value = false
  await createDirectJobs([...directConfirmIds.value])
}

// 部分成功/失败任务的失败页重试：新任务只处理源任务 failed_pages
const jobFailedPages = (job) =>
  Array.isArray(job.result?.failed_pages) ? job.result.failed_pages : []

const retryFailedPages = async (job) => {
  const pages = jobFailedPages(job)
  if (!pages.length || retryingFailedPages.value) return
  retryingFailedPages.value = true
  try {
    await regulationApi.retryPdfExtractFailedPages(job.job_id)
    message.success('失败页重试任务已创建，可在本列表查看进度')
    await fetchDirectJobs()
  } catch (e) {
    message.error(e.message || '失败页重试创建失败')
  } finally {
    retryingFailedPages.value = false
  }
}

const copyJobTaskId = async (job) => {
  try {
    await copyTextToClipboard(job.task_id || job.job_id)
    message.success('任务 ID 已复制')
  } catch (e) {
    message.error(e?.message || '复制任务 ID 失败')
  }
}

// 失败任务重试：按原文件与标准号重提直连任务
const retryDirectJob = async (job) => {
  if (!job.file_id || !job.doc_code) {
    message.error('该任务缺少文件或标准号信息，无法重试')
    return
  }
  if (directCreating.value) return
  directCreating.value = true
  try {
    // 重跑沿用原任务引擎；原任务缺失引擎时交给后端默认，不再回退硬编码值
    await regulationApi.createPdfExtractJobs({
      file_ids: [job.file_id],
      doc_codes: { [job.file_id]: job.doc_code },
      engine_id: job.engine_id || undefined,
      max_pages: 4
    })
    message.success('重试任务已提交，可在本列表查看进度')
    await fetchDirectJobs()
  } catch (e) {
    message.error(e.message || '重试任务提交失败')
  } finally {
    directCreating.value = false
  }
}

const cancelDirectJob = async (job) => {
  if (cancelingDirectIds.has(job.job_id)) return
  cancelingDirectIds.add(job.job_id)
  try {
    await regulationApi.cancelPdfExtractJob(job.job_id)
    message.success('取消请求已提交')
    await fetchDirectJobs()
  } catch (e) {
    directError.value = e.message || '取消原文直连抽取任务失败'
  } finally {
    cancelingDirectIds.delete(job.job_id)
  }
}

const openDirectDetail = async (job) => {
  directDetailOpen.value = true
  directDetailLoading.value = true
  directDetail.value = null
  try {
    directDetail.value = await regulationApi.getPdfExtractJob(job.job_id)
  } catch (e) {
    message.error(e.message || '加载原文直连抽取结果失败')
    directDetailOpen.value = false
  } finally {
    directDetailLoading.value = false
  }
}

const sanitizedTableHtml = (html) =>
  DOMPurify.sanitize(html || '', {
    FORBID_TAGS: ['script', 'iframe', 'object', 'embed', 'form', 'input', 'textarea'],
    FORBID_ATTR: ['srcdoc', 'onerror', 'onload'],
    ADD_ATTR: ['colspan', 'rowspan']
  })

watch(directOpen, (open) => {
  if (!open) stopDirectPolling()
})

// 绑定 KB 异步就绪后补拉：修复「打开抽屉早于绑定解析」时任务列表静默空白
watch(boundKbId, (kbId) => {
  if (kbId && directOpen.value && !directLoaded.value) fetchDirectJobs()
})

onBeforeUnmount(() => {
  directDisposed = true
  directRequestId += 1
  stopDirectPolling()
})

const pdfUrl = ref('')
const pdfLoading = ref(false)
const pdfError = ref('')

const stopRecordDirectPolling = () => {
  if (detailDirectTimer) {
    clearTimeout(detailDirectTimer)
    detailDirectTimer = null
  }
}

const scheduleRecordDirectPolling = () => {
  stopRecordDirectPolling()
  if (!detailOpen.value || !hasActiveRecordDirectJob.value) return
  detailDirectTimer = setTimeout(() => {
    detailDirectTimer = null
    const file = detail.value?.file
    if (file) loadRecordDirect(file)
  }, 3000)
}

const loadRecordDirect = async (record) => {
  if (!record?.file_id || !detailOpen.value) return
  const requestId = ++detailDirectRequestId
  detailDirectLoading.value = !directDetailForRecord.value
  detailDirectError.value = ''
  try {
    const listed = await regulationApi.listPdfExtractJobs({
      kb_id: record.kb_id,
      file_id: record.file_id,
      limit: 20 // 运行历史只回看最近 20 次，避免长历史任务拖慢详情弹窗轮询
    })
    const job = listed.items?.[0] || null
    if (requestId !== detailDirectRequestId || !detailOpen.value) return
    recordJobHistory.value = listed.items || []
    latestRecordJob.value = job
    directDetailForRecord.value = job
      ? await regulationApi.getPdfExtractJob(job.job_id)
      : null
    if (requestId !== detailDirectRequestId || !detailOpen.value) return
    scheduleRecordDirectPolling()
  } catch (e) {
    if (requestId !== detailDirectRequestId || !detailOpen.value) return
    detailDirectError.value = e.message || '加载原文直连抽取结果失败'
  } finally {
    if (requestId === detailDirectRequestId) detailDirectLoading.value = false
  }
}

// 导出该文档最新一次成功抽取的结构化产物(JSON)
const exportStructuredResult = () => {
  const detail = directDetailForRecord.value
  if (!detail) return
  const payload = {
    doc_code: detail.doc_code,
    doc_name: detail.doc_name,
    engine_id: detail.engine_id,
    exported_at: new Date().toISOString(),
    candidate_pages: detail.candidate_pages || [],
    tables: (detail.tables || []).map((t) => ({
      unit_no: t.unit_no,
      title: t.title,
      table_role: t.table_role,
      page_numbers: t.page_numbers,
      row_count: t.row_count,
      confidence: t.confidence,
      table_html: t.corrected_html || t.table_html
    })),
    indicators: detail.indicators || [],
    clauses: detail.clauses || []
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  // doc_code 可能带 GB/T 形式的斜杠，替换文件系统保留字符保证文件名可用
  const safeName = String(detail.doc_code || detail.file_id || 'unknown').replace(/[\\/:*?"<>|]+/g, '-')
  link.download = `structured-result-${safeName}.json`
  link.click()
  URL.revokeObjectURL(url)
}

// 进入标准限值库：带 doc_code 深链,治理页按关键字定位
const goStandardLimits = (docCode) => {
  router.push({
    path: '/domain-factory/general/standard-governance',
    query: docCode ? { doc_code: docCode } : {}
  })
}

const closeDetail = () => {
  detailOpen.value = false
  detailDirectRequestId += 1
  stopRecordDirectPolling()
  directDetailForRecord.value = null
  latestRecordJob.value = null
  recordJobHistory.value = []
  detailDirectLoading.value = false
  detailDirectError.value = ''
  if (pdfUrl.value) {
    URL.revokeObjectURL(pdfUrl.value)
    pdfUrl.value = ''
  }
}

const loadPdfPreview = async () => {
  pdfUrl.value = ''
  pdfError.value = ''
  const file = detail.value?.file
  if (!file || file.file_type !== 'pdf') return
  pdfLoading.value = true
  try {
    const res = await regulationApi.getPdfResponse(file.kb_id, file.file_id)
    const blob = await res.blob()
    if (blob.type && !blob.type.includes('pdf')) throw new Error('响应不是 PDF')
    pdfUrl.value = URL.createObjectURL(blob)
  } catch (e) {
    pdfError.value = e?.message || '原文加载失败'
  } finally {
    pdfLoading.value = false
  }
}

const openDetail = async (record) => {
  detailOpen.value = true
  detailLoading.value = true
  detail.value = null
  detailTab.value = 'tables'
  tableEditingId.value = null
  detailRecord.value = record
  directDetailForRecord.value = null
  latestRecordJob.value = null
  recordJobHistory.value = []
  detailDirectError.value = ''
  const directTask = loadRecordDirect(record)
  try {
    detail.value = await regulationApi.getDocumentDetail(record.kb_id, record.file_id)
    await loadPdfPreview()
    await directTask
  } catch (e) {
    message.error('加载加工详情失败: ' + (e.message || '未知错误'))
  } finally {
    detailLoading.value = false
  }
}

const tableEditHtml = () => tableEditHtmlStr.value

const renderEditorTable = () => {
  const ed = tableEditor.value
  if (!ed) return
  tableEditHtmlStr.value =
    '<table>' +
    ed.rows
      .map(
        (cells, r) =>
          '<tr>' +
          cells
            .map((c, ci) => {
              const span =
                (c.rowspan > 1 ? ` rowspan="${c.rowspan}"` : '') +
                (c.colspan > 1 ? ` colspan="${c.colspan}"` : '')
              return `<td${span} contenteditable="true" data-r="${r}" data-ci="${ci}">${c.html || ''}</td>`
            })
            .join('') +
          '</tr>'
      )
      .join('') +
    '</table>'
}

// 结构操作前把 DOM 内最新文字刷回模型,保证文字与结构一致保存
const syncEditorTexts = () => {
  const wrapper = document.querySelector('.direct-table-html.table-editing')
  const ed = tableEditor.value
  if (!wrapper || !ed) return
  const domRows = Array.from(wrapper.querySelectorAll('table tr')).map((tr) =>
    Array.from(tr.querySelectorAll('td,th')).map((td) => td.innerHTML)
  )
  ed.syncTexts(domRows)
}

const tableOp = (name) => {
  const ed = tableEditor.value
  if (!ed) return
  syncEditorTexts()
  const { r, ci } = ed.selection
  const fn = ed[name]
  if (typeof fn !== 'function') return
  if (fn.call(ed, r, ci)) renderEditorTable()
}

const tableUndo = () => {
  const ed = tableEditor.value
  if (!ed) return
  syncEditorTexts()
  if (ed.undo()) renderEditorTable()
}

const onTableEditClick = (e) => {
  const td = e.target.closest('td[contenteditable], th[contenteditable]')
  const ed = tableEditor.value
  if (!td || !ed) return
  const r = td.getAttribute('data-r')
  const ci = td.getAttribute('data-ci')
  if (r != null && ci != null) ed.select(Number(r), Number(ci))
}

// Enter 软换行;Ctrl/Cmd+Z 撤销结构操作
const onTableEditKeydown = (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
    e.preventDefault()
    tableUndo()
    return
  }
  if (e.key === 'Enter') {
    e.preventDefault()
    document.execCommand('insertLineBreak')
  }
}

const startTableEdit = (table) => {
  tableEditor.value = createTableEditor(sanitizedTableHtml(table.corrected_html || table.table_html))
  renderEditorTable()
  tableEditingId.value = table.id
}

const cancelTableEdit = () => {
  tableEditingId.value = null
  tableEditor.value = null
}

// Enter 软换行由 onTableEditKeydown 处理( preventDefault + insertLineBreak )
const reloadRecordDetail = async () => {
  if (detailRecord.value) await loadRecordDirect(detailRecord.value)
}

const saveTableCorrection = async (table) => {
  const ed = tableEditor.value
  if (!ed) return
  syncEditorTexts()
  tableEditSaving.value = true
  try {
    await regulationApi.savePdfExtractTableCorrection(table.id, {
      kb_id: boundKbId.value,
      corrected_html: toTableHtml(ed.rows)
    })
    message.success('表格修正已保存')
    tableEditingId.value = null
    tableEditor.value = null
    await reloadRecordDetail()
  } catch (e) {
    message.error('保存表格修正失败: ' + (e.message || '未知错误'))
  } finally {
    tableEditSaving.value = false
  }
}

const reparseTableIndicators = async (table) => {
  reparseLoadingId.value = table.id
  try {
    const result = await regulationApi.reparsePdfExtractTableIndicators(table.id)
    message.success(
      `重新解析出 ${result.parsed} 条候选指标(替换 ${result.replaced} 条旧候选)`
    )
    await reloadRecordDetail()
  } catch (e) {
    message.error('重新解析指标失败: ' + (e.message || '未知错误'))
  } finally {
    reparseLoadingId.value = null
  }
}

const resetTableCorrection = async (table) => {
  tableEditSaving.value = true
  try {
    await regulationApi.savePdfExtractTableCorrection(table.id, {
      kb_id: boundKbId.value,
      corrected_html: null
    })
    message.success('已恢复 OCR 原文')
    const ids = new Set(tableOriginalViewIds.value)
    ids.delete(table.id)
    tableOriginalViewIds.value = ids
    await reloadRecordDetail()
  } catch (e) {
    message.error('恢复原文失败: ' + (e.message || '未知错误'))
  } finally {
    tableEditSaving.value = false
  }
}

const toggleOriginalView = (tableId) => {
  const ids = new Set(tableOriginalViewIds.value)
  if (ids.has(tableId)) ids.delete(tableId)
  else ids.add(tableId)
  tableOriginalViewIds.value = ids
}


const recordDirectMetrics = computed(() => ({
  pages: directDetailForRecord.value?.candidate_pages?.length || 0,
  tables: directDetailForRecord.value?.tables?.length || 0,
  indicators: directDetailForRecord.value?.indicators?.length || 0,
  clauses: directDetailForRecord.value?.clauses?.length || 0
}))

const actionDisabled = (record) =>
  ['queued', 'running'].includes(record.run_status) || !record.suggested_doc_code

// 是否已有抽取记录：最近一次运行已启动过即视为抽取过，按钮转「重新抽取」
const hasDirectExtracted = (record) =>
  Boolean(record.last_run_started_at || record.last_run_finished_at)

const actionTitle = (record) => {
  if (['queued', 'running'].includes(record.run_status)) return '当前运行尚未结束'
  if (!record.suggested_doc_code) return '请先补充标准号'
  return hasDirectExtracted(record) ? '重新从原文 PDF 抽取候选证据' : '从原文 PDF 抽取候选证据'
}

// 有候选指标才可核验；跳转标准限值治理并按 doc_code 定位
const canVerify = (record) => (record.metrics?.indicators || 0) > 0
const verifyTitle = (record) =>
  canVerify(record) ? '前往标准限值治理，核验该文档的候选指标' : '暂无候选指标'

const goVerify = (record) => {
  const docCode = record.doc_codes?.[0] || record.suggested_doc_code
  router.push({
    path: '/domain-factory/general/standard-governance',
    query: docCode ? { doc_code: docCode } : {}
  })
}

const goQualityReport = () => {
  router.push({
    path: '/domain-factory/general/quality-report',
    query: boundKbId.value ? { kb_id: boundKbId.value } : {}
  })
}

const loadKbs = async () => {
  const { databaseApi } = await import('@/apis/knowledge_api')
  const res = await databaseApi.getDatabases()
  kbList.value = (res.knowledge_bases || [])
    .filter((db) => db.kb_type === 'milvus' || db.type === 'milvus')
    .map((db) => ({ value: db.kb_id, label: `${db.name}（${db.kb_id}）` }))
}

const openSettings = async () => {
  bindingForm.value = { kb_id: boundKbId.value }
  settingOpen.value = true
  try {
    await loadKbs()
  } catch (e) {
    message.error('加载知识库失败: ' + (e.message || '未知错误'))
  }
}

const closeSettings = () => {
  settingOpen.value = false
}

const saveBinding = async () => {
  savingBinding.value = true
  try {
    const res = await regulationApi.bindKnowledgeBase(bindingForm.value.kb_id)
    boundKbId.value = res.kb_id
    listRequestId += 1
    selectedFileIds.value = []
    documentRecordsById = new Map()
    message.success('标准规范库绑定已保存')
    closeSettings()
    page.value = 1
    await fetchList()
  } catch (e) {
    message.error('绑定失败: ' + (e.message || e))
  } finally {
    savingBinding.value = false
  }
}

onMounted(async () => {
  try {
    const binding = await regulationApi.getBinding()
    boundKbId.value = binding.kb_id || ''
  } catch (e) {
    message.error('加载规范库绑定失败: ' + (e.message || '未知错误'))
  }
  await fetchList()
})
</script>

<template>
  <div class="ewp regulation-library">
    <div class="page-head">
      <div class="ph-icon"><ShieldCheck :size="18" /></div>
      <div>
        <h2>规范库加工</h2>
        <div class="ph-sub">
          标准规范库 KB：{{ boundKbId || '未绑定' }} · {{ summary.documents }} 份已索引规范的条款 / 限值结构化
        </div>
      </div>
      <div class="ph-actions">
        <span v-if="pendingCount" class="pill pill-orange">
          <span class="dot dot-warn"></span>{{ pendingCount }} 份待抽取
        </span>
        <button class="btn btn-sec btn-sm" :disabled="loading" @click="fetchList">
          <RefreshCw :size="14" />{{ loading ? '刷新中…' : '刷新' }}
        </button>
        <button class="btn btn-sec btn-sm" @click="openDirectJobs">任务记录</button>
        <button class="btn btn-sec btn-sm" @click="goQualityReport">质量报告</button>
        <button class="btn btn-pri btn-sm" @click="openSettings">绑定设置</button>
      </div>
    </div>

    <div v-if="loading && !loaded" class="regulation-skeleton" aria-hidden="true">
      <div class="metric-strip">
        <div v-for="i in 4" :key="i" class="metric-cell">
          <span class="sk sk-line w-25"></span>
          <span class="sk sk-line value w-10"></span>
        </div>
      </div>
      <div class="card">
        <div class="toolbar">
          <span v-for="i in 4" :key="i" class="sk sk-chip"></span>
          <span style="flex: 1"></span>
          <span class="sk sk-inp"></span>
        </div>
        <div v-for="i in 10" :key="i" class="sk-tbl-row" :class="{ hd: i === 1 }">
          <span
            v-for="j in 8"
            :key="j"
            class="sk sk-line"
            :class="['w-40', 'w-10', 'w-10', 'w-10', 'w-10', 'w-10', 'w-10', 'w-10'][j - 1]"
          ></span>
        </div>
      </div>
    </div>

    <div v-else-if="!boundKbId" class="card binding-warning">
      <div class="empty-state">
        <a-empty description="当前部署尚未绑定标准规范库">
          <button class="btn btn-pri btn-sm" @click="openSettings">立即绑定</button>
        </a-empty>
      </div>
    </div>

    <template v-else-if="items.length || isFiltered">
      <div class="metric-strip">
        <div class="metric-cell">
          <span class="metric-label">规范文档</span>
          <span class="metric-value">{{ summary.documents }}<small>份</small></span>
        </div>
        <div class="metric-cell">
          <span class="metric-label"><span class="dot dot-ok"></span>已抽取</span>
          <span class="metric-value">{{ summary.enriched }}<small>{{ enrichedRatio }}</small></span>
        </div>
        <div class="metric-cell" :class="{ warn: pendingCount > 0 }">
          <span class="metric-label"><span class="dot dot-warn"></span>待抽取</span>
          <span class="metric-value">{{ pendingCount }}</span>
        </div>
        <div class="metric-cell accent">
          <span class="metric-label">候选指标</span>
          <span class="metric-value">{{ summary.indicators }}</span>
        </div>
      </div>

      <div class="card">
        <div class="toolbar">
          <button
            v-for="chip in statusChips"
            :key="chip.key"
            class="stage-chip"
  :class="{ on: status === chip.key }"
            @click="setStatus(chip.key)"
          >
            {{ chip.label }} <span class="cnt">{{ chip.count }}</span>
          </button>
          <span style="flex: 1"></span>

          <input
            v-model="keyword"
            class="inp"
            style="width: 240px"
            placeholder="搜索文件名 / 标准号…"
            @change="onKeywordInput"
            @keyup.enter="onSearch"
          />
        </div>

  <div v-if="items.length || isFiltered" class="batch-bar">
    <span class="selection-summary">已选 <b>{{ selectedFileIds.length }}</b> 份规范</span>
    <button
      class="btn btn-pri btn-sm"
      :disabled="!selectedFileIds.length || directCreating"
      @click="openDirectConfirm()"
    >
      {{ directCreating ? '创建中…' : '批量原文提取' }}
    </button>
  </div>

        <div v-if="items.length" class="tbl-scroll">
          <table class="tbl regulation-tbl" :style="loading ? 'opacity: .55' : ''">
            <thead>
              <tr>
                <th class="selection-cell">
                  <input
                    type="checkbox"
                    class="row-check"
                    :checked="currentPageAllSelected"
                    :indeterminate="currentPageSelectionIndeterminate"
                    aria-label="选择当前页"
                    @change="togglePageSelection"
                  />
                </th>
                <th>规范文档</th>
                <th style="width: 64px" class="r">候选页</th>
                <th style="width: 72px" class="r">表格候选</th>
                <th style="width: 72px" class="r">指标候选</th>
                <th style="width: 72px" class="r">条款候选</th>
                <th style="width: 112px">
                  <a-tooltip placement="topLeft">
                    <template #title>
                      <div>最新一次成功抽取的候选指标审核态：待核验 / 已发布 / 已丢弃</div>
                      <div>如 3 / 1 / 1 = 待核验 3、已发布 1、已丢弃 1；全 0 表示尚未抽取或未抽到指标</div>
                    </template>
                    <span class="th-help">候选审核 <CircleHelp :size="12" /></span>
                  </a-tooltip>
                </th>
                <th style="width: 150px">最近提取</th>
                <th style="width: 180px">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="record in items"
                :key="record.file_id"
              >
                <td class="selection-cell">
                  <input
                    type="checkbox"
                    class="row-check"
                    :checked="selectedIdSet.has(record.file_id)"
                    :aria-label="`选择 ${record.filename}`"
                    @change="toggleFileSelection(record)"
                  />
                </td>
                <td>
                  <div class="doc-cell">
                    <span class="doc-name" :title="record.filename">{{ record.filename }}</span>
                    <div class="doc-meta">
                      <span v-if="record.doc_codes.length" class="pill pill-ok pill-sm mono">
                        {{ record.doc_codes[0] }}
                      </span>
                      <span v-else-if="record.suggested_doc_code" class="pill pill-main pill-sm mono">
                        {{ record.suggested_doc_code }}
                      </span>
                      <span v-else class="pill pill-err pill-sm">待补充</span>
                      <span class="pill pill-sm" :class="`pill-${regulationStatusClass(record.run_status)}`">
                        {{ regulationStatusLabel(record.run_status, '未提取') }}
                      </span>
                      <span class="file-id mono">{{ record.file_id }}</span>
                    </div>
                  </div>
                </td>
                <td class="r val">{{ record.metrics.pages }}</td>
                <td class="r val">{{ record.metrics.tables }}</td>
                <td class="r val">{{ record.metrics.indicators }}</td>
                <td class="r val">{{ record.metrics.clauses }}</td>
                <td>
                  <span class="layer-text mono" title="待核验 / 已发布 / 已丢弃">
                    {{ record.indicator_review.candidate }} / {{ record.indicator_review.published }} / {{ record.indicator_review.discarded }}
                  </span>
                </td>
                <td>
                  <div class="run-cell">
                    <span class="run-time">{{ formatTime(record.last_run_finished_at || record.last_run_started_at) }}</span>
                  </div>
                </td>
                <td>
                  <div class="action-row">
                    <button class="btn btn-sec btn-sm" @click="openDetail(record)">详情</button>
                    <a-tooltip :title="verifyTitle(record)">
                      <button
                        class="btn btn-sec btn-sm"
                        :disabled="!canVerify(record)"
                        @click="goVerify(record)"
                      >
                        核验
                      </button>
                    </a-tooltip>
                  <a-tooltip :title="actionTitle(record)">
                    <button
                      class="btn btn-sec btn-sm"
                      :disabled="actionDisabled(record)"
                      @click="openDirectConfirm([record.file_id])"
                    >
                      {{ hasDirectExtracted(record) ? '重抽' : '抽取' }}
                    </button>
                  </a-tooltip>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-else class="empty-state">
          <a-empty :description="emptyDesc">
            <button v-if="isFiltered" class="btn btn-sec btn-sm" @click="clearFilters">清除筛选</button>
          </a-empty>
        </div>

        <div v-if="items.length" class="tbl-foot">
          <span>
            展示第 {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, summary.documents) }} 份
          </span>
          <span style="margin-left: auto"></span>
          <a-pagination
            v-model:current="page"
            v-model:page-size="pageSize"
            :total="summary.documents"
            :page-size-options="['10', '20', '30', '50']"
            show-size-changer
            size="small"
            @change="onPageChange"
            @showSizeChange="onSizeChange"
          />
        </div>
      </div>
    </template>

    <div v-else class="card">
      <div class="empty-state">
        <a-empty
          :description="boundKbId ? '当前规范库暂无文档' : '当前部署尚未绑定标准规范库'"
        >
          <button class="btn btn-pri btn-sm" @click="openSettings">绑定设置</button>
        </a-empty>
      </div>
    </div>

    <div class="note-bar">
      <Info :size="14" />
      <span>
        原文 PDF 直连抽取产物只进入候选层；专家行与已核验行可支撑限值结论，未核验行仍须标注「需人工对照」。
      </span>
    </div>

    <a-drawer
      :open="directOpen"
      title="原文直连抽取任务"
      width="960"
      class="regulation-direct-drawer"
      @close="closeDirectJobs"
    >
      <div class="jobs-panel ewp">
        <div class="jobs-head">
          <span class="jobs-total"><b>{{ directTotal }}</b>个任务</span>
          <span class="jobs-ratio">
            <i
              v-for="bucket in directJobBuckets"
              :key="bucket.key"
              :class="`ratio-${bucket.key}`"
              :style="{ width: `${bucket.percent}%` }"
            ></i>
          </span>
          <span v-for="bucket in directJobBuckets" :key="bucket.key" class="jobs-legend">
            <i :class="`ratio-${bucket.key}`"></i>{{ bucket.label }} {{ bucket.count }}
          </span>
          <button class="btn btn-sec btn-sm" style="margin-left: auto" :disabled="directLoading" @click="refreshDirectJobs">
            <RefreshCw :size="14" />
            刷新
          </button>
        </div>

        <a-alert v-if="directError && directLoaded" type="error" show-icon :message="directError" class="jobs-alert" />
        <div v-if="directLoading && !directLoaded" class="jobs-state">
          <a-spin />
          <span>正在加载原文直连抽取任务…</span>
        </div>
        <a-empty v-else-if="directLoaded && !directJobs.length" description="暂无原文直连抽取任务" class="jobs-state" />
        <div v-else class="job-cards">
          <div
            v-for="job in directJobs"
            :key="job.job_id"
            class="job-card"
            :class="`is-${regulationStatusClass(job.status)}`"
          >
            <div class="job-top">
              <span class="pill pill-sm" :class="`pill-${regulationStatusClass(job.status)}`">
                {{ regulationStatusLabel(job.status) }}
              </span>
              <span class="job-code mono">{{ job.doc_code }}</span>
              <span class="job-name" :title="job.doc_name">{{ job.doc_name }}</span>
              <span class="job-meta">
                <span class="job-engine mono">{{ job.engine_id }}</span>
                <span class="job-file mono" :title="job.file_id">{{ job.file_id }}</span>
              </span>
            </div>

            <div v-if="job.status === 'running'" class="job-run-band">
              <span class="job-run-bar"><i :style="{ width: `${job.progress ?? 0}%` }"></i></span>
              <span class="job-run-pct mono">{{ job.progress ?? 0 }}%</span>
              <span class="job-run-elapsed">{{ jobElapsedLabel(job) }}</span>
            </div>

            <div v-if="job.error_message" class="job-errmsg">{{ job.error_message }}</div>

            <div class="job-foot">
              <span class="job-yield">
                <span><b>{{ job.total_pages ?? '—' }}</b><small>页</small></span>
                <span><b>{{ job.total_tables ?? '—' }}</b><small>表</small></span>
                <span><b>{{ job.total_clauses ?? '—' }}</b><small>条款</small></span>
              </span>
              <span class="job-when mono">
                <template v-if="job.started_at">
                  {{ formatClock(job.started_at) }}
                  <template v-if="job.finished_at">→ {{ formatClock(job.finished_at) }}</template>
                </template>
                <template v-else>未开始</template>
              </span>
              <span v-if="jobDurationLabel(job)" class="job-dur mono">{{ jobDurationLabel(job) }}</span>
              <span class="job-foot-acts">
                <button class="btn btn-txt btn-sm" @click="copyJobTaskId(job)">复制 ID</button>
                <button
                  v-if="['partial', 'failed'].includes(job.status) && jobFailedPages(job).length"
                  class="btn btn-txt btn-sm"
                  @click="retryFailedPages(job)"
                >
                  重试失败页
                </button>
                <button
                  v-if="job.status === 'failed'"
                  class="btn btn-txt btn-sm"
                  :disabled="directCreating"
                  @click="retryDirectJob(job)"
                >
                  重试
                </button>
                <button class="btn btn-sec btn-sm" @click="openDirectDetail(job)">查看</button>
                <button
                  v-if="['queued', 'running'].includes(job.status)"
                  class="btn btn-txt btn-sm"
                  :disabled="cancelingDirectIds.has(job.job_id)"
                  @click="cancelDirectJob(job)"
                >
                  {{ cancelingDirectIds.has(job.job_id) ? '取消中…' : '取消' }}
                </button>
              </span>
            </div>
          </div>
        </div>
      </div>
    </a-drawer>

    <a-modal
      :open="directConfirmOpen"
      :title="directConfirmTitle"
      width="560px"
      :confirm-loading="directCreating"
      ok-text="开始抽取"
      cancel-text="取消"
      @ok="confirmDirectExtraction"
      @cancel="closeDirectConfirm"
    >
      <div class="direct-confirm">
        <p class="direct-confirm-scope">
          将对 <b>{{ directConfirmRecords.length }}</b> 份规范执行文件解析与数据抽取：
        </p>
        <div class="direct-confirm-list">
          <div v-for="record in directConfirmRecords" :key="record.file_id" class="direct-confirm-item">
            <span class="job-code mono">{{ directConfirmDocCode(record) }}</span>
            <span class="direct-confirm-name" :title="record.filename">{{ record.filename }}</span>
          </div>
        </div>
        <div class="direct-confirm-warn">
          <Info :size="14" />
          <span>
            将从原文 PDF 解析候选页、表格与条款，产物仅进入候选层，专家权威与已核验行不受影响。
            任务提交后可在「任务记录」中查看进度或取消。
          </span>
        </div>
      </div>
    </a-modal>

    <a-modal
      :open="directDetailOpen"
      :title="`原文直连抽取结果 · ${directDetail?.doc_code || ''}`"
      width="1280px"
      centered
      wrap-class-name="regulation-direct-result-modal"
      :footer="null"
      @cancel="directDetailOpen = false"
    >
      <a-spin :spinning="directDetailLoading">
        <div v-if="directDetail" class="direct-detail">
          <div class="detail-metrics">
            <div><small>状态</small><b>{{ regulationStatusLabel(directDetail.status) }}</b></div>
            <div><small>引擎</small><b class="mono">{{ directDetail.engine_id }}</b></div>
            <div><small>候选页</small><b>{{ directDetail.candidate_pages?.length || 0 }}</b></div>
            <div><small>表格候选</small><b>{{ directDetail.tables?.length || 0 }}</b></div>
            <div><small>条款候选</small><b>{{ directDetail.clauses?.length || 0 }}</b></div>
            <div><small>进度</small><b>{{ directDetail.progress ?? 0 }}%</b></div>
          </div>

          <a-alert
            v-if="directDetail.error_message"
            type="error"
            show-icon
            :message="directDetail.error_message"
            class="direct-alert"
          />

          <div class="direct-section">
            <h3>表格候选</h3>
            <div v-for="(table, index) in directDetail.tables" :key="table.id || index" class="direct-table">
              <div class="direct-table-head">
                <b>{{ table.unit_no }} {{ table.title }}</b>
                <span class="pill pill-sm" :class="`pill-${regulationTableRoleClass(table.table_role)}`">
                  {{ regulationTableRoleLabel(table.table_role) }}
                </span>
                <span class="hd-sub">
                  页 {{ table.page_numbers?.join('、') }} · {{ table.row_count }} 行
                </span>
              </div>
              <div class="direct-table-html" v-html="sanitizedTableHtml(table.corrected_html || table.table_html)"></div>
            </div>
            <div v-if="!directDetail.tables?.length" class="group-empty">本任务候选页未识别出表格。</div>
          </div>

          <div class="direct-section">
            <h3>条款候选</h3>
            <div v-for="clause in directDetail.clauses" :key="clause.id" class="direct-clause">
              <div class="direct-clause-head">
                <b class="mono">{{ clause.clause_no }}</b>
                <span>{{ clause.title }}</span>
                <span class="hd-sub">页 {{ clause.page_number }} · 规范性词 {{ clause.requirement_hits }}</span>
              </div>
              <p>{{ clause.content }}</p>
            </div>
            <div v-if="!directDetail.clauses?.length" class="group-empty">本任务候选页未识别出条款要求。</div>
          </div>
        </div>
      </a-spin>
    </a-modal>

    <a-modal
      :open="detailOpen"
      :title="detail?.file?.filename || '加工详情'"
      width="1560px"
      centered
      wrap-class-name="regulation-detail-modal"
      :footer="null"
      @cancel="closeDetail"
    >
      <a-spin :spinning="detailLoading">
        <template v-if="detail">
          <div class="detail-body ewp">
            <div class="pdf-pane">
              <div v-if="pdfLoading" class="pdf-placeholder">加载原文中…</div>
              <div v-else-if="pdfError" class="pdf-placeholder pdf-error">{{ pdfError }}</div>
              <iframe
                v-else-if="pdfUrl"
                :src="pdfUrl"
                class="pdf-frame"
                title="原文 PDF 预览"
              ></iframe>
              <div v-else class="pdf-placeholder">本文件无 PDF 原文</div>
            </div>

            <div class="detail-main">
          <div class="meta-ident">
            <span class="name">{{ detail.doc_codes[0] || latestRecordJob?.doc_code || '未编号' }}</span>
            <span
              class="pill pill-sm"
              :class="`pill-${regulationStatusClass(latestRecordJob?.status || 'not_extracted')}`"
            >
              {{ regulationStatusLabel(latestRecordJob?.status || 'not_extracted', '未提取') }}
            </span>
            <span class="meta-ident-acts">
              <button class="btn btn-sec" :disabled="!directDetailForRecord" @click="exportStructuredResult">
                <Download :size="14" />
                导出结构化结果
              </button>
              <button
                class="btn btn-pri"
                :disabled="!detail.doc_codes.length"
                @click="goStandardLimits(detail.doc_codes[0])"
              >
                进入标准限值库
                <ArrowRight :size="14" />
              </button>
            </span>
            <span class="dim mono">
              最近提取：{{ formatTime(latestRecordJob?.started_at) }}
            </span>
          </div>

          <div class="detail-metrics">
            <div><small>状态</small><b>{{ regulationStatusLabel(latestRecordJob?.status || 'not_extracted', '未提取') }}</b></div>
            <div><small>候选页</small><b>{{ recordDirectMetrics.pages }}</b></div>
            <div><small>表格候选</small><b>{{ recordDirectMetrics.tables }}</b></div>
            <div><small>指标候选</small><b>{{ recordDirectMetrics.indicators }}</b></div>
            <div><small>条款候选</small><b>{{ recordDirectMetrics.clauses }}</b></div>
            <div><small>进度</small><b>{{ latestRecordJob?.progress ?? 0 }}%</b></div>
          </div>

          <a-alert
            v-if="detailDirectError"
            type="error"
            show-icon
            :message="detailDirectError"
            class="detail-direct-alert"
          />

          <a-tabs v-model:activeKey="detailTab">
            <a-tab-pane key="tables" tab="表格候选">
              <div class="detail-scroll detail-table-wrap">
                <div v-if="!directDetailForRecord" class="group-empty">
                  暂无原文 PDF 直连抽取结果。点击「原文提取」从原文创建候选证据。
                </div>
                <template v-else>
                  <div v-for="(table, index) in directDetailForRecord.tables" :key="table.id || index" class="direct-table">
                    <div class="direct-table-head">
                      <b>{{ table.unit_no }} {{ table.title }}</b>
                      <span class="pill pill-sm" :class="`pill-${regulationTableRoleClass(table.table_role)}`">
                        {{ regulationTableRoleLabel(table.table_role) }}
                      </span>
                      <span v-if="table.corrected_html" class="pill pill-ok pill-sm">已人工修正</span>
                      <span class="hd-sub">
                        页 {{ table.page_numbers?.join('、') || '—' }} · {{ table.row_count }} 行
                        <template v-if="table.confidence != null"> · 置信度 {{ table.confidence }}</template>
                      </span>
                    </div>
                    <div class="direct-table-actions">
                      <template v-if="tableEditingId === table.id">
                        <button class="btn btn-sec btn-sm" @click="tableOp('mergeRight')">右并</button>
                        <button class="btn btn-sec btn-sm" @click="tableOp('mergeDown')">下并</button>
                        <button class="btn btn-sec btn-sm" @click="tableOp('split')">拆分</button>
                        <button class="btn btn-sec btn-sm" @click="tableOp('insertRowBelow')">加行</button>
                        <button class="btn btn-sec btn-sm" @click="tableOp('insertColumnAfterSelected')">加列</button>
                        <button class="btn btn-sec btn-sm" @click="tableOp('deleteRow')">删行</button>
                        <button class="btn btn-sec btn-sm" @click="tableOp('deleteColumnAtSelected')">删列</button>
                        <button class="btn btn-sec btn-sm" :disabled="!tableEditor?.canUndo" @click="tableUndo">撤销</button>
                        <button class="btn btn-pri btn-sm" :disabled="tableEditSaving" @click="saveTableCorrection(table)">
                          {{ tableEditSaving ? '保存中…' : '保存修正' }}
                        </button>
                        <button class="btn btn-sec btn-sm" :disabled="tableEditSaving" @click="cancelTableEdit">取消</button>
                        <small class="hd-sub">点击选中格后用上方工具调整结构,直接点改文字,Enter 换行</small>
                      </template>
                      <template v-else>
                        <button class="btn btn-sec btn-sm" @click="startTableEdit(table)">编辑修正</button>
                        <template v-if="table.corrected_html">
                          <button class="btn btn-sec btn-sm" @click="toggleOriginalView(table.id)">
                            {{ tableOriginalViewIds.has(table.id) ? '看修正' : '看原文' }}
                          </button>
                          <button
                            v-if="table.table_role === 'limit'"
                            class="btn btn-sec btn-sm"
                            :disabled="reparseLoadingId === table.id"
                            @click="reparseTableIndicators(table)"
                          >
                            {{ reparseLoadingId === table.id ? '解析中…' : '重新解析指标' }}
                          </button>
                          <button class="btn btn-sec btn-sm" @click="resetTableCorrection(table)">恢复原文</button>
                        </template>
                      </template>
                    </div>
                    <div
                      v-if="tableEditingId === table.id"
                      class="direct-table-html table-editing"
                      @keydown="onTableEditKeydown"
                      @click.capture="onTableEditClick"
                      v-html="tableEditHtml()"
                    ></div>
                    <div
                      v-else-if="table.corrected_html && !tableOriginalViewIds.has(table.id)"
                      class="direct-table-html"
                      v-html="sanitizedTableHtml(table.corrected_html)"
                    ></div>
                    <div
                      v-else
                      class="direct-table-html"
                      v-html="sanitizedTableHtml(table.table_html)"
                    ></div>
                  </div>
                  <div v-if="!directDetailForRecord.tables?.length" class="group-empty">候选页未识别出表格。</div>
                </template>
              </div>
            </a-tab-pane>

            <a-tab-pane key="indicators" tab="指标候选">
              <div class="detail-scroll">
                <div v-if="directDetailForRecord?.indicators?.length" class="detail-table-wrap">
                  <table class="tbl detail-table">
                    <thead>
                      <tr>
                        <th style="width: 150px">污染物 / 因子</th>
                        <th>指标</th>
                        <th class="r" style="width: 96px">限值</th>
                        <th style="width: 84px">单位</th>
                        <th>条件 / 类别 / 周期</th>
                        <th style="width: 92px">状态</th>
                        <th style="width: 88px">页码</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="item in directDetailForRecord.indicators" :key="item.id">
                        <td>{{ item.pollutant }}</td>
                        <td>{{ item.metric }}</td>
                        <td class="r val">{{ item.limit_value }}</td>
                        <td>{{ item.unit || '—' }}</td>
                        <td>{{ [item.condition, item.category, item.period].filter(Boolean).join(' / ') || '—' }}</td>
                        <td>
                          <span class="pill pill-sm" :class="`pill-${pdfDirectIndicatorStatusClass(item.status)}`">
                            {{ pdfDirectIndicatorStatusLabel(item.status) }}
                          </span>
                        </td>
                        <td class="mono">{{ item.page_numbers?.join('、') || '—' }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <div v-else class="group-empty">暂无指标候选；限值类表格识别通过后会在治理端人工核验。</div>
              </div>
            </a-tab-pane>

            <a-tab-pane key="clauses" tab="条款候选">
              <div class="detail-scroll">
                <div v-for="clause in directDetailForRecord?.clauses || []" :key="clause.id" class="direct-clause">
                  <div class="direct-clause-head">
                    <b class="mono">{{ clause.clause_no }}</b>
                    <span>{{ clause.title }}</span>
                    <span class="hd-sub">页 {{ clause.page_number }} · 规范性词 {{ clause.requirement_hits }}</span>
                  </div>
                  <p>{{ clause.content }}</p>
                </div>
                <div v-if="!directDetailForRecord?.clauses?.length" class="group-empty">暂无条款候选。</div>
              </div>
            </a-tab-pane>

            <a-tab-pane key="job" tab="任务信息">
              <div class="detail-scroll">
                <div v-if="!latestRecordJob" class="group-empty">尚未创建原文 PDF 直连抽取任务。</div>
                <dl v-else class="record-job-meta">
                  <div><dt>任务 ID</dt><dd class="mono">{{ latestRecordJob.task_id || '—' }}</dd></div>
                  <div><dt>抽取引擎</dt><dd class="mono">{{ latestRecordJob.engine_id }}</dd></div>
                  <div><dt>开始 / 结束</dt><dd>{{ formatTime(latestRecordJob.started_at) }} → {{ formatTime(latestRecordJob.finished_at) }}</dd></div>
                  <div><dt>进度</dt><dd>{{ latestRecordJob.progress ?? 0 }}%</dd></div>
                  <div><dt>错误信息</dt><dd>{{ latestRecordJob.error_message || '—' }}</dd></div>
                </dl>
              </div>
            </a-tab-pane>

            <a-tab-pane key="history" tab="运行历史">
              <div class="detail-scroll">
                <div v-if="!recordJobHistory.length" class="group-empty">暂无运行记录。</div>
                <ul v-else class="record-history-list">
                  <li v-for="job in recordJobHistory" :key="job.job_id">
                    <span class="pill pill-sm" :class="`pill-${regulationStatusClass(job.status)}`">
                      {{ regulationStatusLabel(job.status) }}
                    </span>
                    <span class="mono record-history-time">
                      {{ formatTime(job.started_at) }} → {{ formatTime(job.finished_at) }}
                    </span>
                    <span class="record-history-meta">
                      产物：{{ job.total_pages ?? 0 }} 页 · {{ job.total_tables ?? 0 }} 表 · {{ job.total_clauses ?? 0 }} 条款
                    </span>
                  </li>
                </ul>
              </div>
            </a-tab-pane>
          </a-tabs>
            </div>
          </div>
        </template>
        <a-empty v-else-if="!detailLoading" description="详情加载失败" />
      </a-spin>
    </a-modal>

    <a-modal
      :open="settingOpen"
      title="绑定标准规范库"
      :confirm-loading="savingBinding"
      width="620px"
      ok-text="保存绑定"
      cancel-text="取消"
      @ok="saveBinding"
      @cancel="closeSettings"
    >
      <a-alert
        class="binding-alert"
        type="info"
        show-icon
        message="绑定会写入当前部署的系统配置；不同客户环境可选择各自的标准规范知识库。"
      />
      <a-form layout="vertical">
        <a-form-item label="标准规范知识库" required>
          <a-select
            v-model:value="bindingForm.kb_id"
            :options="kbList"
            show-search
            placeholder="选择已上传并索引标准规范的知识库"
            :filter-option="(input, option) => option.label.toLowerCase().includes(input.toLowerCase())"
          />
          <p class="fld-help">标准规范库通常全局共享；绑定后本页将从该 KB 读取 30 类规范文档。</p>
        </a-form-item>
      </a-form>
      <div class="meta-warn">
        <Info :size="14" style="flex: none; margin-top: 3px" />
        <span>切换绑定只影响后续页面读取与加工入口；已抽取指标的 `doc_code / chunk` 溯源保持不变。</span>
      </div>
    </a-modal>
  </div>
</template>

<style lang="less" scoped>
.tbl-scroll {
  overflow-x: auto;
}

/* 表头帮助图标：随 th 的 12px 三级色基调，悬停由 a-tooltip 呈现 */
.th-help {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  cursor: help;

  svg {
    color: var(--color-text-tertiary);
    vertical-align: -2px;
  }
}

.regulation-library .regulation-tbl {
  width: 100%;
  min-width: 1164px;
  table-layout: fixed;

  td {
    overflow-wrap: break-word;
  }
}

/* 列表徽标加同色系边框：以各变体文字色低透明度生成边框色，浅/暗主题自动适配 */
.regulation-tbl .pill {
  border: 1px solid;

  &.pill-main {
    border-color: color-mix(in srgb, var(--main-600) 28%, transparent);
  }

  &.pill-ok {
    border-color: color-mix(in srgb, var(--color-success-700) 28%, transparent);
  }

  &.pill-warn {
    border-color: color-mix(in srgb, var(--color-warning-700) 32%, transparent);
  }

  &.pill-err {
    border-color: color-mix(in srgb, var(--color-error-700) 28%, transparent);
  }

  &.pill-orange {
    border-color: color-mix(in srgb, var(--second-600) 35%, transparent);
  }

  &.pill-gray {
    border-color: var(--gray-200);
  }
}

.doc-cell {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.doc-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 6px;
}

.doc-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-id {
  align-self: center;
  font-size: 11px;
  color: var(--gray-400);
}

.layer-text {
  color: var(--color-text-secondary);
  font-variant-numeric: tabular-nums;
}

.run-cell {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  /* 徽标与下方时间戳的间距对齐单元格 9px 垂直 padding，避免上下留白不对称 */
  gap: 9px;
}

.action-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: nowrap;

  /* fixed 布局下列宽紧张时 flex 子项默认会被压缩导致按钮文字折行 */
  .btn {
    flex-shrink: 0;
    white-space: nowrap;
  }
}

.run-time {
  display: block;
  font-size: 11px;
  color: var(--color-text-tertiary);
  white-space: nowrap;
}

.detail-metrics {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 6px;
  margin: 12px 0;

  > div {
    padding: 6px 8px;
    border: 1px solid var(--gray-200);
    border-radius: 6px;

    small {
      display: block;
      font-size: 12px;
      color: var(--color-text-tertiary);
    }

    b {
      font-size: 16px;
    }
  }
}

.detail-direct-alert {
  margin-bottom: 12px;
}

/* 直连结果弹窗：固定高度贴近视口，滚动条收进内容区，消除居中布局的上下大片留白 */
:global(.regulation-direct-result-modal .ant-modal) {
  max-height: calc(100vh - 48px);
  padding-bottom: 0;
}

:global(.regulation-direct-result-modal .ant-modal-content) {
  height: calc(100vh - 48px);
  display: flex;
  flex-direction: column;
}

:global(.regulation-direct-result-modal .ant-modal-body) {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.record-job-meta {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin: 0;

  > div {
    min-width: 0;
    padding: 12px;
    border: 1px solid var(--gray-200);
    border-radius: 8px;
    background: var(--gray-0);
  }

  dt {
    margin-bottom: 5px;
    font-size: 12px;
    color: var(--color-text-tertiary);
  }

  dd {
    margin: 0;
    overflow-wrap: anywhere;
    font-weight: 600;
  }
}

.detail-scroll {
  height: 100%;
  max-height: none;
  overflow: auto;
}

.detail-table-wrap {
  border: 1px solid var(--gray-200);
  border-radius: 6px;
}

.detail-table {
  width: 100%;
  height: 100%;
  table-layout: fixed;
  min-width: 760px;

  /* 前 4 列（# / 条款、类型、角色）居中；末列无固定宽度，吃满剩余横向空间 */
  th:nth-child(-n + 4),
  td:nth-child(-n + 4) {
    text-align: center;
  }

  /* 末列表头与左对齐的内容保持一致（modal 内无 .ewp 配方，th 默认居中） */
  th:last-child {
    text-align: left;
  }

  th,
  td {
    border-right: 1px solid var(--gray-100);
  }

  th:last-child,
  td:last-child {
    border-right: none;
  }

  th {
    position: sticky;
    top: 0;
    z-index: 1;
    background: var(--gray-50);
  }

  td {
    height: 38px;
  }
}

.muted {
  color: var(--color-text-tertiary);
}

.code {
  font-weight: 500;
  color: var(--main-600);
}

.type-pill {
  display: inline-flex;
  align-items: center;
  padding: 1px 7px;
  border-radius: 999px;
  font-size: 11px;
  background: var(--main-50);
  color: var(--main-600);
}

.detail-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}



.run-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.run-card {
  padding: 10px 12px;
  border: 1px solid var(--gray-200);
  border-radius: 6px;
}

.run-meta {
  margin-top: 4px;
  font-size: 12px;
  color: var(--color-text-tertiary);
}

.run-error {
  margin-top: 6px;
  padding: 8px 10px;
  border-radius: 4px;
  background: var(--color-error-50);
  color: var(--color-error-700);
  font-size: 12px;
  white-space: pre-wrap;
}

.run-result {
  max-height: 220px;
  margin: 8px 0 0;
  overflow: auto;
  padding: 8px 10px;
  border-radius: 4px;
  background: var(--gray-50);
  font-size: 12px;
}

.regulation-skeleton {
  .sk-inp {
    width: 240px;
    height: 30px;
    border-radius: 6px;
  }

  .sk-chip {
    width: 82px;
    height: 28px;
    border-radius: 6px;
  }

  .sk-tbl-row {
    display: flex;
    gap: 14px;
    padding: 10px 16px;

    &.hd {
      border-bottom: 1px solid var(--gray-200);
    }
  }
}

.meta-ident {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 8px 12px;
  margin-bottom: 12px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-50);

  .meta-ident-acts {
    margin-left: auto;
    display: inline-flex;
    flex: none;
    gap: 8px;
  }

  .meta-ident-acts .btn:disabled {
    opacity: 0.45;
    cursor: not-allowed;
  }

  .name {
    font-size: var(--type-section-size);
    font-weight: var(--type-weight-semibold);
  }
}

.record-history-list {
  margin: 0;
  padding: 0;
  list-style: none;

  li {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 0;
    border-bottom: 1px solid var(--gray-100);
    font-size: var(--type-dense-size);

    &:last-child {
      border-bottom: none;
    }
  }

  .record-history-time {
    color: var(--color-text-secondary);
    font-variant-numeric: tabular-nums;
  }

  .record-history-meta {
    margin-left: auto;
    color: var(--color-text-tertiary);
    font-size: var(--type-meta-size);
  }
}

.meta-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 12px;

  .fld {
    display: flex;
    flex-direction: column;
    gap: 4px;

    label {
      font-size: 12px;
      color: var(--color-text-secondary);
    }

    .fld-help {
      margin: 0;
      font-size: 12px;
      color: var(--color-text-tertiary);
    }
  }
}

.meta-warn {
  display: flex;
  gap: 8px;
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: 6px;
  background: var(--second-50);
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.6;
}

.binding-warning {
  margin-bottom: 12px;
}

.binding-alert {
  margin-bottom: 12px;
}

.fld-help {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--color-text-tertiary);
}

/* 结构化表格分组（限值表 / 分类编码表） */
.group { margin-bottom: 20px; }
.extract-status-card { margin-bottom: 14px; }
.extract-table { min-width: 780px; }
.group-head { display: flex; align-items: baseline; gap: 8px; margin-bottom: 8px; }
.group-head .g-name { font-weight: var(--type-weight-semibold); font-size: var(--type-dense-size); }
.role-chip {
  font-size: var(--type-meta-size); font-family: var(--font-mono);
  background: var(--main-50); border: 1px solid var(--main-200);
  border-radius: 4px; padding: 0 6px; color: var(--main-700);
}
.group-head .g-n { color: var(--color-text-tertiary); font-size: var(--type-meta-size); font-variant-numeric: tabular-nums; }
.group-empty {
  border: 1px dashed var(--gray-200); border-radius: 8px;
  padding: 12px 16px; color: var(--color-text-secondary); font-size: var(--type-dense-size);
  background: var(--gray-25);
}
.tax-table tbody tr { cursor: pointer; }
.tax-table tbody tr.lv1-row td { background: var(--main-50); }
.tax-table tbody tr.lv1-row td:first-child { border-left: 3px solid var(--main-600); }
.tax-table .lv-code { font-weight: var(--type-weight-semibold); }

.tax-table .lv-name { font-weight: var(--type-weight-medium); }
.meaning-cell {
  color: var(--color-text-secondary);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  overflow: hidden;
}
.meaning-cell.open {
  display: block; -webkit-line-clamp: unset; overflow: visible;
  color: inherit;
}


/* 详情弹窗：左 PDF 预览 / 右结构化内容 */
:global(.regulation-detail-modal .ant-modal) {
  position: static;
  top: auto;
  width: calc(100vw - 48px) !important;
  max-width: none;
  margin: 0 !important;
  padding-bottom: 0;
}
:global(.regulation-detail-modal .ant-modal-content) {
  height: calc(100vh - 48px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
:global(.regulation-detail-modal .ant-modal-body) {
  flex: 1;
  min-height: 0;
  overflow: auto;
}
:global(.regulation-detail-modal .ant-spin-nested-loading) {
  height: 100%;
  min-height: 0;
}
:global(.regulation-detail-modal .ant-spin-container) {
  height: 100%;
  min-height: 0;
}
.detail-body { display: flex; gap: 14px; align-items: stretch; height: 100%; }
/* 弹窗被 Teleport 到 body，需显式承载 .ewp 配方；页面级 padding/margin 不进入弹窗 */
.detail-body.ewp { margin: 0; padding: 0; }
.pdf-pane { flex: 0 0 46%; min-width: 430px; display: flex; flex-direction: column; }
.pdf-pane-head {
  font-size: var(--type-dense-size); color: var(--color-text-secondary); font-weight: var(--type-weight-semibold);
  margin-bottom: 6px; letter-spacing: 0.02em;
}
.pdf-frame { width: 100%; height: auto; min-height: 0; flex: 1; border: 1px solid var(--gray-200); border-radius: 8px; background: #525659; }
.pdf-placeholder {
  height: auto; min-height: 0; flex: 1; display: flex; align-items: center; justify-content: center;
  border: 1px dashed var(--gray-200); border-radius: 8px;
  color: var(--color-text-secondary); font-size: var(--type-dense-size);
}
.pdf-placeholder.pdf-error { color: #b42318; }
.detail-main {
  flex: 1 1 0;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  padding-right: 4px;
}
:global(.detail-main .ant-tabs) {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
:global(.detail-main .ant-tabs-nav) {
  flex: 0 0 auto;
  margin-bottom: 8px;
}
:global(.detail-main .ant-tabs-content-holder) {
  flex: 1;
  min-height: 0;
}
:global(.detail-main .ant-tabs-content) {
  height: 100%;
}
:global(.detail-main .ant-tabs-tabpane) {
  height: 100%;
  overflow: hidden;
}
@media (max-width: 1100px) {
  .detail-body { flex-direction: column; }
  .pdf-pane { min-width: 0; }
  .pdf-frame, .pdf-placeholder { height: 52vh; }
}

.selection-cell {
  width: 42px;
  text-align: center;
}

.row-check {
  cursor: pointer;
  accent-color: var(--main-600);
}

.batch-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 44px;
  margin-top: 12px;
  padding: 8px 12px;
  border: 1px solid var(--main-100);
  border-radius: 8px;
  background: var(--main-50);
}

.selection-summary {
  color: var(--color-text-secondary);
  font-size: 13px;

  b {
    margin: 0 2px;
    color: var(--main-600);
  }
}

.batch-actions-spacer {
  flex: 1;
}

.batch-confirm p {
  margin: 0 0 4px;
  color: var(--color-text-secondary);
}

.batch-contract-note {
  margin: 0 0 10px;
  color: var(--color-text-tertiary);
  font-size: 12px;
}

.batch-form-scroll {
  max-height: 45vh;
  overflow: auto;
  padding-right: 4px;
}

.batch-form {
  padding: 12px;
  margin-bottom: 10px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-50);
}

.batch-form-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
  font-size: 13px;

  span {
    overflow: hidden;
    color: var(--color-text-tertiary);
    font-size: 11px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.batch-fields {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 8px 10px;
  align-items: center;

  label {
    color: var(--color-text-secondary);
    font-size: 12px;
  }
}

.batch-error {
  margin-top: 10px;
}

.jobs-panel {
  min-height: 100%;

  /* 抽屉 teleport 到 body 后脱离 .ewp 命名空间，本地重建配方作用域；
     抵消 .ewp 自带页边距，抽屉内边距由 antd drawer body 提供 */
  &.ewp {
    margin: 0;
    padding: 0;
    font-size: inherit;
    line-height: inherit;
    color: inherit;
  }
}

/* 直连任务抽屉头：总数 + 状态分段占比条 + 图例（方案 B 任务卡片流） */
.jobs-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
}

.jobs-total {
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  font-size: 12px;
  color: var(--color-text-secondary);

  b {
    font-size: var(--type-page-size);
    font-weight: var(--type-weight-semibold);
    color: var(--color-text);
    font-variant-numeric: tabular-nums;
  }
}

.jobs-ratio {
  display: inline-flex;
  width: 200px;
  height: 6px;
  overflow: hidden;
  border-radius: 3px;
  background: var(--gray-100);

  i {
    height: 100%;
  }
}

.jobs-legend {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: var(--color-text-secondary);
  font-variant-numeric: tabular-nums;

  i {
    width: 8px;
    height: 8px;
    border-radius: 2px;
  }
}

.ratio-success { background: var(--color-success-500); }
.ratio-running { background: var(--main-500); }
.ratio-queued { background: var(--color-warning-500); }
.ratio-failed { background: var(--color-error-500); }
.ratio-other { background: var(--gray-300); }

/* 任务卡片：状态色左肋条快速扫读，一行一任务 */
.job-cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.job-card {
  position: relative;
  padding: 12px 16px 11px 20px;
  border: 1px solid var(--gray-200);
  border-radius: 10px;
  background: var(--gray-0);
  transition:
    border-color 0.15s,
    box-shadow 0.15s;

  &:hover {
    border-color: var(--main-200);
    box-shadow: 0 2px 10px rgb(24 24 27 / 6%);
  }

  &::before {
    content: '';
    position: absolute;
    top: 10px;
    bottom: 10px;
    left: 0;
    width: 3px;
    border-radius: 2px;
    background: var(--gray-300);
  }

  &.is-ok::before {
    background: var(--color-success-500);
  }

  &.is-main::before {
    background: var(--main-500);
  }

  &.is-warn::before {
    background: var(--color-warning-500);
  }

  &.is-err::before {
    background: var(--color-error-500);
  }

  &.is-orange::before {
    background: var(--second-500);
  }
}

.job-top {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.job-code {
  flex: none;
  padding: 1px 7px;
  border-radius: 4px;
  background: var(--main-50);
  color: var(--main-600);
  font-size: 12px;
  font-weight: 600;
}

.job-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 600;
}

.job-meta {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  font-size: 11px;
  color: var(--gray-500);
}

.job-engine {
  padding: 2px 8px;
  border-radius: 4px;
  background: var(--gray-100);
  color: var(--color-text-tertiary);
  font-size: 11px;
}

.job-run-band {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
}

.job-run-bar {
  flex: 1;
  height: 6px;
  overflow: hidden;
  border-radius: 3px;
  background: var(--main-100);

  i {
    display: block;
    height: 100%;
    border-radius: 3px;
    background: linear-gradient(90deg, var(--main-400), var(--main-600), var(--main-400));
    background-size: 200% 100%;
    animation: job-run-flow 1.8s linear infinite;
  }
}

@keyframes job-run-flow {
  to {
    background-position: -200% 0;
  }
}

/* 动效约束：偏好减弱动效时停用流动渐变 */
@media (prefers-reduced-motion: reduce) {
  .job-run-bar i {
    animation: none;
  }
}

.job-run-pct {
  flex: none;
  font-size: 12px;
  font-weight: 600;
  color: var(--main-600);
}

.job-run-elapsed {
  flex: none;
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.job-errmsg {
  margin-top: 8px;
  padding: 6px 10px;
  border-radius: 6px;
  background: var(--color-error-50);
  color: var(--color-error-700);
  font-size: 12px;
}

.job-foot {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 9px;
  padding-top: 9px;
  border-top: 1px dashed var(--gray-150);
  font-size: 12px;
}

.job-yield {
  display: inline-flex;
  gap: 10px;
  color: var(--color-text-secondary);
  font-variant-numeric: tabular-nums;

  b {
    font-size: 13px;
    color: var(--color-text);
  }

  small {
    margin-left: 2px;
    font-size: 11px;
    color: var(--color-text-tertiary);
  }
}

.job-when {
  color: var(--color-text-tertiary);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.job-dur {
  padding: 1px 7px;
  border-radius: 4px;
  background: var(--gray-100);
  color: var(--color-text-tertiary);
  font-size: 11px;
}

.job-foot-acts {
  display: flex;
  gap: 6px;
  margin-left: auto;
}

/* 原文直连抽取确认框：范围清单 + 候选层语义提示 */
.direct-confirm-scope {
  margin: 0;
  color: var(--color-text-secondary);

  b {
    margin: 0 2px;
    color: var(--main-600);
    font-size: var(--type-section-size);
  }
}

.direct-confirm-list {
  max-height: 240px;
  overflow: auto;
  margin: 10px 0 12px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
}

.direct-confirm-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;

  & + .direct-confirm-item {
    border-top: 1px solid var(--gray-100);
  }
}

.direct-confirm-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-secondary);
  font-size: 12px;
}

.direct-confirm-warn {
  display: flex;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 6px;
  background: var(--main-50);
  color: var(--color-text-secondary);
  font-size: 12px;

  svg {
    flex: none;
    margin-top: 2px;
    color: var(--main-600);
  }
}

.jobs-alert {
  margin-bottom: 14px;
}

.jobs-state {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 180px;
  color: var(--color-text-tertiary);
}

.jobs-state-error {
  padding: 24px;
  border: 1px solid var(--color-error-100);
  border-radius: 8px;
  background: var(--color-error-50);
}

.jobs-table-wrap {
  overflow: auto;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
}

.jobs-table {
  min-width: 780px;
  margin: 0;
  table-layout: fixed;

  td {
    height: auto;
    padding: 10px 12px;
    vertical-align: top;
  }
}

.direct-detail {
  min-height: 320px;
}

.direct-alert {
  margin-bottom: 14px;
}

.direct-section {
  margin-bottom: 24px;

  h3 {
    margin: 0 0 10px;
    font-size: 14px;
    font-weight: 600;
  }
}

.direct-table {
  margin-bottom: 16px;
  padding: 12px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-25);
}

.direct-table-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;

  b {
    font-size: 13px;
  }

  .hd-sub {
    margin-left: auto;
    color: var(--color-text-tertiary);
    font-size: 12px;
  }
}

.direct-table-html {
  max-height: 420px;
  overflow: auto;

  /* table_html 经 v-html 注入、不带 scoped 标记，需 :deep 穿透；
     栅格描边与偶数行弱底色增强可读性，列宽随内容自适应并横向滚动 */
  :deep(table) {
    min-width: 720px;
    border-collapse: collapse;
    font-size: var(--type-dense-size);
  }

  :deep(th),
  :deep(td) {
    padding: 6px 10px;
    border: 1px solid var(--gray-200);
    vertical-align: top;
  }

  :deep(th) {
    background: var(--gray-50);
    font-weight: 600;
    text-align: left;
    white-space: nowrap;
  }

  :deep(tr:nth-child(even) td) {
    background: var(--gray-25);
  }
}

.direct-table-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;

  .hd-sub {
    margin-left: 0;
  }
}

.table-editing {
  /* 编辑态单元格虚线描边,聚焦高亮,提示可点改 */
  :deep(td[contenteditable="true"]),
  :deep(th[contenteditable="true"]) {
    outline: 1px dashed var(--main-400, #818cf8);
    cursor: text;
    min-width: 28px;
  }

  :deep(td[contenteditable="true"]:focus),
  :deep(th[contenteditable="true"]:focus) {
    outline: 2px solid var(--main-500, #6366f1);
    background: var(--main-50, #eef2ff);
  }
}

.direct-clause {
  padding: 10px 12px;
  margin-bottom: 10px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-25);

  p {
    margin: 6px 0 0;
    color: var(--color-text-secondary);
    font-size: 13px;
    line-height: 1.6;
  }
}

.direct-clause-head {
  display: flex;
  align-items: center;
  gap: 8px;

  b {
    color: var(--main-600);
  }

  .hd-sub {
    margin-left: auto;
    color: var(--color-text-tertiary);
    font-size: 12px;
  }
}

</style>


<style lang="less" src="@/modules/factory-core/ui/factory-ui.less"></style>


