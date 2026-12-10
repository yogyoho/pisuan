<template>
  <div class="template-graph-section">
    <div class="graph-toolbar">
      <a-radio-group v-model:value="scope" button-style="solid" size="small" @change="onScopeChange">
        <a-radio-button value="all">全部</a-radio-button>
        <a-radio-button value="std">标准种子</a-radio-button>
        <a-radio-button value="corpus">语料产物</a-radio-button>
      </a-radio-group>

      <a-select
        v-if="scope !== 'std'"
        v-model:value="selectedScopeKey"
        size="small"
        class="scope-select"
        :options="scopeOptions"
        @change="loadGraph"
      />

      <a-tooltip title="按当前范围重新加载图谱">
        <a-button size="small" :loading="loading" @click="loadGraph">
          <template #icon><RotateCw :size="14" /></template>
          刷新
        </a-button>
      </a-tooltip>

      <span class="graph-stats">{{ statsText }}</span>
    </div>

    <!-- 查询/验证工具栏 -->
    <div class="graph-toolbar graph-toolbar-query">
      <div class="search-wrap">
        <a-input
          v-model:value="searchQuery"
          size="small"
          class="search-input"
          placeholder="搜索章节/段落要点/模板/槽位/法规名称或 ID"
          allow-clear
        >
          <template #prefix><Search :size="14" /></template>
        </a-input>
        <!-- 搜索命中下拉：点击定位到该节点的邻域 -->
        <div v-if="searchMatchesOpen && searchMatches.length" class="search-dropdown">
          <div
            v-for="m in searchMatches"
            :key="m.id"
            class="search-item"
            @click="focusOn(m)"
          >
            <a-tag class="match-type" :bordered="false">{{ typeLabel(m.type) }}</a-tag>
            <span class="match-name">{{ m.name }}</span>
            <span class="match-id">{{ shortId(m.id) }}</span>
          </div>
          <div v-if="searchMatches.length >= 50" class="search-item search-cap">命中超过 50 条，仅显示前 50</div>
        </div>
      </div>

      <a-select
        v-model:value="selectedTypes"
        size="small"
        class="types-select"
        mode="multiple"
        :max-tag-count="2"
        :options="typeOptions"
        placeholder="节点类型（全部）"
        :dropdown-match-select-width="false"
        @change="loadGraph"
      />

      <a-select
        v-model:value="qualityCheck"
        size="small"
        class="quality-select"
        :options="qualityOptions"
        placeholder="质量检查"
        :dropdown-match-select-width="false"
        allow-clear
        @change="loadGraph"
      />
    </div>

    <a-alert
      v-if="truncated"
      class="graph-warning"
      type="warning"
      show-icon
      message="图谱已截断"
      description="当前视图达到节点上限，请缩小归属范围后查看，或提高后端 max_nodes。"
    />

    <!-- 数据质量检查面板 -->
    <div v-if="qualityCheck" class="quality-panel">
      <div v-for="item in qualityIssues" :key="item.check" class="quality-row">
        <template v-if="item.check === qualityCheck">
          <span class="quality-label">{{ item.label }}</span>
          <a-badge
            :count="item.count"
            :number-style="{ backgroundColor: item.count > 0 ? '#faad14' : '#52c41a' }"
          />
          <span class="quality-scope" v-if="item.std_count !== undefined">
            std {{ item.std_count }} / 语料 {{ item.corpus_count }}
          </span>
          <div class="quality-ids">
            <a-tag
              v-for="id in item.node_ids"
              :key="id"
              class="quality-id-tag"
              @click="focusOn({ id, name: id })"
            >
              {{ shortId(id) }}
            </a-tag>
            <span v-if="!item.node_ids.length && item.count === 0" class="quality-ok">✓ 通过</span>
          </div>
        </template>
      </div>
    </div>

    <div class="graph-body">
      <!-- 聚焦模式面包屑 -->
      <div v-if="focusNode" class="focus-breadcrumb">
        <span class="focus-label">聚焦</span>
        <span class="focus-name">{{ focusNode.name || focusNode.id }}</span>
        <a-select v-model:value="focusDepth" size="micro" class="focus-depth" @change="loadGraph">
          <a-select-option :value="1">1 跳</a-select-option>
          <a-select-option :value="2">2 跳</a-select-option>
          <a-select-option :value="3">3 跳</a-select-option>
        </a-select>
        <a-button size="micro" @click="clearFocus">返回全景</a-button>
      </div>

      <GraphCanvas
        v-if="graphData.nodes.length"
        :graph-data="graphData"
        label-field="name"
        @node-click="handleNodeClick"
      />
      <div v-else class="graph-placeholder">
        <a-empty :description="error || '暂无模板图谱数据'">
          <a-button v-if="error" size="small" @click="loadGraph">重试</a-button>
        </a-empty>
      </div>
      <div v-if="loading" class="graph-loading">
        <a-spin />
      </div>
    </div>

    <a-drawer v-model:open="drawerOpen" title="节点详情" width="440">
      <template v-if="selectedNode">
        <div class="drawer-heading">
          <a-tag :color="selectedNode.properties?.is_std ? 'blue' : 'green'">
            {{ selectedNode.properties?.is_std ? '标准种子' : '语料产物' }}
          </a-tag>
          <span class="drawer-type">{{ typeLabel(selectedNode.type) }}</span>
        </div>

        <a-descriptions :column="1" size="small" bordered>
          <a-descriptions-item label="ID">
            <span class="detail-value">{{ selectedNode.id }}</span>
          </a-descriptions-item>
          <a-descriptions-item v-if="selectedNode.properties?.kb_id" label="知识库">
            <span class="detail-value">{{ selectedNode.properties.kb_id }}</span>
          </a-descriptions-item>
          <a-descriptions-item v-if="selectedNode.properties?.attribution" label="归属键">
            <span class="detail-value">{{ selectedNode.properties.attribution }}</span>
          </a-descriptions-item>
          <a-descriptions-item v-for="item in detailRows" :key="item.label" :label="item.label">
            <span class="detail-value">{{ item.value }}</span>
          </a-descriptions-item>
        </a-descriptions>

        <a-button
          block
          class="drawer-action"
          @click="focusOn(selectedNode); drawerOpen = false"
        >
          查看关联（邻域聚焦）
        </a-button>
        <a-button
          v-if="canOpenChapter"
          type="primary"
          block
          class="drawer-action"
          @click="openChapter"
        >
          在结构编辑中打开
        </a-button>
      </template>
    </a-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { RotateCw, Search } from '@lucide/vue'
import GraphCanvas from '@/modules/knowledge/ui/GraphCanvas.vue'
import { domainFactoryApi } from '@/apis/domain_factory_api'

const props = defineProps({
  reportType: { type: String, default: 'eia_report' }
})
const emit = defineEmits(['open-chapter'])

const route = useRoute()
const router = useRouter()

const scope = ref('corpus')
const selectedScopeKey = ref('')
const availableScopes = ref([])
const graphData = ref({ nodes: [], edges: [] })
const stats = ref({})
const truncated = ref(false)
const loading = ref(false)
const error = ref('')
const drawerOpen = ref(false)
const selectedNode = ref(null)

// 查询/验证状态
const searchQuery = ref('')
const searchMatches = ref([])
const selectedTypes = ref([])
const qualityCheck = ref('')
const qualityIssues = ref([])
const focusNode = ref(null)
const focusDepth = ref(2)

const TYPE_OPTIONS = [
  { value: 'chapter', label: '章节' },
  { value: 'role', label: '段落要点' },
  { value: 'template', label: '模板' },
  { value: 'slot', label: '槽位' },
  { value: 'entity', label: '实体' },
  { value: 'legal_ref', label: '法规' },
  { value: 'document', label: '文档' }
]
const QUALITY_OPTIONS = [
  { value: 'chapters_missing_purpose', label: '章节缺编写目的' },
  { value: 'roles_without_realization', label: '段落要点无关联模板' },
  { value: 'templates_without_slots', label: '模板无槽位' },
  { value: 'slots_without_entity', label: '槽位未绑定实体' },
  { value: 'orphan_nodes', label: '孤立节点' },
  { value: 'std_corpus_conflict', label: 'std/语料身份冲突' }
]
const TYPE_LABELS = Object.fromEntries(TYPE_OPTIONS.map((o) => [o.value, o.label]))

const typeOptions = TYPE_OPTIONS
const qualityOptions = QUALITY_OPTIONS
const typeLabel = (type) => TYPE_LABELS[type] || type
const shortId = (id) => (id.length > 28 ? `${id.slice(0, 24)}…` : id)

const PROPERTY_LABELS = {
  canonical_chapter_key: '规范章节名',
  level: '层级',
  order: '顺序',
  chapter_no: '章节号',
  rigidity: '刚性',
  frequency: '覆盖率',
  purpose: '编写目的',
  key_points: '提取关键字',
  content_contract: '内容契约',
  role: '段落要点',
  required_slots: '必需槽位',
  text_pattern: '模板文本',
  classify_type: '段落类型',
  source_only: '仅来源',
  name: '名称',
  code: '编码',
  type: '类型',
  domain: '领域',
  report_type: '报告类型',
  source_count: '来源文档数',
  title: '标题'
}
const HIDDEN_PROPERTIES = new Set(['id', 'is_std', 'kb_id', 'attribution'])

const scopeOptions = computed(() => [
  { value: '', label: '全部归属' },
  ...availableScopes.value.map((item) => ({
    value: item.key,
    label: item.label
  }))
])

const statsText = computed(() => {
  const current = stats.value || {}
  return `${current.chapters || 0} 章 · ${current.roles || 0} 要点 · ${current.templates || 0} 模板 · ${current.total_nodes || 0} 节点`
})

const canOpenChapter = computed(
  () =>
    selectedNode.value?.type === 'ChapterTemplate' &&
    Boolean(selectedNode.value?.properties?.canonical_chapter_key)
)

const detailRows = computed(() => {
  const properties = selectedNode.value?.properties || {}
  return Object.entries(properties)
    .filter(([key, value]) => !HIDDEN_PROPERTIES.has(key) && value !== null && value !== undefined && value !== '')
    .map(([key, value]) => ({
      label: PROPERTY_LABELS[key] || key,
      value: formatValue(value)
    }))
})

const searchMatchesOpen = computed(
  () => searchQuery.value.trim().length >= 2 && !focusNode.value && searchMatches.value.length > 0
)

const formatValue = (value) => {
  if (Array.isArray(value)) {
    return value.map((item) => (typeof item === 'object' ? JSON.stringify(item) : String(item))).join('、')
  }
  if (typeof value === 'object') return JSON.stringify(value, null, 2)
  if (typeof value === 'boolean') return value ? '是' : '否'
  return String(value)
}

const selectedScopeParams = () => {
  const selected = availableScopes.value.find((item) => item.key === selectedScopeKey.value)
  if (!selected) return {}
  return {
    attribution: selected.attribution || '',
    kb_id: selected.kb_id || ''
  }
}

const buildQueryParams = () => {
  const params = {
    report_type: props.reportType,
    scope: scope.value,
    max_nodes: 300,
    ...selectedScopeParams()
  }
  if (selectedTypes.value.length && selectedTypes.value.length < TYPE_OPTIONS.length) {
    params.node_types = selectedTypes.value.join(',')
  }
  const query = searchQuery.value.trim()
  if (query.length >= 2 && !focusNode.value) {
    params.search = query
  }
  if (focusNode.value) {
    params.focus_id = focusNode.value.id
    params.focus_depth = focusDepth.value
  }
  if (qualityCheck.value) {
    params.quality_issues = true
  }
  return params
}

const loadGraph = async () => {
  loading.value = true
  error.value = ''
  try {
    const res = await domainFactoryApi.getTemplateGraph(buildQueryParams())
    graphData.value = {
      nodes: res?.nodes || [],
      edges: res?.edges || []
    }
    stats.value = res?.stats || {}
    truncated.value = Boolean(res?.truncated)
    searchMatches.value = res?.matches || []
    qualityIssues.value = res?.issues || []
    availableScopes.value = (res?.available_scopes || []).map((item) => {
      const key = `${item.attribution || ''}|${item.kb_id || ''}`
      return {
        ...item,
        key,
        label: item.attribution
          ? `归属 ${item.attribution}${item.kb_id ? ` · ${item.kb_id}` : ''}`
          : item.kb_id
            ? `知识库 ${item.kb_id}`
            : '未归属'
      }
    })
    if (
      selectedScopeKey.value &&
      !availableScopes.value.some((item) => item.key === selectedScopeKey.value)
    ) {
      selectedScopeKey.value = ''
    }
  } catch (err) {
    console.error('Failed to load template graph:', err)
    error.value = err?.message || '加载模板图谱失败'
    graphData.value = { nodes: [], edges: [] }
    stats.value = {}
    truncated.value = false
    searchMatches.value = []
    qualityIssues.value = []
  } finally {
    loading.value = false
  }
}

const onScopeChange = () => {
  // 归属/scope 变化后焦点节点可能越界，回到全景
  focusNode.value = null
  loadGraph()
}

const focusOn = async (node) => {
  focusNode.value = { id: node.id, name: node.name || node.id }
  await loadGraph()
  const target = graphData.value.nodes.find((n) => n.id === node.id)
  if (target) {
    selectedNode.value = target
    drawerOpen.value = true
  }
}

const clearFocus = () => {
  focusNode.value = null
  loadGraph()
}

const handleNodeClick = (node) => {
  selectedNode.value = node?.data?.original || null
  drawerOpen.value = Boolean(selectedNode.value)
}

const openChapter = () => {
  const properties = selectedNode.value?.properties || {}
  const level = properties.level ?? ''
  emit('open-chapter', `${properties.canonical_chapter_key}||${level}`)
  drawerOpen.value = false
}

// ========== URL 深链同步 ==========
const applyQuery = () => {
  const q = route.query
  if (['std', 'corpus', 'all'].includes(String(q.gscope))) {
    scope.value = String(q.gscope)
  }
  if (q.gkb) selectedScopeKey.value = String(q.gkb)
  if (q.gtypes) {
    const types = String(q.gtypes)
      .split(',')
      .filter((t) => TYPE_OPTIONS.some((o) => o.value === t))
    if (types.length) selectedTypes.value = types
  }
  if (q.gq) searchQuery.value = String(q.gq)
  if (q.gqc && QUALITY_OPTIONS.some((o) => o.value === q.gqc)) {
    qualityCheck.value = String(q.gqc)
  }
  if (q.gfocus) {
    focusNode.value = { id: String(q.gfocus), name: String(q.gfocus) }
    const depth = Number(q.gd)
    if (depth >= 1 && depth <= 3) focusDepth.value = depth
  }
}

const syncQuery = () => {
  const query = { ...route.query }
  const setOrDel = (key, value) => {
    if (value) query[key] = value
    else delete query[key]
  }
  setOrDel('gscope', scope.value !== 'corpus' ? scope.value : '')
  setOrDel('gkb', selectedScopeKey.value)
  setOrDel(
    'gtypes',
    selectedTypes.value.length && selectedTypes.value.length < TYPE_OPTIONS.length
      ? selectedTypes.value.join(',')
      : ''
  )
  const queryText = searchQuery.value.trim()
  setOrDel('gq', queryText.length >= 2 ? queryText : '')
  setOrDel('gfocus', focusNode.value?.id)
  setOrDel('gd', focusNode.value ? String(focusDepth.value) : '')
  setOrDel('gqc', qualityCheck.value)
  router.replace({ query })
}

let syncTimer = null
let hydrated = false
watch([scope, selectedScopeKey, selectedTypes, searchQuery, focusNode, focusDepth, qualityCheck], () => {
  if (!hydrated) return
  if (syncTimer) clearTimeout(syncTimer)
  syncTimer = setTimeout(syncQuery, 400)
})

// 搜索输入防抖触发加载；不足 2 字符回到全景
let searchTimer = null
watch(searchQuery, (val) => {
  if (!hydrated) return
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    if (val.trim().length < 2) focusNode.value = null
    loadGraph()
  }, 400)
})

watch(
  () => props.reportType,
  () => loadGraph()
)

onMounted(async () => {
  applyQuery()
  await loadGraph()
  await nextTick()
  hydrated = true
})
</script>

<style scoped lang="less">
.template-graph-section {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.graph-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;

  .graph-stats {
    margin-left: auto;
    font-size: 12px;
    color: var(--gray-500);
    font-variant-numeric: tabular-nums;
  }
}

.graph-toolbar-query {
  padding: 6px 8px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-50);
}

.search-wrap {
  position: relative;
  display: flex;
  flex-direction: column;
}

.search-input {
  width: 280px;
}

.search-dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  z-index: 20;
  width: 340px;
  max-height: 280px;
  overflow: auto;
  margin-top: 4px;
  padding: 4px;
  background: #fff;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.search-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 6px;
  border-radius: 6px;
  cursor: pointer;

  &:hover {
    background: var(--gray-100);
  }

  .match-type {
    flex: none;
    font-size: 11px;
    line-height: 16px;
    padding: 0 4px;
    background: var(--main-10);
    color: var(--main-600);
  }

  .match-name {
    flex: 1;
    font-size: 12px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .match-id {
    flex: none;
    font-size: var(--type-caption-size);
    font-weight: var(--type-weight-medium);
    color: var(--color-text-disabled);
    font-variant-numeric: tabular-nums;
  }

  &.search-cap {
    cursor: default;
    color: var(--gray-400);
    font-size: 11px;
    justify-content: center;

    &:hover {
      background: transparent;
    }
  }
}

.types-select,
.quality-select {
  min-width: 140px;
}

.quality-panel {
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  background: var(--gray-50);
}

.quality-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;

  .quality-label {
    font-size: 12px;
    color: var(--gray-700);
  }

  .quality-scope {
    font-size: 11px;
    color: var(--gray-400);
    font-variant-numeric: tabular-nums;
  }

  .quality-ids {
    display: flex;
    align-items: center;
    gap: 4px;
    flex-wrap: wrap;
  }

  .quality-id-tag {
    cursor: pointer;
    font-size: 11px;
    font-variant-numeric: tabular-nums;

    &:hover {
      color: var(--main-600);
      border-color: var(--main-500);
    }
  }

  .quality-ok {
    font-size: 11px;
    color: var(--color-success-500);
  }
}

.focus-breadcrumb {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.95);
  border: 1px solid var(--gray-200);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);

  .focus-label {
    font-size: 11px;
    color: var(--gray-400);
  }

  .focus-name {
    max-width: 260px;
    font-size: 12px;
    color: var(--gray-700);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .focus-depth {
    width: 72px;
  }
}

.graph-warning {
  margin: 0;
}

.graph-body {
  position: relative;
  flex: 1;
  min-height: 380px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  overflow: hidden;
}

.graph-placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.graph-loading {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(255, 255, 255, 0.6);
}

.drawer-heading {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;

  .drawer-type {
    font-size: 12px;
    color: var(--gray-500);
  }
}

.detail-value {
  word-break: break-all;
  font-size: 12px;
}

.drawer-action {
  margin-top: 12px;
}
</style>
