<script setup>
import { computed, ref, watch } from 'vue'
import { message, Modal } from 'ant-design-vue'
import { Info, Plus } from '@lucide/vue'
import { domainEntityBuilderApi } from '@/apis/domain_entity_builder_api.js'

// 属性数组由父级实体草稿持有：本组件只做增删改，不重新赋值整个数组
const properties = defineModel('properties', { type: Array, default: () => [] })

const emit = defineEmits(['merged'])

const props = defineProps({
  entityKey: { type: String, default: '' },
  // 泛化 prompt 覆盖测算（composable 的 promptCoverage）
  promptCoverage: { type: Object, default: null },
  // 引用影响面（composable 的 usage），按属性给出被引用次数
  usage: { type: Object, default: null }
})

const PROPERTY_VALUE_TYPES = ['String', 'Integer', 'Float', 'Boolean', 'Enum']

const propertyColumns = [
  { title: '属性键', dataIndex: 'key', key: 'key', width: 120 },
  { title: '中文名称', dataIndex: 'name_cn', key: 'name_cn', width: 140 },
  { title: '类型', dataIndex: 'value_type', key: 'value_type', width: 90 },
  { title: '单位', dataIndex: 'unit', key: 'unit', width: 80 },
  { title: '必填', dataIndex: 'required', key: 'required', width: 80 },
  { title: '枚举选项', dataIndex: 'enum_options', key: 'enum_options', width: 160 },
  { title: '提取提示词', dataIndex: 'extraction_hint', key: 'extraction_hint', width: 220 },
  { title: '同义词', dataIndex: 'synonyms', key: 'synonyms', width: 130 },
  { title: '泛化 prompt', key: 'prompt', width: 110 },
  { title: '引用', key: 'usage', width: 90 },
  { title: '操作', key: 'actions', width: 158 }
]

// 列多且每列都有最小可读宽度：右栏放不下时横向滚动，而不是把中文挤成两行
const TABLE_SCROLL_X = 1378

const isPromptCovered = (record) =>
  Boolean(props.promptCoverage?.coveredRefs?.has(`${props.entityKey}.${record.key}`))

const usageCountsOf = (record) => props.usage?.properties?.[record.key] || null

const refCountOf = (record) => {
  const counts = usageCountsOf(record)
  if (!counts) return 0
  return counts.templates + counts.pending_tasks + counts.report_pps + counts.facts
}

const refTitleOf = (record) => {
  const counts = usageCountsOf(record)
  if (!counts) return ''
  return `段落模板 ${counts.templates} · 待审核任务 ${counts.pending_tasks} · 报告参数 ${counts.report_pps} · 区域事实 ${counts.facts}`
}

// 影响面确认用：只列非零来源，全部为零时给出「无引用」
const refBreakdownOf = (counts) => {
  if (!counts) return ''
  return [
    ['段落模板', counts.templates],
    ['待审核任务', counts.pending_tasks],
    ['报告参数', counts.report_pps],
    ['区域事实', counts.facts]
  ]
    .filter(([, count]) => count > 0)
    .map(([label, count]) => `${label} ${count}`)
    .join('、')
}

const ownCoveredCount = computed(
  () => properties.value.filter((prop) => isPromptCovered(prop)).length
)

const ownEligibleCount = computed(
  () => properties.value.filter((prop) => prop?.key && (prop.name_cn || '').trim()).length
)

const coveredEntityCount = computed(() => {
  const refs = props.promptCoverage?.coveredRefs
  if (!refs) return 0
  const prefixes = new Set()
  for (const ref of refs) {
    prefixes.add(String(ref).split('.')[0])
  }
  return prefixes.size
})

const propertyModalVisible = ref(false)
const editingPropertyIndex = ref(-1)
const editingProperty = ref(emptyProperty())

function emptyProperty() {
  return {
    key: '',
    name_cn: '',
    value_type: 'String',
    unit: '',
    required: false,
    enum_options: [],
    min_value: null,
    max_value: null,
    description: '',
    extraction_hint: '',
    synonyms: []
  }
}

const handleAddProperty = () => {
  editingPropertyIndex.value = -1
  editingProperty.value = emptyProperty()
  propertyModalVisible.value = true
}

const handleEditProperty = (index) => {
  editingPropertyIndex.value = index
  editingProperty.value = JSON.parse(JSON.stringify(properties.value[index]))
  editingProperty.value.enum_options = editingProperty.value.enum_options || []
  editingProperty.value.synonyms = editingProperty.value.synonyms || []
  propertyModalVisible.value = true
}

// 删除属性先看影响面：被引用时列出条数，说明保存后哪些引用会悬空
// 「撤销条」是属性误删的退路：属性没有独立行（存在实体 JSON 里），无法后端软删，
// 所以把删掉的那一条留在内存里，保存前可原位找回；草稿被整体替换（保存后重载、
// 取消、切换实体）时属性数组会换成新对象，撤销条随之作废。
const lastRemoved = ref(null)

const removeProperty = (index) => {
  const property = properties.value[index]
  lastRemoved.value = { property, index, name: property?.name_cn || property?.key || '' }
  properties.value.splice(index, 1)
}

const undoRemoveProperty = () => {
  const entry = lastRemoved.value
  if (!entry) return
  properties.value.splice(Math.min(entry.index, properties.value.length), 0, entry.property)
  lastRemoved.value = null
}

// 属性归并：把语义重复的属性并入同实体的另一个属性（引用改写+原名沉淀同义词）
const mergeModalVisible = ref(false)
const mergeSource = ref(null)
const mergeTargetKey = ref('')
const mergeSubmitting = ref(false)

const openMergeModal = (record, index) => {
  mergeSource.value = { record, index }
  mergeTargetKey.value = ''
  mergeModalVisible.value = true
}

const mergeTargetOptions = computed(() =>
  properties.value
    .filter((p) => p?.key && p.key !== mergeSource.value?.record?.key)
    .map((p) => ({ value: p.key, label: `${p.name_cn || p.key}（${p.key}）` }))
)

const confirmMergeProperty = async () => {
  const source = mergeSource.value
  if (!source || !mergeTargetKey.value) return
  if (mergeSubmitting.value) return
  mergeSubmitting.value = true
  try {
    const res = await domainEntityBuilderApi.mergePropertyInto(props.entityKey, source.record.key, mergeTargetKey.value)
    properties.value.splice(source.index, 1)
    message.success('属性已归并：引用已改写，原属性名沉淀为同义词')
    mergeModalVisible.value = false
    emit('merged', res?.data?.entity_state || null)
  } catch (e) {
    console.error('属性归并失败', e)
    message.error(e?.response?.data?.detail?.message || e?.response?.data?.detail || e?.message || '属性归并失败')
  } finally {
    mergeSubmitting.value = false
  }
}

watch([() => props.entityKey, properties], () => {
  lastRemoved.value = null
})

const handleRequestDeleteProperty = (record, index) => {
  const total = refCountOf(record)
  Modal.confirm({
    title: `删除属性「${record.name_cn || record.key}」？`,
    content: total
      ? `该属性当前被引用 ${total} 处（${refBreakdownOf(usageCountsOf(record))}）。保存实体后，待审核任务里的引用会被清理，段落模板与报告参数中的旧引用会变成悬空字符串，抽取与写作会静默降质。删除后可在下方撤销条找回。`
      : '会从草稿中移除，保存实体后生效；保存前可在下方撤销条找回。',
    okText: '删除',
    cancelText: '取消',
    okButtonProps: { danger: true },
    onOk: () => removeProperty(index)
  })
}

const applyProperty = (index, data) => {
  if (index >= 0) {
    properties.value[index] = data
  } else {
    properties.value.push(data)
  }
  propertyModalVisible.value = false
  message.success('属性保存成功')
}

const handleSaveProperty = () => {
  try {
    if (!editingProperty.value.key || !editingProperty.value.name_cn) {
      message.error('请填写属性键和中文名称')
      return
    }
    if (
      editingProperty.value.value_type === 'Enum' &&
      !editingProperty.value.enum_options?.length
    ) {
      message.error('枚举类型必须提供枚举选项')
      return
    }
    const data = {
      key: editingProperty.value.key,
      name_cn: editingProperty.value.name_cn,
      value_type: editingProperty.value.value_type,
      unit: editingProperty.value.unit || null,
      required: editingProperty.value.required,
      enum_options: editingProperty.value.enum_options || null,
      min_value: editingProperty.value.min_value || null,
      max_value: editingProperty.value.max_value || null,
      description: editingProperty.value.description || '',
      extraction_hint: editingProperty.value.extraction_hint || '',
      synonyms: (editingProperty.value.synonyms || []).map((s) => String(s).trim()).filter(Boolean)
    }
    const index = editingPropertyIndex.value
    const previous = index >= 0 ? properties.value[index] : null
    const renamed = Boolean(previous?.key) && previous.key !== data.key
    const total = renamed ? refCountOf(previous) : 0
    if (total) {
      Modal.confirm({
        title: `属性键由「${previous.key}」改为「${data.key}」？`,
        content: `该属性当前被引用 ${total} 处（${refBreakdownOf(usageCountsOf(previous))}）。保存实体后，待审核任务里的引用会按最新属性重建，段落模板与报告参数中的旧键引用会变成悬空字符串。`,
        okText: '继续修改',
        cancelText: '取消',
        onOk: () => applyProperty(index, data)
      })
      return
    }
    applyProperty(index, data)
  } catch (e) {
    console.error('保存属性失败', e)
    message.error('保存属性失败')
  }
}
</script>

<template>
  <a-card title="属性结构定义" class="editor-section">
    <div v-if="promptCoverage" class="prompt-coverage-hint">
      <Info :size="13" />
      <span>
        泛化抽取按「实体轮转」注入前 {{ promptCoverage.limit }} 条属性：实体按分类顺序+名称排序，
        第一轮每实体 1 条（必填优先），未满再各补第 2 条（通用域共
        {{ promptCoverage.eligible }} 个候选，已覆盖 {{ promptCoverage.covered }} 个、涉
        {{ coveredEntityCount }} 个实体）；本实体
        {{ ownCoveredCount }}/{{ ownEligibleCount }}
        进 prompt。未进的属性不会被泛化命中，可在「分类管理」里把本分类前移，或精简候选。
      </span>
    </div>
    <a-modal
      v-model:open="mergeModalVisible"
      title="合并属性（归一到目标属性）"
      :confirm-loading="mergeSubmitting"
      ok-text="确认合并"
      cancel-text="取消"
      @ok="confirmMergeProperty"
    >
      <p v-if="mergeSource" style="margin-bottom: 12px">
        源属性：<b>{{ mergeSource.record.name_cn }}</b>（{{ mergeSource.record.key }}）
      </p>
      <a-select
        v-model:value="mergeTargetKey"
        style="width: 100%"
        placeholder="选择要并入的目标属性"
        :options="mergeTargetOptions"
      />
      <p class="merge-hint">
        合并后源属性被删除，其引用自动改写到目标属性，原属性名沉淀为目标的同义词。
      </p>
    </a-modal>
    <div v-if="lastRemoved" class="undo-bar">
      <span>已从草稿中移除属性「{{ lastRemoved.name }}」，保存前可找回</span>
      <a-button type="link" size="small" @click="undoRemoveProperty">撤销</a-button>
    </div>
    <a-table
      :columns="propertyColumns"
      :data-source="properties"
      :pagination="false"
      :scroll="{ x: TABLE_SCROLL_X }"
      size="small"
    >
      <template #bodyCell="{ column, record, index }">
        <template v-if="column.key === 'actions'">
          <a-space>
            <a-button type="link" size="small" @click="handleEditProperty(index)">编辑</a-button>
            <a-button type="link" size="small" @click="openMergeModal(record, index)">合并</a-button>
            <a-button
              type="link"
              size="small"
              danger
              @click="handleRequestDeleteProperty(record, index)"
            >
              删除
            </a-button>
          </a-space>
        </template>
        <template v-else-if="column.key === 'value_type'">{{ record.value_type }}</template>
        <template v-else-if="column.key === 'required'">
          <a-tag :color="record.required ? 'red' : 'default'">{{
            record.required ? '必填' : '可选'
          }}</a-tag>
        </template>
        <template v-else-if="column.key === 'enum_options'">
          <span v-if="record.enum_options && record.enum_options.length">{{
            record.enum_options.join(', ')
          }}</span>
          <span v-else>-</span>
        </template>
        <template v-else-if="column.key === 'extraction_hint'">
          <a-tooltip v-if="record.extraction_hint" :title="record.extraction_hint">
            <span class="hint-cell">{{ record.extraction_hint }}</span>
          </a-tooltip>
          <span v-else class="muted">-</span>
        </template>
        <template v-else-if="column.key === 'synonyms'">
          <a-tooltip v-if="record.synonyms?.length" :title="record.synonyms.join('、')">
            <span class="hint-cell">{{ record.synonyms.join('、') }}</span>
          </a-tooltip>
          <span v-else class="muted">-</span>
        </template>
        <template v-else-if="column.key === 'prompt'">
          <a-tooltip
            :title="
              isPromptCovered(record)
                ? '按实体轮转预算（200 条，覆盖前 200 个实体各 1 条必填属性）会进入泛化抽取提示词'
                : '在轮转预算之外，泛化抽取看不到该属性；可在「分类管理」里把本分类前移'
            "
          >
            <a-tag :color="isPromptCovered(record) ? 'blue' : 'default'">{{
              isPromptCovered(record) ? '进 prompt' : '未进'
            }}</a-tag>
          </a-tooltip>
        </template>
        <template v-else-if="column.key === 'usage'">
          <a-tooltip v-if="usage" :title="refTitleOf(record)">
            <a-tag v-if="refCountOf(record)" color="green">{{ refCountOf(record) }}</a-tag>
            <span v-else class="muted">未使用</span>
          </a-tooltip>
          <span v-else class="muted">-</span>
        </template>
      </template>
    </a-table>
    <a-button type="dashed" block style="margin-top: 16px" @click="handleAddProperty">
      <template #icon><Plus :size="14" /></template>
      添加属性
    </a-button>

    <a-modal
      v-model:open="propertyModalVisible"
      title="属性定义"
      width="700px"
      @ok="handleSaveProperty"
    >
      <a-form :model="editingProperty" layout="vertical">
        <a-row :gutter="16">
          <a-col :span="12">
            <a-form-item label="属性键" required>
              <a-input v-model:value="editingProperty.key" placeholder="例如：name" />
            </a-form-item>
          </a-col>
          <a-col :span="12">
            <a-form-item label="中文名称" required>
              <a-input v-model:value="editingProperty.name_cn" placeholder="例如：村庄名称" />
            </a-form-item>
          </a-col>
        </a-row>
        <a-row :gutter="16">
          <a-col :span="12">
            <a-form-item label="数据类型" required>
              <a-select v-model:value="editingProperty.value_type">
                <a-select-option v-for="type in PROPERTY_VALUE_TYPES" :key="type" :value="type">{{
                  type
                }}</a-select-option>
              </a-select>
            </a-form-item>
          </a-col>
          <a-col :span="12">
            <a-form-item label="单位">
              <a-input v-model:value="editingProperty.unit" placeholder="例如：m、人" />
            </a-form-item>
          </a-col>
        </a-row>
        <a-form-item label="同义词">
          <a-select
            v-model:value="editingProperty.synonyms"
            mode="tags"
            placeholder="语义相同的其他叫法（如「行政区」的别名：行政区域），按回车添加；参与插槽自动绑定与泛化词表"
            :token-separators="[',', '，']"
            style="width: 100%"
          />
        </a-form-item>
        <a-form-item>
          <a-checkbox v-model:checked="editingProperty.required">必填</a-checkbox>
        </a-form-item>
        <a-form-item v-if="editingProperty.value_type === 'Enum'" label="枚举选项" required>
          <a-select
            v-model:value="editingProperty.enum_options"
            mode="tags"
            placeholder="输入枚举选项，按回车添加"
            :token-separators="[',']"
            style="width: 100%"
          />
        </a-form-item>
        <a-row
          :gutter="16"
          v-if="editingProperty.value_type === 'Integer' || editingProperty.value_type === 'Float'"
        >
          <a-col :span="12">
            <a-form-item label="最小值">
              <a-input-number
                v-model:value="editingProperty.min_value"
                style="width: 100%"
                :precision="editingProperty.value_type === 'Float' ? 2 : 0"
              />
            </a-form-item>
          </a-col>
          <a-col :span="12">
            <a-form-item label="最大值">
              <a-input-number
                v-model:value="editingProperty.max_value"
                style="width: 100%"
                :precision="editingProperty.value_type === 'Float' ? 2 : 0"
              />
            </a-form-item>
          </a-col>
        </a-row>
        <a-form-item label="描述">
          <a-textarea
            v-model:value="editingProperty.description"
            :rows="2"
            placeholder="属性描述"
          />
        </a-form-item>
        <a-form-item label="提取提示词">
          <a-textarea
            v-model:value="editingProperty.extraction_hint"
            :rows="2"
            placeholder="用于指导LLM提取的提示词"
          />
        </a-form-item>
      </a-form>
    </a-modal>
  </a-card>
</template>

<style scoped lang="less">
.prompt-coverage-hint {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-bottom: 12px;
  padding: 8px 12px;
  border-radius: 6px;
  background: var(--gray-50);
  color: var(--gray-600);
  font-size: 12px;
  line-height: 1.7;
}

.undo-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 12px;
  padding: 6px 12px;
  border-radius: 6px;
  border: 1px solid var(--gray-150);
  background: var(--gray-50);
  color: var(--gray-600);
  font-size: 12px;
}

.hint-cell {
  display: inline-block;
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: bottom;
  color: var(--gray-600);
}

.muted {
  color: var(--color-text-disabled);
}

.merge-hint {
  margin-top: 12px;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
  line-height: var(--type-leading-relaxed);
}
</style>
