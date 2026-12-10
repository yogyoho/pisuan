<template>
  <div class="gov-master">
    <aside class="card fam-list queue-panel">
      <div class="fam-search">
        <input v-model="queueQuery" class="inp" placeholder="搜索标准号 / 标题…" />
      </div>
      <div class="queue-list">
        <button
          v-for="standard in visibleStandards"
          :key="standard.doc_code"
          class="fam-item"
          :class="{ on: selected?.doc_code === standard.doc_code }"
          @click="selectStandard(standard)"
        >
          <span
            v-if="(standard.indicator_summary?.candidate || 0) > 0"
            class="mini-dot"
            title="存在候选指标"
          ></span>
          <span class="fam-main">
            <span class="fam-name">{{ standard.doc_code }}</span>
            <span class="fam-sub">{{ standard.title }}</span>
          </span>
          <span
            class="pill status-pill"
            :class="standard.canonical_status === 'registered' ? 'pill-ok' : 'pill-warn'"
            title="登记状态"
          >
            {{ canonicalStatusLabel(standard.canonical_status) }}
          </span>
          <span
            class="fam-cnt num"
            style="color: var(--warn, #ea580c)"
            title="待专家核验的指标行 = 运营层候选 + 直连抽取候选(直连部分在「原文候选审查」抽屉核验)"
          >
            待核验 {{ (standard.indicator_summary?.candidate || 0) + (standard.direct_candidates || 0) }}
          </span>
        </button>
      </div>
      <div class="tbl-foot">
        显示 {{ visibleStandards.length }} / {{ standards.length }} 份 ·
        登记状态来自 canonical registry
      </div>
    </aside>

    <section v-if="selected" class="detail-panel">
      <div class="detail-head">
        <div>
          <h3>{{ selected.doc_code }}</h3>
          <p>{{ selected.title }}</p>
        </div>
        <div class="head-pills">
          <span class="pill" :class="domainClass(selected.domain)">
            {{ domainLabel(selected.domain) }}
          </span>
          <span class="pill" :class="canonicalClass(selected.canonical_status)">
            {{ canonicalStatusLabel(selected.canonical_status) }}
          </span>
        </div>
      </div>

      <div class="detail-summary">
        <div><small>结构限值行</small><b class="num">{{ selected.indicator_summary?.total || 0 }}</b></div>
        <div><small>权威</small><b class="num">{{ selected.indicator_summary?.authority || 0 }}</b></div>
        <div><small>已核验</small><b class="num">{{ selected.indicator_summary?.reviewed || 0 }}</b></div>
        <div>
          <small>待核验</small>
          <b
            class="num"
            :title="`运营层 ${selected.indicator_summary?.candidate || 0} + 直连抽取 ${selected.direct_candidates || 0}`"
          >{{ (selected.indicator_summary?.candidate || 0) + (selected.direct_candidates || 0) }}</b>
        </div>
        <div><small>条款 / 表</small><b class="num">{{ indicatorGroups.length }}</b></div>
        <div><small>种子行</small><b class="num">{{ seedRowCount }}</b></div>
      </div>

      <div class="detail-tabs">
        <div class="seg">
          <button :class="{ on: tab === 'indicators' }" @click="tab = 'indicators'">指标治理</button>
          <button :class="{ on: tab === 'sources' }" @click="tab = 'sources'">来源与登记</button>
        </div>
      </div>

      <div v-if="tab === 'indicators'" class="tab-body">
        <div v-if="actionMessage" class="action-message" :class="actionMessage.type">
          {{ actionMessage.text }}
        </div>
        <div
          v-if="reviewRow"
          class="review-backdrop"
          role="dialog"
          aria-modal="true"
          @click.self="closeReview"
        >
          <div class="review-modal">
            <header>
              <h4>{{ reviewActionLabel(reviewAction) }}</h4>
              <button class="review-close" type="button" :disabled="reviewBusy" @click="closeReview">✕</button>
            </header>
            <p class="review-context">
              {{ reviewRow.doc_code }} · {{ reviewRow.unit_no || '未编号' }} ·
              {{ reviewRow.pollutant || '—' }}
            </p>
            <div class="review-grid">
              <label><span>污染物</span><input v-model="reviewForm.pollutant" name="pollutant" type="text" :disabled="!reviewEditsValues" /></label>
              <label><span>计量口径</span><input v-model="reviewForm.metric" name="metric" type="text" :disabled="!reviewEditsValues" /></label>
              <label><span>限值</span><input v-model="reviewForm.limit_value" name="limit_value" type="number" step="any" :disabled="!reviewEditsValues" /></label>
              <label><span>单位</span><input v-model="reviewForm.unit" name="unit" type="text" :disabled="!reviewEditsValues" /></label>
              <label><span>条件</span><input v-model="reviewForm.condition" name="condition" type="text" :disabled="!reviewEditsValues" /></label>
              <label><span>类别</span><input v-model="reviewForm.category" name="category" type="text" :disabled="!reviewEditsValues" /></label>
              <label><span>周期</span><input v-model="reviewForm.period" name="period" type="text" :disabled="!reviewEditsValues" /></label>
              <label class="full"><span>审计说明</span><textarea v-model="reviewForm.note" name="note" rows="3" :disabled="reviewBusy"></textarea></label>
            </div>
            <p v-if="reviewError" class="review-error">{{ reviewError }}</p>
            <footer>
              <button class="review-cancel" type="button" :disabled="reviewBusy" @click="closeReview">取消</button>
              <button class="review-submit" type="button" :disabled="reviewBusy" @click="submitReview">
                {{ reviewBusy ? '提交中…' : '确认提交' }}
              </button>
            </footer>
          </div>
        </div>
        <div v-for="group in indicatorGroups" :key="group.key" class="unit-section">
          <div class="unit-head">
            <b>{{ group.unitNo || '未编号' }}</b>
            <span class="muted">{{ group.rows.length }} 行 · {{ sourceSummary(group) }}</span>
            <span class="pill" :class="unitStatusClass(group.state)">
              {{ unitStatusLabel(group.state) }}
            </span>
            <button
              class="unit-action"
              :disabled="group.state === 'verified_locked' || group.reviewableCount === 0 || busyGroups.has(group.key)"
              title="操作作用于整个条款 / 表单元"
              @click="setUnitVerification(group)"
            >
              {{ group.state === 'verified' ? '撤销核验' : '单元核验' }}
            </button>
          </div>
          <div class="indicator-grid">
            <article v-for="row in group.rows" :key="row.id" class="indicator-card">
              <div class="indicator-head">
                <span class="pollutant">{{ row.pollutant || '—' }}</span>
                <span class="pill" :class="layerClass(row.layer)">
                  {{ layerLabel(row.layer) }}
                </span>
              </div>
              <div class="limit-value num">
                {{ row.limit_value ?? '—' }}
                <small>{{ row.unit || '' }}</small>
              </div>
              <div class="indicator-meta">
                <span>{{ row.metric || '—' }}</span>
                <span v-if="row.condition">{{ row.condition }}</span>
                <span v-if="row.category">{{ row.category }}</span>
                <span v-if="row.period">{{ row.period }}</span>
              </div>
              <div class="provenance mono">
                {{ sourceLabel(row.source) }} · {{ row.unit_no || '未编号' }} ·
                <template v-if="row.source === 'pdf_direct'">原文直连锚点(表内)</template>
                <template v-else>{{ row.provenance?.chunk_id || '无 chunk 锚点' }}</template>
              </div>
              <div class="row-actions">
                <button
                  v-if="canReview(row) && row.conflict_state !== 'unresolved'"
                  class="row-action"
                  @click="openReview(row, 'confirm')"
                >
                  {{ reviewActionLabel('confirm') }}
                </button>
                <button
                  v-if="canReview(row) && row.conflict_state !== 'unresolved'"
                  class="row-action"
                  @click="openReview(row, 'modify')"
                >
                  {{ reviewActionLabel('modify') }}
                </button>
                <button
                  v-if="canReview(row)"
                  class="row-action danger"
                  @click="openReview(row, 'discard')"
                >
                  {{ reviewActionLabel('discard') }}
                </button>
                <button
                  v-if="canReview(row) && row.conflict_state === 'unresolved'"
                  class="row-action primary"
                  @click="openReview(row, 'resolve_conflict')"
                >
                  {{ reviewActionLabel('resolve_conflict') }}
                </button>
              </div>
              <div v-if="row.review_state === 'discarded'" class="row-audit">
                已丢弃 · {{ row.discarded_by || '—' }} ·
                {{ row.discarded_at || '—' }}
              </div>
            </article>
          </div>
        </div>
        <div v-if="!indicatorGroups.length" class="empty-inline">
          该标准暂无限值行；可在规范库加工页重新加工，或在标准限值库手工补录。
        </div>
      </div>

      <div v-else class="tab-body">
        <div class="source-grid">
          <div class="source-card">
            <div class="source-title">文件注册投影</div>
            <div class="source-line"><span>Owner</span><b>{{ sourceOwnerLabel(selected.registry?.owner) }}</b></div>
            <div class="source-line"><span>路径</span><b class="mono">{{ selected.registry?.path }}</b></div>
            <div class="source-line"><span>分级</span><b>{{ tierLabel(selected.registry?.tier) }}</b></div>
            <div class="source-line"><span>门禁</span><b>{{ verificationLabel(selected.registry?.needs_verification) }}</b></div>
          </div>
          <div class="source-card">
            <div class="source-title">标准登记表</div>
            <div class="source-line"><span>状态</span><span class="pill" :class="canonicalClass(selected.canonical_status)">{{ canonicalStatusLabel(selected.canonical_status) }}</span></div>
            <div class="source-line"><span>批次</span><b class="mono">{{ selected.canonical?.source_batch_id || '—' }}</b></div>
            <div class="source-line"><span>时间</span><b>{{ selected.canonical?.imported_at || selected.canonical?.updated_at || '—' }}</b></div>
          </div>
          <div class="source-card">
            <div class="source-title">PostgreSQL 限值行</div>
            <div class="source-line"><span>Owner</span><b>{{ sourceOwnerLabel('postgres') }}</b></div>
            <div class="source-line"><span>表</span><b class="mono">standard_indicators</b></div>
            <div class="source-line"><span>行数</span><b class="num">{{ selected.indicator_summary?.total || 0 }}</b></div>
          </div>
        </div>
        <div v-if="selected.limit_tables.length" class="limit-tables">
          <div v-for="table in selected.limit_tables" :key="table.key" class="table-row">
            <b class="mono">{{ table.key }}</b>
            <span>{{ table.desc || '—' }}</span>
            <span class="num">{{ table.seed_row_count }} 个种子行</span>
            <span class="pill" :class="table.needs_verification ? 'pill-warn' : 'pill-ok'">
              {{ verificationLabel(table.needs_verification) }}
            </span>
          </div>
        </div>
      </div>
    </section>

    <section v-else class="detail-panel empty-panel">
      <div class="empty-inline">请选择左侧标准</div>
    </section>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { regulationLibraryApi } from '@/apis/regulation_library_api'
import {
  STANDARD_GOVERNANCE_LABELS,
  standardGovernanceLabel,
  standardGovernanceVerification
} from '@/modules/standard-governance/model/standardGovernance'

const props = defineProps({
  standards: { type: Array, default: () => [] }
})

const emit = defineEmits(['reload'])

const selectedCode = ref('')
const tab = ref('indicators')
const queueQuery = ref('')
const busyGroups = reactive(new Set())
const actionMessage = ref(null)
const reviewRow = ref(null)
const reviewAction = ref('')
const reviewBusy = ref(false)
const reviewError = ref('')
const reviewForm = reactive({
  pollutant: '',
  metric: '',
  limit_value: '',
  unit: '',
  condition: '',
  category: '',
  period: '',
  note: ''
})

const REVIEW_FIELDS = [
  'pollutant',
  'metric',
  'limit_value',
  'unit',
  'condition',
  'category',
  'period'
]

const selected = computed(() =>
  props.standards.find(item => item.doc_code === selectedCode.value) || props.standards[0] || null
)

const visibleStandards = computed(() => {
  const keyword = queueQuery.value.trim().toLowerCase()
  if (!keyword) return props.standards
  return props.standards.filter(
    item =>
      item.doc_code.toLowerCase().includes(keyword) ||
      item.title.toLowerCase().includes(keyword)
  )
})

const domainLabel = key => standardGovernanceLabel(STANDARD_GOVERNANCE_LABELS.domains, key)
const sourceLabel = key => standardGovernanceLabel(STANDARD_GOVERNANCE_LABELS.rowSources, key)
const layerLabel = key => standardGovernanceLabel(STANDARD_GOVERNANCE_LABELS.layers, key)
const tierLabel = key => standardGovernanceLabel(STANDARD_GOVERNANCE_LABELS.tierTypes, key)
const sourceOwnerLabel = key => standardGovernanceLabel(STANDARD_GOVERNANCE_LABELS.sourceOwners, key)
const canonicalStatusLabel = key =>
  standardGovernanceLabel(STANDARD_GOVERNANCE_LABELS.canonicalStatuses, key)
const verificationLabel = needsVerification =>
  standardGovernanceVerification(needsVerification)
const unitStatusLabel = state =>
  standardGovernanceLabel(STANDARD_GOVERNANCE_LABELS.unitStates, state)
const reviewActionLabel = action =>
  standardGovernanceLabel(STANDARD_GOVERNANCE_LABELS.reviewActions, action, '行级治理')

const domainClass = domain => (domain === 'eia' ? 'pill-main' : 'pill-gray')
const canonicalClass = status => (status === 'registered' ? 'pill-ok' : 'pill-warn')
const layerClass = layer => ({
  authority: 'pill-ok',
  reviewed: 'pill-main',
  candidate: 'pill-orange',
  conflict: 'pill-violet',
  discarded: 'pill-gray'
}[layer] || 'pill-gray')
const unitStatusClass = state => ({
  verified: 'pill-ok',
  mixed: 'pill-main',
  pending: 'pill-orange',
  verified_locked: 'pill-gray'
}[state] || 'pill-gray')

const indicatorGroups = computed(() => {
  const groups = new Map()
  for (const row of selected.value?.indicators || []) {
    const unitNo = row.unit_no || ''
    const key = unitNo || '__blank__'
    if (!groups.has(key)) {
      groups.set(key, { key, unitNo, rows: [] })
    }
    groups.get(key).rows.push(row)
  }

  return Array.from(groups.values()).map(group => {
    const reviewableRows = group.rows.filter(row => !['conflict', 'discarded'].includes(row.layer))
    const verified = reviewableRows.length > 0 && reviewableRows.every(row => Boolean(row.verified_at))
    const pending = reviewableRows.some(row => !row.verified_at)
    const allEnrich = group.rows.every(row => row.source === 'enrich')
    const state = !reviewableRows.length
      ? 'mixed'
      : verified ? (allEnrich ? 'verified' : 'verified_locked') : pending ? 'pending' : 'mixed'
    const sortedRows = [...group.rows].sort((left, right) => {
      const rank = { authority: 0, reviewed: 1, candidate: 2, conflict: 3, discarded: 4 }
      return (rank[left.layer] ?? 99) - (rank[right.layer] ?? 99)
    })
    return { ...group, rows: sortedRows, verified, state, reviewableCount: reviewableRows.length }
  })
})

const seedRowCount = computed(() =>
  selected.value?.limit_tables?.reduce((sum, table) => sum + table.seed_row_count, 0) || 0
)

function selectStandard(standard) {
  selectedCode.value = standard.doc_code
  actionMessage.value = null
}

function sourceSummary(group) {
  const counts = new Map()
  for (const row of group.rows) {
    const label = sourceLabel(row.source)
    counts.set(label, (counts.get(label) || 0) + 1)
  }
  return Array.from(counts.entries()).map(([label, count]) => `${label} ${count}`).join(' · ')
}

function canReview(row) {
  return row.source === 'enrich' && ['candidate', 'conflict'].includes(row.layer) && row.review_state !== 'discarded'
}

function openReview(row, action) {
  reviewRow.value = row
  reviewAction.value = action
  reviewError.value = ''
  REVIEW_FIELDS.forEach(field => {
    reviewForm[field] = row[field] ?? ''
  })
  reviewForm.note = ''
}

function closeReview() {
  if (reviewBusy.value) return
  reviewRow.value = null
  reviewAction.value = ''
  reviewError.value = ''
}

const reviewEditsValues = computed(() =>
  ['modify', 'resolve_conflict'].includes(reviewAction.value)
)

function changedReviewUpdates() {
  if (!reviewRow.value) return {}
  return REVIEW_FIELDS.reduce((updates, field) => {
    const before = String(reviewRow.value[field] ?? '').trim()
    const after = String(reviewForm[field] ?? '').trim()
    if (before === after) return updates
    updates[field] = field === 'limit_value' ? Number(after) : after
    return updates
  }, {})
}

async function submitReview() {
  if (!reviewRow.value || reviewBusy.value) return
  const note = reviewForm.note.trim()
  const enteredLimit = String(reviewForm.limit_value ?? '').trim()
  const originalLimit = String(reviewRow.value.limit_value ?? '').trim()
  const updates = changedReviewUpdates()
  reviewError.value = ''

  if (reviewAction.value === 'discard' && !note) {
    reviewError.value = '丢弃候选时必须填写审计说明'
    return
  }
  if (['modify', 'resolve_conflict'].includes(reviewAction.value) && !Object.keys(updates).length) {
    reviewError.value = '修改后核验必须至少修改一个字段'
    return
  }
  if (
    ['modify', 'resolve_conflict'].includes(reviewAction.value) &&
    enteredLimit !== originalLimit &&
    (!enteredLimit || !Number.isFinite(Number(enteredLimit)))
  ) {
    reviewError.value = '限值必须是有限数字'
    return
  }

  reviewBusy.value = true
  try {
    await regulationLibraryApi.reviewIndicator(reviewRow.value.id, {
      action: reviewAction.value,
      updates,
      note
    })
    const messagePrefix = standardGovernanceLabel(
      STANDARD_GOVERNANCE_LABELS.reviewResults,
      reviewAction.value,
      '已提交'
    )
    actionMessage.value = { type: 'success', text: `${messagePrefix} ${reviewRow.value.pollutant || '候选指标'}` }
    reviewRow.value = null
    reviewAction.value = ''
    emit('reload')
  } catch (error) {
    reviewError.value = error.message || '行级治理操作失败'
  } finally {
    reviewBusy.value = false
  }
}

async function setUnitVerification(group) {
  if (!selected.value || busyGroups.has(group.key)) return
  const shouldVerify = group.state !== 'verified'
  busyGroups.add(group.key)
  actionMessage.value = null
  try {
    const result = shouldVerify
      ? await regulationLibraryApi.verifyUnit(selected.value.doc_code, group.unitNo)
      : await regulationLibraryApi.unverifyUnit(selected.value.doc_code, group.unitNo)
    actionMessage.value = {
      type: 'success',
      text: `已${shouldVerify ? '核验' : '撤销核验'} ${selected.value.doc_code} · ${group.unitNo || '未编号'} ${result.updated || 0} 行`
    }
    emit('reload')
  } catch (error) {
    actionMessage.value = { type: 'error', text: error.message || '单元核验操作失败' }
  } finally {
    busyGroups.delete(group.key)
  }
}

watch(() => props.standards, () => {
  if (selectedCode.value && !props.standards.some(item => item.doc_code === selectedCode.value)) {
    selectedCode.value = props.standards[0]?.doc_code || ''
  }
})
</script>

<style lang="less" scoped>
.gov-master {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  gap: 12px;
  align-items: start;
}
.queue-panel,
.detail-panel {
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-0);
  overflow: hidden;
}
/* 主体面板内的左右分栏不再叠加圆角外框，与上方统计带保持方角 */
.gov-master .queue-panel,
.gov-master .detail-panel {
  border-radius: 0;
}
.queue-panel.fam-list { max-height: 700px; display: flex; flex-direction: column; }
.queue-panel.fam-list,
.queue-panel.fam-list .fam-item { text-align: left; }
.queue-list { flex: 1; overflow-y: auto; }
/* 按钮元素需显式重置默认边框/底色并占满面板宽度（button 的 display:flex 表现为行内级，
   不占满宽会导致各行分隔线长短不一）；并在同特异性下复述 fam 配方的悬停与选中态
   （scoped 属性会抬高特异性，不复述则 hover 灰底与选中 indigo 底被压掉） */
.queue-panel .fam-item {
  appearance: none;
  width: 100%;
  border: none;
  border-bottom: 1px solid var(--gray-100);
  background: var(--gray-0);
  font-family: inherit;

  &:hover { background: var(--gray-50); }

  &.on { background: var(--main-50); box-shadow: inset 2px 0 0 var(--main-500); }
}
.fam-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.fam-main .fam-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fam-sub {
  margin-top: 1px;
  color: var(--color-text-tertiary);
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.detail-head {
  display: flex; align-items: center; gap: 12px; padding: 13px 16px;
  border-bottom: 1px solid var(--gray-200);
  h3 { margin: 0; font-size: var(--type-section-size); font-weight: var(--type-weight-semibold); }
  p { margin: 2px 0 0; font-size: var(--type-meta-size); color: var(--color-text-secondary); }
  .head-pills { margin-left: auto; display: flex; gap: 6px; }
}
.detail-summary {
  display: grid; grid-template-columns: repeat(6, 1fr); border-bottom: 1px solid var(--gray-200);
  > div { padding: 10px 14px; border-right: 1px solid var(--gray-150); &:last-child { border-right: 0; } }
  small { display: block; font-size: var(--type-caption-size); font-weight: var(--type-weight-medium); color: var(--color-text-tertiary); }
  b { font-size: var(--type-section-size); font-weight: var(--type-weight-semibold); }
}
.detail-tabs {
  display: flex; align-items: center; padding: 8px 12px; border-bottom: 1px solid var(--gray-200);
}
.tab-body { padding: 14px 16px 20px; min-height: 420px; }
.action-message { margin-bottom: 10px; padding: 8px 11px; border-radius: 6px; font-size: 12px; &.success { color: var(--success-700, #389e0d); background: var(--success-50, #e6f7e6); } &.error { color: var(--error-700, #cf1322); background: var(--error-50, #fff2f0); } }
.unit-section { margin-bottom: 18px; }
.unit-head {
  display: flex; align-items: center; gap: 8px; margin-bottom: 9px; font-size: 13px;
  .muted { color: var(--gray-500); font-size: 12px; margin-right: auto; }
}
.unit-action {
  height: 26px; padding: 0 9px; border: 1px solid var(--gray-200); border-radius: 5px;
  color: var(--main-600, #4f46e5); background: var(--gray-0); &:hover:not(:disabled) { border-color: var(--main-400, #818cf8); }
  &:disabled { opacity: .45; cursor: not-allowed; }
}
.review-backdrop {
  position: fixed; inset: 0; z-index: 120; display: grid; place-items: center; padding: 24px;
  background: rgba(15, 23, 42, .48); backdrop-filter: blur(3px);
}
.review-modal {
  width: min(720px, 100%); max-height: min(86vh, 680px); overflow: auto;
  padding: 18px; border: 1px solid var(--gray-150); border-radius: 12px;
  box-shadow: 0 22px 60px rgba(15, 23, 42, .24); background: var(--gray-0);
  header { display: flex; align-items: center; margin-bottom: 8px; h4 { margin: 0; font-size: var(--type-section-size); font-weight: var(--type-weight-semibold); } }
  .review-close {
    width: 26px; height: 26px; margin-left: auto; border: 1px solid var(--gray-200); border-radius: 6px;
    color: var(--gray-600); background: var(--gray-0);
    &:hover:not(:disabled) { color: var(--gray-800); background: var(--gray-50); }
  }
  .review-context { margin: 0 0 14px; color: var(--gray-500); font-size: 12px; }
}
.review-grid {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;
  label { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--gray-600); }
  .full { grid-column: 1 / -1; }
  input, textarea {
    min-height: 32px; padding: 7px 10px; border: 1px solid var(--gray-200); border-radius: 7px;
    color: var(--gray-900); background: var(--gray-0); font-size: 13px;
    &:focus { border-color: var(--main-400, #818cf8); box-shadow: 0 0 0 3px var(--main-50, #eef2ff); outline: none; }
    &:disabled { color: var(--gray-500); background: var(--gray-25); cursor: not-allowed; }
  }
  textarea { resize: vertical; line-height: 1.5; }
}
.review-error { margin: 10px 0 0; padding: 8px 10px; border-radius: 6px; color: var(--error-700, #cf1322); background: var(--error-50, #fff2f0); font-size: 12px; }
.review-modal footer { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px;
  button { min-width: 76px; height: 32px; padding: 0 12px; border-radius: 7px; font-size: 13px; }
  .review-cancel { border: 1px solid var(--gray-200); color: var(--gray-600); background: var(--gray-0); }
  .review-submit { border: 0; color: #fff; background: var(--main-600, #4f46e5); }
  button:disabled { opacity: .55; cursor: not-allowed; }
}
.indicator-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 9px; }
.indicator-card {
  border: 1px solid var(--gray-200); border-radius: 7px; padding: 11px 13px;
  background: var(--gray-0); transition: border-color .15s;
  &:hover { border-color: var(--main-400, #818cf8); }
}
.indicator-head { display: flex; align-items: center; gap: 8px; .pollutant { font-weight: 600; margin-right: auto; } }
.limit-value { margin: 5px 0 4px; font-size: var(--type-section-size); font-weight: var(--type-weight-semibold); small { font-size: var(--type-meta-size); font-weight: var(--type-weight-regular); color: var(--color-text-secondary); } }
.indicator-meta { display: flex; flex-direction: column; gap: 2px; font-size: 12px; color: var(--gray-600); }
.provenance { margin-top: 7px; padding-top: 7px; border-top: 1px dashed var(--gray-150); color: var(--gray-500); font-size: 11px; }
.source-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-bottom: 14px; }
.source-card {
  padding: 11px 13px; border: 1px solid var(--hairline, var(--gray-200)); border-radius: 6px; background: var(--gray-25);
  .source-title { margin-bottom: 6px; font-size: 12px; font-weight: 600; }
}
.source-line { display: flex; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--gray-600); & + .source-line { margin-top: 4px; } }
.limit-tables { border: 1px solid var(--gray-200); border-radius: 6px; overflow: hidden; }
.table-row {
  display: grid; grid-template-columns: 220px minmax(0, 1fr) 100px 110px; gap: 10px;
  padding: 9px 13px; align-items: center; font-size: 12px;
  & + .table-row { border-top: 1px solid var(--gray-100); }
}
.empty-panel { min-height: 420px; display: grid; place-items: center; }
.empty-inline { padding: 24px; border: 1px dashed var(--gray-200); border-radius: 6px; color: var(--gray-500); font-size: 12px; text-align: center; }
@media (max-width: 1100px) {
  .gov-master { grid-template-columns: 1fr; }
  .queue-panel { max-height: 340px; }
  .detail-summary { grid-template-columns: repeat(3, 1fr); > div:nth-child(3n) { border-right: 0; } }
  .source-grid { grid-template-columns: 1fr; }
  .review-grid { grid-template-columns: 1fr; }
}
</style>

<style lang="less" src="@/modules/factory-core/ui/factory-ui.less"></style>
