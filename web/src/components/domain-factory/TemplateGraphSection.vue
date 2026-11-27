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

    <a-alert
      v-if="truncated"
      class="graph-warning"
      type="warning"
      show-icon
      message="图谱已截断"
      description="当前视图达到节点上限，请缩小归属范围后查看，或提高后端 max_nodes。"
    />

    <div class="graph-body">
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
          <span class="drawer-type">{{ selectedNode.type }}</span>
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
import { computed, onMounted, ref, watch } from 'vue'
import { RotateCw } from '@lucide/vue'
import GraphCanvas from '@/components/GraphCanvas.vue'
import { domainFactoryApi } from '@/apis/domain_factory_api'

const props = defineProps({
  reportType: { type: String, default: 'eia_report' }
})
const emit = defineEmits(['open-chapter'])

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
  role: '角色',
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
  return `${current.chapters || 0} 章 · ${current.roles || 0} 角色 · ${current.templates || 0} 模板 · ${current.total_nodes || 0} 节点`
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

const loadGraph = async () => {
  loading.value = true
  error.value = ''
  try {
    const res = await domainFactoryApi.getTemplateGraph({
      report_type: props.reportType,
      scope: scope.value,
      max_nodes: 300,
      ...selectedScopeParams()
    })
    graphData.value = {
      nodes: res?.nodes || [],
      edges: res?.edges || []
    }
    stats.value = res?.stats || {}
    truncated.value = Boolean(res?.truncated)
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
    error.value = '加载模板图谱失败'
    graphData.value = { nodes: [], edges: [] }
    stats.value = {}
    truncated.value = false
  } finally {
    loading.value = false
  }
}

const onScopeChange = () => {
  if (scope.value === 'std') selectedScopeKey.value = ''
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

watch(
  () => props.reportType,
  () => loadGraph()
)

onMounted(loadGraph)
</script>

<style scoped lang="less">
.template-graph-section {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.graph-toolbar {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 10px 12px;
  background: var(--gray-0);
  border: 1px solid var(--gray-150);
  border-radius: 8px;
}

.scope-select {
  width: 240px;
}

.graph-stats {
  margin-left: auto;
  font-size: 12px;
  color: var(--gray-600);
  white-space: nowrap;
}

.graph-warning {
  flex-shrink: 0;
}

.graph-body {
  flex: 1;
  min-height: 0;
  position: relative;
  overflow: hidden;
  background: var(--gray-0);
  border: 1px solid var(--gray-150);
  border-radius: 8px;
}

.graph-placeholder {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
}

.graph-loading {
  position: absolute;
  inset: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(128, 128, 128, 0.12);
}

.drawer-heading {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.drawer-type {
  font-size: 12px;
  color: var(--gray-600);
}

.detail-value {
  white-space: pre-wrap;
  word-break: break-word;
}

.drawer-action {
  margin-top: 16px;
}
</style>
