<script setup>
import { computed, ref, watch } from 'vue'
import { message } from 'ant-design-vue'
import { AlertTriangle, FileText } from '@lucide/vue'
import { domainFactoryApi } from '@/apis/domain_factory_api'

// [pisuan-custom] W4 改判弹窗：scope 三选；region/project 按层级条件必填；bound 模式下来源值仍参与归属键
const props = defineProps({
  open: { type: Boolean, default: false },
  task: { type: Object, default: null },
  usedKeys: { type: Array, default: () => [] }
})
const emit = defineEmits(['close', 'edited'])

// 与 backend/package/pisuan/services/domain_factory_region.py 的 REGION_VOCAB 同源（17 slug，人工同步）
const REGION_KEY_OPTIONS = [
  'hengcheng',
  'yining-beiqu',
  'wujianfang',
  'naomaohu',
  'shajingzi',
  'santanghu',
  'lingtai',
  'yimin',
  'shengli',
  'weizhou',
  'huating',
  'gaotouyao',
  'hegang',
  'nalinxili',
  'qitaihe',
  'yakeshi-wujiu',
  'dongsheng'
]
const SCOPE_OPTIONS = [
  { value: 'regional', title: '区域级', desc: '按区域归集' },
  { value: 'project', title: '项目级', desc: '按项目归集' },
  { value: 'universal', title: '通用', desc: '跨区域归集' }
]
const SLUG_RE = /^[a-z0-9-]+$/

const regionLabel = ref('')
const regionKey = ref('')
const projectName = ref('')
const scope = ref('regional')
const submitting = ref(false)

const isReassign = computed(
  () => !!props.task?.scope || !!props.task?.region_key || !!props.task?.project_name
)
const currentScopeLabel = computed(
  () => SCOPE_OPTIONS.find((o) => o.value === props.task?.scope)?.title || '未判定'
)
const attributionLabel = computed(() => {
  const task = props.task
  if (!task) return ''
  if (task.scope === 'project') return task.project_name || '未指定项目'
  if (task.scope === 'regional') return task.region_label || task.region_key || '未指定区域'
  if (task.scope === 'universal') return '通用'
  return task.region_label || task.project_name || '未归属'
})
const hasAttribution = computed(() => {
  const task = props.task
  if (!task) return false
  if (task.scope === 'project') return !!task.project_name
  if (task.scope === 'regional') return !!(task.region_label || task.region_key)
  if (task.scope === 'universal') return true
  return !!(task.region_label || task.project_name)
})
const regionRequired = computed(() => scope.value === 'regional')
const projectRequired = computed(() => scope.value === 'project')

watch(
  () => props.open,
  (v) => {
    if (v && props.task) {
      regionLabel.value = props.task.region_label || ''
      regionKey.value = props.task.region_key || ''
      projectName.value = props.task.project_name || ''
      scope.value = props.task.scope || 'regional'
    }
  }
)

// 候选 = 内置词表 + 现有任务已用 key；允许直接输入新 slug
const keyOptions = computed(() => {
  const s = new Set([...REGION_KEY_OPTIONS, ...props.usedKeys])
  if (regionKey.value) s.add(regionKey.value)
  return [...s].map((k) => ({ value: k }))
})

const handleOk = async () => {
  if (!props.task) return
  const label = regionLabel.value.trim()
  const key = regionKey.value.trim()
  const project = projectName.value.trim()
  if (regionRequired.value && !label) {
    message.warning('区域级归属需要填写区域名称')
    return
  }
  if (projectRequired.value && !project) {
    message.warning('项目级归属需要填写项目名称')
    return
  }
  if (key && !SLUG_RE.test(key)) {
    message.warning('region_key 只允许小写字母/数字/连字符（slug 格式）')
    return
  }
  submitting.value = true
  try {
    const res = await domainFactoryApi.confirmRegion(props.task.id, {
      region_label: label,
      region_key: key || null,
      project_name: project,
      scope: scope.value
    })
    emit('edited', res)
  } catch (e) {
    message.error('归属确认失败: ' + (e.message || '未知错误'))
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <a-modal
    :open="open"
    :title="isReassign ? '改判归属' : '归属确认'"
    :confirm-loading="submitting"
    :ok-text="isReassign ? '确认改判' : '确认归属'"
    cancel-text="取消"
    width="600px"
    wrap-class-name="attribution-edit-modal"
    centered
    @ok="handleOk"
    @cancel="emit('close')"
  >
    <div class="edit-form">
      <!-- 任务摘要：长文件名不再挤占标题，当前归属一眼可见 -->
      <div class="task-brief">
        <span class="brief-icon"><FileText :size="17" /></span>
        <div class="brief-main">
          <div class="brief-name" :title="task?.file_name">{{ task?.file_name || '—' }}</div>
          <div class="brief-meta">
            <span class="brief-label">当前归属</span>
            <span class="brief-chip" :class="{ 'is-muted': !hasAttribution }">
              {{ attributionLabel }}
            </span>
            <span
              v-if="task?.region_key && task.region_key !== attributionLabel"
              class="brief-code"
            >
              {{ task.region_key }}
            </span>
            <span class="brief-dot">·</span>
            <span>{{ currentScopeLabel }}</span>
            <template v-if="task?.project_name && task?.scope !== 'project'">
              <span class="brief-dot">·</span>
              <span>项目：{{ task.project_name }}</span>
            </template>
          </div>
        </div>
      </div>

      <div class="field">
        <span class="field-label">归属层级<span class="required">*</span></span>
        <a-radio-group v-model:value="scope" class="scope-group">
          <a-radio v-for="o in SCOPE_OPTIONS" :key="o.value" :value="o.value" class="scope-option">
            <span class="scope-title">
              {{ o.title }}
              <code>{{ o.value }}</code>
            </span>
            <span class="scope-desc">{{ o.desc }}</span>
          </a-radio>
        </a-radio-group>
      </div>

      <div class="field-grid">
        <div class="field">
          <label class="field-label">
            区域名称
            <span v-if="regionRequired" class="required">*</span>
            <span v-else class="optional">可选</span>
          </label>
          <a-input
            v-model:value="regionLabel"
            aria-label="区域名称"
            placeholder="如：横城矿区"
            allow-clear
          />
          <div class="field-hint">
            {{
              regionRequired
                ? '区域级必填：确认后写入该任务的归属区域'
                : '通用/项目级可选；来源区域仍参与绑定库的归属键，带来源的跨区域共享需库级共享模式'
            }}
          </div>
        </div>

        <div class="field">
          <label class="field-label">区域标识<span class="optional">可选</span></label>
          <a-auto-complete
            v-model:value="regionKey"
            class="key-select"
            aria-label="区域标识"
            :options="keyOptions"
            placeholder="选择已有 slug，或输入新的区域标识"
            allow-clear
          />
          <div class="field-hint">小写字母/数字/连字符；名称已登记时可留空反查</div>
        </div>
      </div>

      <div class="field">
        <label class="field-label">
          项目名称
          <span v-if="projectRequired" class="required">*</span>
          <span v-else class="optional">可选</span>
        </label>
        <a-input
          v-model:value="projectName"
          aria-label="项目名称"
          placeholder="如：伊泰煤矿"
          allow-clear
        />
        <div class="field-hint">
          {{
            projectRequired
              ? '项目级必填：仅该项目复用此归属'
              : '通用/区域级可选；来源项目仍参与绑定库的归属键，带来源的跨项目共享需库级共享模式'
          }}
        </div>
      </div>

      <div class="cascade-tip">
        <AlertTriangle :size="15" />
        <span>
          确认后立即级联：该任务全部未退役事实回填区域并转为 confirmed，归因集内模板按
          min-permissive 重算。
        </span>
      </div>
    </div>
  </a-modal>
</template>

<style lang="less" scoped>
.edit-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.field-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px 14px;
}

@media (max-width: 560px) {
  .field-grid {
    grid-template-columns: 1fr;
  }
}

.task-brief {
  display: flex;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--gray-150);
  border-radius: 8px;
  background: var(--gray-25);
}

.brief-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: 6px;
  background: var(--main-50);
  color: var(--main-600);
}

.brief-main {
  flex: 1;
  min-width: 0;
}

.brief-name {
  overflow: hidden;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.brief-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 4px;
  font-size: 12px;
  color: var(--color-text-tertiary);
}

.brief-label {
  color: var(--gray-500);
}

.brief-chip {
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--main-50);
  color: var(--main-700);
  font-size: 11px;

  &.is-muted {
    background: var(--gray-100);
    color: var(--gray-500);
  }
}

.brief-code {
  font-family: ui-monospace, 'Cascadia Code', Consolas, 'Courier New', monospace;
  font-size: 11px;
  color: var(--gray-500);
}

.brief-dot {
  color: var(--gray-300);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field-label {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 500;
  color: var(--gray-700);
}

.required {
  color: var(--color-error-500);
}

.optional {
  padding: 0 5px;
  border-radius: 3px;
  background: var(--gray-100);
  color: var(--gray-500);
  font-size: 10px;
  font-weight: 400;
  line-height: 16px;
}

.field-hint {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  font-size: 11px;
  color: var(--gray-500);
}

.field :deep(.ant-input-affix-wrapper),
.field :deep(.ant-input) {
  border-radius: 6px;
}

.key-select {
  width: 100%;
}

.key-select :deep(.ant-select-selector) {
  border-radius: 6px !important;
}

/* 归属层级横排三选一：解释与枚举同屏，不逐项占整行 */
.scope-group {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  width: 100%;
}

@media (max-width: 560px) {
  .scope-group {
    grid-template-columns: 1fr;
  }
}

.scope-group :deep(.ant-radio-wrapper) {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  height: 100%;
  margin: 0;
  padding: 8px 10px;
  border: 1px solid var(--gray-150);
  border-radius: 8px;
  background: var(--gray-0);
  transition:
    border-color 0.15s,
    background 0.15s;

  &:hover {
    border-color: var(--main-300);
  }
}

.scope-group :deep(.ant-radio-wrapper-checked) {
  border-color: var(--main-400);
  background: var(--main-20);
}

.scope-group :deep(.ant-radio) {
  flex: none;
  margin-top: 2px;
}

.scope-group :deep(.ant-radio-wrapper > span:last-child) {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  padding: 0;
}

.scope-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--gray-800);

  code {
    padding: 1px 5px;
    border-radius: 3px;
    background: var(--gray-100);
    color: var(--gray-600);
    font-family: ui-monospace, 'Cascadia Code', Consolas, 'Courier New', monospace;
    font-size: 11px;
    font-weight: 400;
  }
}

.scope-desc {
  font-size: 12px;
  line-height: 1.5;
  color: var(--gray-500);
  overflow-wrap: anywhere;
}

.cascade-tip {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid var(--color-warning-100);
  border-radius: 8px;
  background: var(--color-warning-50);
  color: var(--color-warning-900);
  font-size: 12px;
  line-height: 1.6;

  svg {
    flex: none;
    margin-top: 2px;
    color: var(--color-warning-700);
  }
}
</style>

<!-- a-modal teleport 到 body，头部/底部用唯一 wrap 类限定，避免影响其他弹窗 -->
<style lang="less">
.attribution-edit-modal {
  .ant-modal-content {
    padding: 0;
    border-radius: 12px;
    overflow: hidden;
  }

  .ant-modal-header {
    margin: 0;
    padding: 18px 24px 14px;
    border-bottom: 1px solid var(--gray-100);
  }

  .ant-modal-title {
    font-size: 15px;
    font-weight: 600;
    color: var(--color-text);
  }

  .ant-modal-body {
    padding: 18px 24px 4px;
  }

  .ant-modal-footer {
    margin: 0;
    padding: 14px 24px 18px;
    border-top: 1px solid var(--gray-100);
  }

  .ant-modal-close {
    top: 14px;
    inset-inline-end: 16px;
  }

  .ant-btn {
    border-radius: 6px;
  }
}
</style>
