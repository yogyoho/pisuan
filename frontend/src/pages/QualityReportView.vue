<template>
  <div class="ewp quality-report">
    <div class="page-head">
      <div class="ph-icon"><FileSearch :size="18" /></div>
      <div>
        <h2>质量诊断报告</h2>
        <div class="ph-sub">
          标准规范库直连抽取质量：覆盖度 / 限值表识别 / 候选审核进度与问题清单
          <template v-if="report"> · 生成于 {{ formatTime(report.generated_at) }}</template>
        </div>
      </div>
      <div class="ph-actions">
        <button class="btn btn-sec btn-sm" :disabled="loading" @click="load">
          <RefreshCw :size="14" />{{ loading ? '刷新中…' : '刷新' }}
        </button>
        <button class="btn btn-pri btn-sm" :disabled="!report" @click="exportReport">导出报告</button>
      </div>
    </div>

    <a-alert v-if="error" type="error" show-icon :message="error" class="qr-alert" />

    <div v-if="report" class="qr-body">
      <div class="kpi-strip">
        <div class="kpi">
          <span class="kpi-label">文档覆盖</span>
          <span class="kpi-value">
            {{ report.summary.extracted_documents }}<small>/ {{ report.summary.documents }}</small>
            <em>{{ pct(report.summary.document_coverage) }}</em>
          </span>
        </div>
        <div class="kpi">
          <span class="kpi-label">限值表覆盖</span>
          <span class="kpi-value">
            {{ report.summary.limit_tables }}<small>/ {{ report.summary.table_candidates }}</small>
            <em>{{ pct(report.summary.limit_table_coverage) }}</em>
          </span>
        </div>
        <div class="kpi">
          <span class="kpi-label">已核验比例</span>
          <span class="kpi-value">
            {{ report.summary.published }}<small>/ {{ report.summary.indicator_candidates }}</small>
            <em>{{ pct(report.summary.verified_ratio) }}</em>
          </span>
        </div>
        <div class="kpi" :class="{ warn: report.summary.stale_candidates > 0 }">
          <span class="kpi-label">长期未核验候选</span>
          <span class="kpi-value">{{ report.summary.stale_candidates }}</span>
        </div>
        <div class="kpi" :class="{ warn: report.summary.doc_code_conflicts > 0 }">
          <span class="kpi-label">doc_code 冲突</span>
          <span class="kpi-value">{{ report.summary.doc_code_conflicts }}</span>
        </div>
      </div>

      <div class="issue-group">
        <div class="issue-head">
          <h3>未抽取文档（{{ report.issues.not_extracted_docs.length }}）</h3>
          <a-button size="small" @click="goLibrary()">去抽取</a-button>
        </div>
        <ul v-if="report.issues.not_extracted_docs.length" class="issue-list">
          <li v-for="item in report.issues.not_extracted_docs" :key="item.file_id">
            <span :title="item.filename">{{ item.filename }}</span>
          </li>
        </ul>
        <div v-else class="issue-empty">全部文档均已抽取 ✓</div>
      </div>

      <div class="issue-group">
        <div class="issue-head">
          <h3>抽取失败 / 冲突文档（{{ report.issues.failed_docs.length }}）</h3>
        </div>
        <ul v-if="report.issues.failed_docs.length" class="issue-list">
          <li v-for="item in report.issues.failed_docs" :key="item.file_id">
            <span class="issue-name" :title="item.filename">{{ item.filename }}</span>
            <span class="pill pill-err pill-sm">{{ regulationStatusLabel(item.status) }}</span>
            <span class="issue-sub" :title="item.error_message">{{ item.error_message || '—' }}</span>
          </li>
        </ul>
        <div v-else class="issue-empty">无失败 / 冲突文档 ✓</div>
      </div>

      <div class="issue-group">
        <div class="issue-head">
          <h3>未识别为限值表的候选（{{ report.issues.unclassified_tables.length }}）</h3>
          <a-button size="small" @click="goGovernance()">进入标准限值治理</a-button>
        </div>
        <ul v-if="report.issues.unclassified_tables.length" class="issue-list">
          <li v-for="(item, index) in report.issues.unclassified_tables" :key="index">
            <span class="pill pill-main pill-sm mono">{{ item.doc_code }}</span>
            <span class="mono">{{ item.unit_no }}</span>
            <span class="issue-sub">{{ item.title || '—' }} · {{ item.row_count }} 行 · {{ regulationTableRoleLabel(item.table_role) }}</span>
          </li>
        </ul>
        <div v-else class="issue-empty">全部表格候选均已识别 ✓</div>
      </div>

      <div class="issue-group">
        <div class="issue-head">
          <h3>长期未核验候选 · 超 {{ report.stale_candidate_days }} 天（{{ report.issues.stale_candidates.length }}）</h3>
          <a-button size="small" @click="goGovernance()">进入核验</a-button>
        </div>
        <ul v-if="report.issues.stale_candidates.length" class="issue-list">
          <li v-for="item in report.issues.stale_candidates" :key="item.candidate_id">
            <span class="pill pill-main pill-sm mono">{{ item.doc_code }}</span>
            <span>{{ item.pollutant }} · {{ item.metric }}</span>
            <span class="issue-sub">{{ formatTime(item.created_at) }}</span>
          </li>
        </ul>
        <div v-else class="issue-empty">无超过 {{ report.stale_candidate_days }} 天未核验的候选 ✓</div>
      </div>

      <div class="issue-group">
        <div class="issue-head">
          <h3>doc_code 冲突（{{ report.issues.doc_code_conflicts.length }}）</h3>
        </div>
        <ul v-if="report.issues.doc_code_conflicts.length" class="issue-list">
          <li v-for="item in report.issues.doc_code_conflicts" :key="item.doc_code">
            <span class="pill pill-err pill-sm mono">{{ item.doc_code }}</span>
            <span class="issue-sub" :title="item.files.join('、')">{{ item.files.join('、') }}</span>
          </li>
        </ul>
        <div v-else class="issue-empty">无 doc_code 冲突 ✓</div>
      </div>
    </div>

    <div v-else-if="!loading && !error" class="qr-empty">
      <a-empty description="暂无质量诊断数据" />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { FileSearch, RefreshCw } from '@lucide/vue'
import { regulationApi } from '@/apis/regulation-library'
import { regulationStatusLabel, regulationTableRoleLabel } from '@/modules/regulation-library/model/regulationLibrary'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const error = ref('')
const report = ref(null)

const kbId = computed(() => String(route.query.kb_id || ''))

const load = async () => {
  loading.value = true
  error.value = ''
  try {
    report.value = await regulationApi.getQualityReport()
  } catch (e) {
    error.value = e.message || '质量诊断报告加载失败'
  } finally {
    loading.value = false
  }
}

const pct = (ratio) => `${Math.round((ratio || 0) * 100)}%`

const formatTime = (value) => {
  if (!value) return '—'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

// 从抽屉/列表跳转时未带 kb_id：报告接口读全局绑定，无需显式传递
const goLibrary = () => {
  const query = kbId.value ? { kb_id: kbId.value } : {}
  router.push({ path: '/domain-factory/general/regulation-library', query })
}

const goGovernance = () => {
  router.push({ path: '/domain-factory/general/standard-governance' })
}

const exportReport = () => {
  if (!report.value) return
  const blob = new Blob([JSON.stringify(report.value, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `quality-report-${new Date().toISOString().slice(0, 10)}.json`
  link.click()
  URL.revokeObjectURL(url)
}

onMounted(() => {
  load()
})
</script>

<style lang="less" scoped>
.qr-alert {
  margin-bottom: 14px;
}

.qr-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.kpi-strip {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
}

.kpi {
  padding: 12px 14px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-0);

  &.warn {
    border-color: var(--color-warning-100);
    background: var(--color-warning-10);
  }

  .kpi-label {
    display: block;
    margin-bottom: 4px;
    color: var(--color-text-tertiary);
    font-size: var(--type-meta-size);
    font-weight: var(--type-weight-medium);
  }

  .kpi-value {
    display: flex;
    align-items: baseline;
    gap: 4px;
    color: var(--color-text);
    font-size: var(--type-page-size);
    font-weight: var(--type-weight-semibold);
    font-variant-numeric: tabular-nums;

    small {
      color: var(--color-text-tertiary);
      font-size: var(--type-meta-size);
      font-weight: var(--type-weight-regular);
    }

    em {
      margin-left: auto;
      color: var(--main-600);
      font-size: var(--type-dense-size);
      font-style: normal;
    }
  }

  &.warn .kpi-value {
    color: var(--color-warning-700);
  }
}

.issue-group {
  padding: 14px 16px;
  border: 1px solid var(--gray-200);
  border-radius: 10px;
  background: var(--gray-0);
}

.issue-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;

  h3 {
    margin: 0;
    font-size: var(--type-card-size);
    font-weight: var(--type-weight-semibold);
  }
}

.issue-list {
  margin: 0;
  padding: 0;
  list-style: none;
  max-height: 260px;
  overflow: auto;

  li {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 0;
    border-bottom: 1px solid var(--gray-100);
    font-size: var(--type-dense-size);

    &:last-child {
      border-bottom: none;
    }
  }

  .issue-name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .issue-sub {
    margin-left: auto;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--color-text-tertiary);
    font-size: var(--type-meta-size);
  }
}

.issue-empty {
  padding: 8px 0;
  color: var(--color-text-tertiary);
  font-size: var(--type-dense-size);
}

.qr-empty {
  padding: 60px 0;
}
</style>

<style lang="less" src="@/modules/factory-core/ui/factory-ui.less"></style>
