<script setup>
import { onMounted, reactive, ref } from 'vue'
import { message } from 'ant-design-vue'
import { Info } from '@lucide/vue'
import { domainFactoryApi } from '@/apis/domain_factory_api'

// [pisuan-custom] W4 子页：知识库绑定诊断。共享模式可由管理员切换；绑定仍由入库事务产生或保留。
const loading = ref(false)
const changingKb = ref('')
const items = ref([])
const status = ref('')
const keyword = ref('')
const pagination = reactive({
  current: 1,
  pageSize: 20,
  showSizeChanger: true,
  showTotal: (total) => `共 ${total} 条`,
  pageSizeOptions: ['10', '20', '50', '100']
})

const STATUS_CHIPS = [
  { value: '', label: '全部' },
  { value: 'bound', label: '已绑定' },
  { value: 'shared', label: '共享模板库' },
  { value: 'mixed', label: '冲突' },
  { value: 'retained', label: '保留绑定' },
  { value: 'legacy', label: '未绑定' }
]
const STATUS_PILL = {
  bound: 'pill-ok',
  mixed: 'pill-err',
  retained: 'pill-main',
  legacy: 'pill-orange',
  shared: 'pill-main'
}
const STATUS_LABELS = {
  bound: '已绑定',
  mixed: '冲突',
  retained: '保留绑定',
  legacy: '未绑定',
  shared: '共享模板库'
}

// 归属层级：底层存英文枚举（API 契约），展示一律中文
const SCOPE_LABELS = { regional: '区域级', project: '项目级', universal: '通用级' }

const columns = [
  { title: '知识库', dataIndex: 'kb_id', ellipsis: true },
  { title: '归属标识', key: 'attribution', width: 110 },
  { title: '所属区域', key: 'region', width: 150, ellipsis: true },
  { title: '归属层级', key: 'scope', width: 100 },
  { title: '项目', dataIndex: 'binding_project_name', width: 140, ellipsis: true },
  { title: '任务数', dataIndex: 'task_count', width: 80 },
  { title: '状态', key: 'status', width: 130 },
  { title: '绑定时间', dataIndex: 'created_at', width: 150 },
  { title: '操作', key: 'actions', width: 120 }
]

const shortAttribution = (value) => (value ? value.slice(0, 8) : '—')

// 区域展示：只显示真实绑定值。历史库（无绑定行）改用 derived_* 单独提示，
// 绝不让「从任务反推」的值冒充实绑定，否则用户会把未锁定的库当成已绑定。
const regionText = (record) => {
  if (record.binding_region_key || record.binding_region_label) {
    return record.binding_region_label || record.binding_region_key
  }
  return '—'
}
// 反推区域：仅用于「未绑定」时的辅助说明，不参与任何绑定判断
const derivedRegionText = (record) => record.derived_region_label || ''
const regionUnknown = (record) => {
  // 有绑定值却反查不到中文名 → 该 region_key 未登记在词表，需要人工核对
  return Boolean(record.binding_region_key) && !record.binding_region_label
}
const scopeText = (value) => (value ? SCOPE_LABELS[value] || value : '—')

const fetchList = async () => {
  loading.value = true
  try {
    const params = { page: pagination.current, page_size: pagination.pageSize }
    if (status.value) params.status = status.value
    if (keyword.value) params.keyword = keyword.value
    const res = await domainFactoryApi.fetchKbAttributions(params)
    items.value = res.items || []
    pagination.total = res.total || 0
  } catch (e) {
    message.error('加载知识库绑定诊断失败: ' + (e.message || '未知错误'))
  } finally {
    loading.value = false
  }
}

const onFilterChange = () => {
  pagination.current = 1
  fetchList()
}

const onKeywordChange = (e) => {
  if (!e.target.value) onFilterChange()
}

const handleTableChange = (pag) => {
  pagination.current = pag.current
  pagination.pageSize = pag.pageSize
  fetchList()
}

const formatTime = (value) => {
  if (!value) return '—'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

const isShared = (record) => record.attribution_mode === 'shared' || record.status === 'shared'

const changeMode = async (record) => {
  const target = isShared(record) ? 'bound' : 'shared'
  changingKb.value = record.kb_id
  try {
    await domainFactoryApi.setKbAttributionMode(record.kb_id, target)
    message.success(target === 'shared' ? '已设为共享模板库' : '已恢复一库一归属')
    await fetchList()
  } catch (e) {
    message.error('切换归属模式失败: ' + (e.message || '未知错误'))
  } finally {
    changingKb.value = ''
  }
}

onMounted(fetchList)
defineExpose({ refresh: fetchList })
</script>

<template>
  <div class="kb-attribution-table">
    <div class="card">
      <div class="note-bar note-bar-flush">
        <Info :size="16" />
        <span>
          占用关系由入库时自动产生；共享模板库可由管理员切换，恢复一库一归属要求库内归属唯一。「未绑定」表示该库还没有任何绑定记录，此时库内多种归属会让任何新任务都被拒绝，应设为共享模板库或清理多余任务；「保留绑定」表示来源任务已删除，但占用仍然存在，该库仍不可另作他用。
        </span>
      </div>
      <div class="toolbar">
        <div class="seg">
          <button
            v-for="item in STATUS_CHIPS"
            :key="item.value"
            :class="{ on: status === item.value }"
            @click="
              () => {
                status = item.value
                onFilterChange()
              }
            "
          >
            {{ item.label }}
          </button>
        </div>
        <a-input-search
          v-model:value="keyword"
          placeholder="搜索知识库 / 归属标识 / 区域 / 项目"
          class="search-input"
          size="small"
          allow-clear
          @search="onFilterChange"
          @change="onKeywordChange"
        />
      </div>
      <a-table
        :data-source="items"
        :columns="columns"
        :loading="loading"
        :pagination="pagination"
        row-key="kb_id"
        size="small"
        @change="handleTableChange"
      >
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'attribution'">
            <span v-if="record.attribution" class="mono">{{ shortAttribution(record.attribution) }}</span>
            <a-tooltip v-else title="库尚未建立绑定，归属标识要等首次入库才会生成">
              <span class="attr-empty">未生成</span>
            </a-tooltip>
          </template>
          <template v-else-if="column.key === 'region'">
            <a-tooltip
              v-if="regionUnknown(record)"
              title="该区域标识不在矿区词表中，疑似误填，请核对"
            >
              <span class="pill pill-sm pill-err">{{ regionText(record) }}</span>
            </a-tooltip>
            <span v-else-if="regionText(record) !== '—'">{{ regionText(record) }}</span>
            <span v-else-if="derivedRegionText(record)" class="region-derived">
              未绑定
              <a-tooltip :title="`库内任务涉及：${derivedRegionText(record)}；这不代表库已被锁定`">
                <span class="region-derived-hint">检测到 {{ derivedRegionText(record) }}</span>
              </a-tooltip>
            </span>
            <span v-else>—</span>
          </template>
          <template v-else-if="column.key === 'scope'">
            <span class="pill pill-sm" :class="record.binding_scope ? 'pill-main' : 'pill-gray'">
              {{ scopeText(record.binding_scope) }}
            </span>
          </template>
          <template v-else-if="column.key === 'status'">
            <a-tooltip :title="record.status_reason || STATUS_LABELS[record.status]">
              <span class="pill pill-sm" :class="STATUS_PILL[record.status] || 'pill-gray'">
                {{ STATUS_LABELS[record.status] || record.status }}
              </span>
            </a-tooltip>
          </template>
          <template v-else-if="column.dataIndex === 'created_at'">
            {{ formatTime(record.created_at) }}
          </template>
          <template v-else-if="column.key === 'actions'">
            <a-popconfirm
              :title="
                isShared(record)
                  ? '恢复为一库一归属？库内存在多种归属时会被拒绝；共享模板/大纲/事实将不再被新绑定命中，需先备份或清理。'
                  : '设为共享模板库？存量非空归属会阻止切换。'
              "
              ok-text="确认"
              cancel-text="取消"
              @confirm="changeMode(record)"
            >
              <a-button size="small" :loading="changingKb === record.kb_id">
                {{ isShared(record) ? '恢复绑定' : '设为共享' }}
              </a-button>
            </a-popconfirm>
          </template>
        </template>
      </a-table>
    </div>
  </div>
</template>

<style lang="less" scoped>
/* 公共配方（card/note-bar/toolbar/seg/pill/a-table 对齐）在 factory-core/factory-ui.less */
.kb-attribution-table .note-bar-flush {
  margin: 10px 16px 0;
}

.search-input {
  width: 280px;

  :deep(.ant-input-affix-wrapper) {
    height: 30px;
    border-radius: 6px;
  }
}

.mono {
  font-family: ui-monospace, 'Cascadia Code', Consolas, 'Courier New', monospace;
  font-size: 12px;
}

/* 「未绑定但检测到归属」：用弱化的说明文字，避免被误读成已锁定 */
.region-derived {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  color: var(--text-secondary, var(--muted-foreground));
  font-size: 12px;
}

.region-derived-hint {
  border-bottom: 1px dashed currentColor;
  cursor: help;
}

.attr-empty {
  color: var(--text-secondary, var(--muted-foreground));
  font-size: 12px;
}
</style>

<style lang="less" src="@/modules/factory-core/ui/factory-ui.less"></style>
