<template>
  <div class="ewp standard-governance">
    <a-spin :spinning="loading">
      <div class="proto-banner">
        <b>标准治理</b> · 标准注册投影与数据库限值行 · 统一契约
      </div>

      <div class="page-head">
        <div class="ph-icon">
          <ListChecks :size="18" />
        </div>
        <div>
          <h2>标准限值治理</h2>
          <div class="ph-sub">
            领域无关治理视图：文件注册表与数据库限值行按 doc_code 归并
          </div>
        </div>
        <div class="ph-actions">
          <a-button size="small" @click="openDirectReview">原文候选审查</a-button>
          <a-button size="small" :loading="importing" @click="importRegistry">
            导入标准登记表
          </a-button>
          <a-button size="small" @click="load">
            <template #icon><RefreshCw :size="14" /></template>
            刷新
          </a-button>
        </div>
      </div>

      <a-alert
        v-if="error"
        type="error"
        show-icon
        class="gov-alert"
        :message="error"
        description="两个来源仍保持独立 Owner；本页提供登记导入、单元核验和候选行级治理。"
      />
      <a-alert
        v-if="importStatus"
        :type="importStatus.type"
        show-icon
        class="gov-alert"
        :message="importStatus.message"
      />

      <div class="card">
        <div class="toolbar">
          <a-select
            v-model:value="filters.domain"
            class="gov-select"
            :options="filterOptions.domain"
            aria-label="领域筛选"
          />
          <a-select
            v-model:value="filters.source"
            class="gov-select"
            :options="filterOptions.source"
            aria-label="来源筛选"
          />
          <a-select
            v-model:value="filters.layer"
            class="gov-select"
            :options="filterOptions.layer"
            aria-label="层级筛选"
          />
          <input
            v-model="filters.keyword"
            class="inp search"
            placeholder="搜索标准号 / 标题 / 污染物 / 条款表号…"
            @keyup.enter="load"
          />
          <a-button size="small" @click="load">应用</a-button>
          <a-button size="small" @click="resetFilters">重置</a-button>
        </div>

        <div class="metric-strip inline">
          <div class="metric-cell">
            <span class="metric-label">标准</span>
            <span class="metric-value num">{{ summary.standards }}</span>
          </div>
          <div class="metric-cell accent">
            <span class="metric-label"><span class="dot dot-ok"></span>已注册</span>
            <span class="metric-value num">{{ summary.registered }}</span>
          </div>
          <div class="metric-cell warn">
            <span class="metric-label"><span class="dot dot-warn"></span>仅数据库</span>
            <span class="metric-value num">{{ summary.unregistered }}</span>
          </div>
          <div class="metric-cell">
            <span class="metric-label">限值行</span>
            <span class="metric-value num">{{ summary.indicators }}</span>
          </div>
          <div class="metric-cell">
            <span class="metric-label">权威 / 已核验</span>
            <span class="metric-value num">
              {{ summary.layer_counts?.authority || 0 }}
              <small>/ {{ summary.layer_counts?.reviewed || 0 }}</small>
            </span>
          </div>
          <div class="metric-cell violet">
            <span class="metric-label">候选</span>
            <span class="metric-value num">{{ summary.layer_counts?.candidate || 0 }}</span>
          </div>
          <div class="metric-cell warn">
            <span class="metric-label">冲突</span>
            <span class="metric-value num">{{ summary.layer_counts?.conflict || 0 }}</span>
          </div>
          <div class="metric-cell">
            <span class="metric-label">已丢弃</span>
            <span class="metric-value num">{{ summary.layer_counts?.discarded || 0 }}</span>
          </div>
        </div>

        <div class="source-strip">
          <span class="src-chip hl">
            文件注册表 <b>{{ snapshot?.contracts?.registry?.standard_count ?? 0 }}</b>
          </span>
          <span class="src-chip">
            限值表锚点 <b>{{ snapshot?.contracts?.registry?.limit_table_count ?? 0 }}</b>
          </span>
          <span class="src-chip hl">
            数据库限值行 <b>{{ snapshot?.contracts?.indicators?.input_row_count ?? 0 }}</b>
          </span>
          <span
            class="src-chip"
            :class="{ hl: canonicalRegistry.status === 'imported' }"
          >
            登记标准 <b>{{ canonicalRegistry.active_standard_count || 0 }}</b>
          </span>
          <span v-if="canonicalRegistry.latest_batch" class="src-chip mono">
            {{ canonicalRegistry.latest_batch.batch_id }}
          </span>
          <span class="flex"></span>
          <span class="owner-note">
            两个来源保持独立 Owner；本页提供登记导入、单元核验和候选行级治理。
          </span>
        </div>

        <StandardGovernanceWorkbench
          v-if="standards.length"
          :standards="standards"
          @reload="load"
        />
        <div v-else-if="loaded && !error" class="empty">没有匹配的标准限值记录</div>
      </div>
    </a-spin>

    <a-drawer
      :open="directReviewOpen"
      title="原文抽取候选审查"
      width="1280"
      class="direct-review-drawer"
      @close="directReviewOpen = false"
    >
      <div class="candidate-panel">
        <div class="candidate-toolbar">
          <span class="candidate-summary">共 {{ directJobs.length }} 个候选任务</span>
          <a-button size="small" :loading="directJobsLoading" @click="loadDirectJobs">刷新</a-button>
        </div>
        <div class="candidate-jobs">
          <button
            v-for="job in directJobs"
            :key="job.job_id"
            class="candidate-job"
            :class="{ on: selectedDirectJobId === job.job_id }"
            @click="reviewDirectJob(job)"
          >
            <b>{{ job.doc_code }}</b>
            <span class="mono">{{ job.file_id }}</span>
            <small>{{ regulationStatusLabel(job.status) }} · 表 {{ job.total_tables || 0 }} · 条款 {{ job.total_clauses || 0 }}</small>
          </button>
        </div>

        <div v-if="directDetailLoading" class="candidate-state">加载候选结果中…</div>
        <div v-else-if="directDetail" class="candidate-detail">
          <h3>{{ directDetail.doc_code }} · {{ directDetail.engine_id }}</h3>
          <h4>表格候选</h4>
          <div v-for="table in directDetail.tables" :key="table.id" class="candidate-table">
            <div class="candidate-table-head">
              <b>{{ table.unit_no }} {{ table.title }}</b>
              <span>{{ table.page_numbers?.join('、') }} · {{ table.row_count }} 行</span>
            </div>
            <div class="candidate-table-html" v-html="sanitizedTableHtml(table.corrected_html || table.table_html)"></div>
          </div>
          <div v-if="!directDetail.tables?.length" class="candidate-empty">没有表格候选</div>

          <h4>
            指标候选
            <span v-if="candidateSelectableCount" class="candidate-batch-bar">
              <span class="batch-hint">已选 {{ selectedCandidateIds.length }} / {{ candidateSelectableCount }}</span>
              <a-button size="small" type="primary" :disabled="!selectedCandidateIds.length" :loading="batchReviewing" @click="batchReviewCandidates('confirm')">批量发布</a-button>
              <a-button size="small" danger :disabled="!selectedCandidateIds.length" :loading="batchReviewing" @click="batchReviewCandidates('discard')">批量丢弃</a-button>
              <a-button size="small" :disabled="!selectedCandidateIds.length" @click="clearCandidateSelection">取消选择</a-button>
            </span>
          </h4>
          <div v-if="directDetail.indicators?.length" class="candidate-indicators">
            <table class="candidate-indicator-table">
              <thead>
                <tr>
                  <th style="width: 36px">
                    <input
                      type="checkbox"
                      :checked="allCandidatesSelected"
                      :disabled="!candidateSelectableCount"
                      aria-label="全选候选指标"
                      @change="toggleAllCandidates($event)"
                    />
                  </th>
                  <th style="width: 190px">污染物 · 指标</th>
                  <th style="width: 110px">限值</th>
                  <th>条件 / 类别 / 周期</th>
                  <th style="width: 110px">来源</th>
                  <th style="width: 90px">状态</th>
                  <th style="width: 170px">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="indicator in directDetail.indicators" :key="indicator.id">
                  <td>
                    <input
                      v-if="indicator.status === 'candidate'"
                      type="checkbox"
                      :checked="selectedCandidateIds.includes(indicator.id)"
                      :aria-label="`选择 ${indicator.pollutant} ${indicator.metric}`"
                      @change="toggleCandidate(indicator.id, $event.target.checked)"
                    />
                  </td>
                  <td>
                    <div class="cell-name">
                      <b>{{ indicator.pollutant }}</b>
                      <small>{{ indicator.metric }}</small>
                    </div>
                  </td>
                  <td class="mono">
                    <span class="cell-limit">{{ indicator.limit_value }}</span><span class="cell-unit">{{ indicator.unit || '' }}</span>
                  </td>
                  <td>
                    <div class="cell-cond">
                      <span v-if="indicator.condition"><i>条件</i>{{ indicator.condition }}</span>
                      <span v-if="indicator.category"><i>类别</i>{{ indicator.category }}</span>
                      <span v-if="indicator.period"><i>周期</i>{{ indicator.period }}</span>
                      <span v-if="!indicator.condition && !indicator.category && !indicator.period">—</span>
                    </div>
                  </td>
                  <td class="mono">
                    {{ indicator.unit_no || '—' }}<template v-if="indicator.page_numbers?.length"> · 页 {{ indicator.page_numbers.join('、') }}</template>
                  </td>
                  <td>
                    <span class="pill pill-sm" :class="`pill-${pdfDirectIndicatorStatusClass(indicator.status)}`">
                      {{ pdfDirectIndicatorStatusLabel(indicator.status) }}
                    </span>
                  </td>
                  <td>
                    <div v-if="indicator.status === 'candidate'" class="action-row">
                      <a-button size="small" type="primary" @click="openIndicatorReview(indicator, 'confirm')">确认</a-button>
                      <a-button size="small" danger @click="openIndicatorReview(indicator, 'discard')">丢弃</a-button>
                    </div>
                    <span v-else class="candidate-reviewed">{{ pdfDirectIndicatorStatusLabel(indicator.status) }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-else class="candidate-empty">本任务没有抽取到指标候选。</div>

          <h4>条款候选</h4>
          <div v-for="clause in directDetail.clauses" :key="clause.id" class="candidate-clause">
            <b class="mono">{{ clause.clause_no }}</b>
            <p>{{ clause.content }}</p>
          </div>
          <div v-if="!directDetail.clauses?.length" class="candidate-empty">没有条款候选</div>
        </div>
        <div v-else class="candidate-state">选择左侧任务后查看表格和条款候选。</div>
      </div>
    </a-drawer>

    <a-modal
      :open="indicatorReviewOpen"
      :title="
        indicatorReviewAction === 'discard'
          ? '丢弃原文直连指标'
          : indicatorReviewAction === 'save_only'
            ? '修正候选字段（保存后仍为候选）'
            : '确认发布原文直连指标'
      "
      :confirm-loading="indicatorReviewing"
      cancel-text="取消"
      @cancel="indicatorReviewOpen = false"
    >
      <template #footer>
        <a-button @click="indicatorReviewOpen = false">取消</a-button>
        <template v-if="indicatorReviewAction !== 'discard'">
          <a-button
            :disabled="indicatorReviewing"
            :loading="indicatorReviewing && indicatorReviewAction === 'save_only'"
            @click="submitIndicatorReview('save_only')"
          >
            仅保存
          </a-button>
          <a-button
            type="primary"
            :disabled="indicatorReviewing"
            :loading="indicatorReviewing && indicatorReviewAction === 'confirm'"
            @click="submitIndicatorReview('confirm')"
          >
            保存并核验
          </a-button>
        </template>
        <a-button v-else type="primary" danger :loading="indicatorReviewing" @click="submitIndicatorReview('discard')">
          确认丢弃
        </a-button>
      </template>
      <a-form layout="vertical">
        <a-form-item label="污染物 / 因子">
          <a-input v-model:value="indicatorReviewForm.pollutant" />
        </a-form-item>
        <a-form-item label="指标">
          <a-input v-model:value="indicatorReviewForm.metric" />
        </a-form-item>
        <a-form-item label="限值">
          <a-input-number v-model:value="indicatorReviewForm.limit_value" :min="0" style="width: 100%" />
        </a-form-item>
        <a-form-item label="单位">
          <a-input v-model:value="indicatorReviewForm.unit" />
        </a-form-item>
        <a-form-item label="条件">
          <a-input v-model:value="indicatorReviewForm.condition" />
        </a-form-item>
        <a-form-item label="类别">
          <a-input v-model:value="indicatorReviewForm.category" />
        </a-form-item>
        <a-form-item label="周期">
          <a-input v-model:value="indicatorReviewForm.period" />
        </a-form-item>
        <a-form-item label="审查说明">
          <a-textarea v-model:value="indicatorReviewForm.note" :rows="3" />
          <p v-if="indicatorReviewAction !== 'discard'" class="indicator-review-hint">
            「仅保存」修正字段后仍为 candidate；「保存并核验」进入 reviewed 可被写作引用。
          </p>
        </a-form-item>
      </a-form>
    </a-modal>
  </div>
</template>

<script setup>
import { computed, reactive, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ListChecks, RefreshCw } from '@lucide/vue'
import { standardGovernanceApi } from '@/apis/standard-governance'
import StandardGovernanceWorkbench from '@/modules/standard-governance/ui/StandardGovernanceWorkbench.vue'
import DOMPurify from 'dompurify'
import { regulationApi } from '@/apis/regulation-library'
import {
  regulationStatusLabel,
  pdfDirectIndicatorStatusClass,
  pdfDirectIndicatorStatusLabel
} from '@/modules/regulation-library/model/regulationLibrary'
import { message } from 'ant-design-vue'
import {
  STANDARD_GOVERNANCE_FILTER_OPTIONS,
} from '@/modules/standard-governance/model/standardGovernance'

const loading = ref(false)
const importing = ref(false)
const loaded = ref(false)
const error = ref('')
const importStatus = ref(null)
const snapshot = ref(null)
const canonicalRegistry = ref({})
const filters = reactive({
  domain: 'all',
  source: 'all',
  layer: 'all',
  keyword: ''
})

let requestId = 0
const summary = ref({})
const standards = ref([])
const filterOptions = STANDARD_GOVERNANCE_FILTER_OPTIONS
const directReviewOpen = ref(false)
const directJobs = ref([])
const directJobsLoading = ref(false)
const selectedDirectJobId = ref('')
const directDetailLoading = ref(false)
const directDetail = ref(null)
const indicatorReviewOpen = ref(false)
const indicatorReviewing = ref(false)
const indicatorReviewAction = ref('confirm')
const indicatorReviewCandidate = ref(null)
const indicatorReviewForm = reactive({
  pollutant: '',
  metric: '',
  limit_value: null,
  unit: '',
  condition: '',
  category: '',
  period: '',
  note: ''
})

const route = useRoute()

const resetFilters = () => {
  filters.domain = 'all'
  filters.source = 'all'
  filters.layer = 'all'
  filters.keyword = ''
  load()
}

const load = async () => {
  const current = ++requestId
  loading.value = true
  error.value = ''
  try {
    const data = await standardGovernanceApi.getSnapshot({ ...filters })
    if (current !== requestId) return
    snapshot.value = data
    canonicalRegistry.value = data.contracts?.canonical_registry || { status: 'not_imported' }
    summary.value = data.summary || {}
    standards.value = data.standards || []
    loaded.value = true
  } catch (e) {
    if (current !== requestId) return
    error.value = e.message || '标准限值治理快照加载失败'
  } finally {
    if (current === requestId) loading.value = false
  }
}

const importRegistry = async () => {
  importing.value = true
  importStatus.value = null
  try {
    const result = await standardGovernanceApi.importReferenceRegistry()
    importStatus.value = {
      type: 'success',
      message: result.imported
        ? `标准登记表已导入 ${result.standard_count} 条标准`
        : `标准登记表已是最新（批次 ${result.batch_id}）`
    }
    await load()
  } catch (e) {
    importStatus.value = {
      type: 'error',
      message: e.message || '标准登记表导入失败'
    }
  } finally {
    importing.value = false
  }
}

const loadDirectJobs = async () => {
  directJobsLoading.value = true
  try {
    const result = await regulationApi.listPdfExtractJobs({ limit: 50 })
    directJobs.value = result.items || []
    return directJobs.value
  } catch (e) {
    message.error(e.message || '加载原文直连抽取任务失败')
    return []
  } finally {
    directJobsLoading.value = false
  }
}

const openDirectReview = () => {
  directReviewOpen.value = true
  loadDirectJobs()
}

const reviewDirectJob = async (job) => {
  selectedDirectJobId.value = job.job_id
  directDetailLoading.value = true
  try {
    directDetail.value = await regulationApi.getPdfExtractJob(job.job_id)
  } catch (e) {
    message.error(e.message || '加载原文直连抽取结果失败')
  } finally {
    directDetailLoading.value = false
  }
}

// 批量候选审核：选择仅覆盖 candidate 状态行，切换任务自动清空
const selectedCandidateIds = ref([])
const batchReviewing = ref(false)
const candidateRows = computed(() =>
  (directDetail.value?.indicators || []).filter((indicator) => indicator.status === 'candidate')
)
const candidateSelectableCount = computed(() => candidateRows.value.length)
const allCandidatesSelected = computed(
  () =>
    candidateSelectableCount.value > 0 &&
    candidateRows.value.every((indicator) => selectedCandidateIds.value.includes(indicator.id))
)

const toggleCandidate = (id, checked) => {
  if (checked) {
    if (!selectedCandidateIds.value.includes(id)) {
      selectedCandidateIds.value = [...selectedCandidateIds.value, id]
    }
  } else {
    selectedCandidateIds.value = selectedCandidateIds.value.filter((existing) => existing !== id)
  }
}

const toggleAllCandidates = (event) => {
  selectedCandidateIds.value = event.target.checked ? candidateRows.value.map((indicator) => indicator.id) : []
}

const clearCandidateSelection = () => {
  selectedCandidateIds.value = []
}

watch(selectedDirectJobId, () => {
  selectedCandidateIds.value = []
})

const batchReviewCandidates = async (action) => {
  if (!selectedCandidateIds.value.length || batchReviewing.value) return
  batchReviewing.value = true
  try {
    const result = await regulationApi.batchReviewPdfExtractIndicators({
      candidate_ids: [...selectedCandidateIds.value],
      action
    })
    const actionLabel = action === 'confirm' ? '发布' : '丢弃'
    const done = action === 'confirm' ? result.published : result.discarded
    const parts = [`${actionLabel} ${done} 条`]
    if (result.skipped) parts.push(`跳过 ${result.skipped} 条（已处理）`)
    if (result.failed?.length) parts.push(`失败 ${result.failed.length} 条`)
    if (done > 0) message.success(`批量操作完成：${parts.join('，')}`)
    else message.warning(`批量操作完成：${parts.join('，')}`)
    selectedCandidateIds.value = []
    // 刷新当前任务候选、任务列表与治理快照计数
    const job = directJobs.value.find((j) => j.job_id === selectedDirectJobId.value)
    if (job) await reviewDirectJob(job)
    await loadDirectJobs()
    await load()
  } catch (e) {
    message.error(e.message || '批量候选审核失败')
  } finally {
    batchReviewing.value = false
  }
}

const openIndicatorReview = (indicator, action) => {
  indicatorReviewCandidate.value = indicator
  indicatorReviewAction.value = action
  indicatorReviewForm.pollutant = indicator.pollutant || ''
  indicatorReviewForm.metric = indicator.metric || ''
  indicatorReviewForm.limit_value = indicator.limit_value ?? null
  indicatorReviewForm.unit = indicator.unit || ''
  indicatorReviewForm.condition = indicator.condition || ''
  indicatorReviewForm.category = indicator.category || ''
  indicatorReviewForm.period = indicator.period || ''
  indicatorReviewForm.note = ''
  indicatorReviewOpen.value = true
}

const submitIndicatorReview = async () => {
  const candidate = indicatorReviewCandidate.value
  if (!candidate || indicatorReviewing.value) return
  indicatorReviewing.value = true
  try {
    await regulationApi.reviewPdfExtractIndicator(candidate.id, {
      action: indicatorReviewAction.value,
      updates:
        indicatorReviewAction.value === 'discard'
          ? {}
          : {
              pollutant: indicatorReviewForm.pollutant,
              metric: indicatorReviewForm.metric,
              limit_value: indicatorReviewForm.limit_value,
              unit: indicatorReviewForm.unit,
              condition: indicatorReviewForm.condition,
              category: indicatorReviewForm.category,
              period: indicatorReviewForm.period
            },
      note: indicatorReviewForm.note
    })
    message.success(
      indicatorReviewAction.value === 'discard'
        ? '候选已丢弃'
        : indicatorReviewAction.value === 'save_only'
          ? '候选字段已保存（仍为候选）'
          : '候选已发布为 reviewed'
    )
    indicatorReviewOpen.value = false
    const job = directJobs.value.find((item) => item.job_id === selectedDirectJobId.value)
    if (job) await reviewDirectJob(job)
  } catch (e) {
    message.error(e.message || '指标候选审查失败')
  } finally {
    indicatorReviewing.value = false
  }
}

const sanitizedTableHtml = (html) =>
  DOMPurify.sanitize(html || '', {
    FORBID_TAGS: ['script', 'iframe', 'object', 'embed', 'form', 'input', 'textarea'],
    FORBID_ATTR: ['srcdoc', 'onerror', 'onload'],
    ADD_ATTR: ['colspan', 'rowspan']
  })

onMounted(async () => {
  // 支持规范库加工行级「核验」深链:?doc_code= 打开候选审核抽屉并定位该文档任务
  const docCode = route.query.doc_code
  if (docCode) {
    filters.keyword = String(docCode)
    // 快照与抽屉互不依赖:先并行发起,避免被任务列表串行 await 拖后
    load()
    directReviewOpen.value = true
    const jobs = await loadDirectJobs()
    const keyword = String(docCode)
    const job =
      jobs.find(item => item.doc_code === keyword) ||
      jobs.find(item => (item.doc_code || '').includes(keyword))
    if (job) await reviewDirectJob(job)
  } else {
    load()
  }
})
onBeforeUnmount(() => { requestId += 1 })
</script>

<style lang="less" scoped>
.standard-governance { padding: 20px 24px 40px; color: var(--color-text); }
.proto-banner { margin-bottom: 12px; font-size: var(--type-meta-size); font-weight: var(--type-weight-regular); color: var(--color-text-tertiary); b { color: var(--orange-600, #ea580c); } }
.page-head {
  position: relative; display: flex; align-items: center; gap: 12px; overflow: hidden;
  padding: 14px 18px; margin-bottom: 12px; border: 1px solid var(--gray-200); border-radius: 8px;
  background: var(--gray-0);
  background-image: radial-gradient(circle at 1px 1px, var(--main-200, #c7d2fe) 1px, transparent 0);
  background-size: 22px 22px; background-position: 6px 6px;
  &::after { content: ''; position: absolute; inset: 0; background: linear-gradient(90deg, var(--gray-0) 0%, var(--gray-0) 55%, transparent 100%); pointer-events: none; }
  > * { position: relative; z-index: 1; }
  .ph-icon { width: 34px; height: 34px; border-radius: 8px; display: grid; place-items: center; color: var(--main-600, #4f46e5); background: var(--main-50, #eef2ff); }
  h2 { margin: 0; font-size: var(--type-page-size); font-weight: var(--type-weight-semibold); }
  .ph-sub { margin-top: 2px; font-size: var(--type-dense-size); font-weight: var(--type-weight-regular); color: var(--color-text-tertiary); }
  .ph-actions { margin-left: auto; }
}
.gov-alert { margin-bottom: 12px; }
.card { border: 1px solid var(--gray-200); border-radius: 8px; background: var(--gray-0); overflow: hidden; }
.toolbar { display: flex; align-items: center; gap: 8px; padding: 10px 16px; border-bottom: 1px solid var(--gray-200); flex-wrap: wrap; }
.inp { height: 30px; padding: 0 10px; border: 1px solid var(--gray-200); border-radius: 6px; background: var(--gray-0); color: var(--gray-900); outline: none; &:focus { border-color: var(--main-500, #6366f1); } }
.gov-select { width: 150px; text-align: left; }
.search { flex: 1; min-width: 220px; }
.metric-strip { display: grid; grid-template-columns: repeat(6, 1fr); border-bottom: 1px solid var(--gray-200); }
.metric-strip.inline { border-radius: 0; }
.metric-cell { padding: 12px 16px; border-right: 1px solid var(--gray-200); &:last-child { border-right: 0; } }
.metric-label { display: flex; align-items: center; gap: 5px; font-size: var(--type-meta-size); font-weight: var(--type-weight-medium); color: var(--color-text-tertiary); }
.metric-value { font-size: var(--type-page-size); font-weight: var(--type-weight-semibold); small { font-size: var(--type-meta-size); color: var(--color-text-tertiary); font-weight: var(--type-weight-regular); } }
.accent::before { content: ''; position: absolute; } // reserved for visual parity
.warn .metric-value { color: var(--second-600); }
.violet .metric-value { color: #6d28d9; }
.dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.dot-ok { color: #52c41a; background: #52c41a; box-shadow: 0 0 0 3px rgba(82, 196, 26, .18); }
.dot-warn { color: #f97316; background: #f97316; box-shadow: 0 0 0 3px rgba(249, 115, 22, .18); }
.source-strip { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 16px; border-bottom: 1px solid var(--gray-200); }
.src-chip { display: inline-flex; align-items: center; gap: 5px; height: 22px; padding: 0 9px; border: 1px solid var(--gray-200); border-radius: 999px; font-size: var(--type-meta-size); font-weight: var(--type-weight-regular); color: var(--color-text-secondary); b { color: var(--main-600, #4f46e5); font-variant-numeric: tabular-nums; } &.hl { border-color: var(--main-300, #a5b4fc); background: var(--main-10, #fbfaff); } }
.flex { flex: 1; }
.owner-note { font-size: var(--type-meta-size); font-weight: var(--type-weight-regular); color: var(--color-text-tertiary); }
.pill { display: inline-flex; align-items: center; height: 20px; padding: 0 8px; border-radius: 999px; font-size: var(--type-caption-size); font-weight: var(--type-weight-medium); white-space: nowrap; }
.pill-main { background: var(--main-50, #eef2ff); color: var(--main-600, #4f46e5); }
.pill-ok { background: var(--success-50, #e6f7e6); color: var(--success-700, #389e0d); }
.pill-warn { background: var(--warn-50, #fffbe6); color: var(--warn-700, #d48806); }
.pill-orange { background: #fff7ed; color: #c2410c; }
.pill-gray { background: var(--gray-100); color: var(--gray-600); }
.empty { padding: 44px; text-align: center; color: var(--gray-500); }
 .candidate-panel { display: grid; grid-template-columns: 300px minmax(0, 1fr); gap: 16px; min-height: 640px; }
 .candidate-toolbar { grid-column: 1 / -1; display: flex; justify-content: space-between; align-items: center; }
 .candidate-jobs { display: flex; flex-direction: column; gap: 8px; max-height: 640px; overflow: auto; }
 .candidate-job { display: flex; flex-direction: column; gap: 4px; padding: 10px 12px; border: 1px solid var(--gray-200); border-radius: 8px; background: var(--gray-0); text-align: left; &:hover { border-color: var(--main-300, #a5b4fc); background: var(--main-10, #fbfaff); } &.on { border-color: var(--main-400, #818cf8); background: var(--main-50, #eef2ff); } span { font-size: var(--type-meta-size); font-weight: var(--type-weight-regular); color: var(--color-text-tertiary); } }
 .candidate-detail { min-width: 0; }
 .candidate-detail h3, .candidate-detail h4 { margin: 0 0 10px; font-size: var(--type-section-size); font-weight: var(--type-weight-semibold); }
 .candidate-detail h4 { display: flex; align-items: center; gap: 10px; }
 .candidate-batch-bar { display: inline-flex; align-items: center; gap: 8px; }
 .candidate-batch-bar .batch-hint { color: var(--main-600); font-size: var(--type-meta-size); font-weight: var(--type-weight-medium); }
 .candidate-table { margin-bottom: 16px; padding: 12px; border: 1px solid var(--gray-200); border-radius: 8px; }
 .candidate-table-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; font-size: var(--type-dense-size); font-weight: var(--type-weight-semibold); span { color: var(--color-text-tertiary); font-size: var(--type-meta-size); font-weight: var(--type-weight-regular); } }
 .candidate-table-html { max-height: 420px; overflow: auto; /* table_html 经 v-html 注入、不带 scoped 标记，需 :deep 穿透；栅格描边与偶数行弱底色 */ :deep(table) { min-width: 680px; border-collapse: collapse; font-size: var(--type-dense-size); } :deep(th), :deep(td) { padding: 6px 10px; border: 1px solid var(--gray-200); vertical-align: top; } :deep(th) { background: var(--gray-50); font-weight: var(--type-weight-medium); text-align: left; white-space: nowrap; } :deep(tr:nth-child(even) td) { background: var(--gray-25); } }
 .candidate-clause { padding: 10px 12px; margin-bottom: 10px; border: 1px solid var(--gray-200); border-radius: 8px; background: var(--gray-25); p { margin: 6px 0 0; color: var(--color-text-secondary); font-size: var(--type-dense-size); line-height: var(--type-leading-relaxed); } b { color: var(--main-600, #4f46e5); } }
 .candidate-indicators { margin-bottom: 16px; }
 .action-row { display: flex; gap: 6px; }
 .action-row { display: flex; gap: 6px; }
 .candidate-indicator-table {
   width: 100%;
   border-collapse: separate;
   border-spacing: 0;
   table-layout: fixed;

   thead th {
     background: var(--gray-50);
     padding: 8px 10px;
     border-bottom: 1px solid var(--gray-200);
     color: var(--color-text-tertiary);
     font-weight: var(--type-weight-medium);
     font-size: var(--type-meta-size);
     text-align: left;
     white-space: nowrap;
   }

   td {
     padding: 6px 10px;
     border-bottom: 1px solid var(--gray-100);
     font-size: var(--type-dense-size);
     vertical-align: middle;
   }

   tbody tr:hover td {
     background: var(--gray-25);
   }

   .cell-name b {
     display: block;
     font-weight: var(--type-weight-semibold);
   }

   .cell-name small {
     display: block;
     color: var(--color-text-tertiary);
     font-size: var(--type-meta-size);
   }

   .cell-limit {
     font-variant-numeric: tabular-nums;
     font-weight: var(--type-weight-semibold);
     color: var(--main-600, #4f46e5);
     white-space: nowrap;
   }

   .cell-unit {
     color: var(--color-text-tertiary);
     font-weight: var(--type-weight-regular);
     margin-left: 3px;
   }

   .cell-cond {
     display: flex;
     flex-direction: column;
     gap: 1px;
     font-size: var(--type-meta-size);
     color: var(--color-text-secondary);

     i {
       font-style: normal;
       color: var(--color-text-disabled);
       margin-right: 4px;
       font-size: var(--type-caption-size);
     }
   }
 }
 .candidate-reviewed { color: var(--success-700, #389e0d); font-size: var(--type-meta-size); }
 .candidate-empty { padding: 24px; border: 1px dashed var(--gray-200); border-radius: 8px; color: var(--color-text-tertiary); text-align: center; }
 .candidate-state { padding: 24px; color: var(--color-text-tertiary); text-align: center; }
@media (max-width: 900px) { .metric-strip { grid-template-columns: repeat(2, 1fr); } .metric-cell { border-bottom: 1px solid var(--gray-200); } }
</style>
