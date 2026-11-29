<script setup>
import { computed } from 'vue'
import { message } from 'ant-design-vue'
import { copyTextToClipboard } from '@/utils/clipboard'

const props = defineProps({
  job: { type: Object, required: true },
  canceling: { type: Boolean, default: false }
})
const emit = defineEmits(['cancel'])

const activeJobStatuses = new Set(['pending', 'queued', 'running'])
const jobStatusMeta = {
  pending: { label: '等待中', cls: 'main' },
  queued: { label: '已排队', cls: 'main' },
  running: { label: '进行中', cls: 'orange' },
  success: { label: '成功', cls: 'ok' },
  failed: { label: '失败', cls: 'err' },
  cancelled: { label: '已取消', cls: 'gray' }
}

const canCancel = computed(
  () => activeJobStatuses.has(props.job.status) && !props.job.cancel_requested && !props.canceling
)

const formatTime = (value) => {
  if (!value) return '—'
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}

const copyTaskId = async () => {
  try {
    await copyTextToClipboard(props.job.id)
    message.success('任务 ID 已复制')
  } catch (error) {
    message.error(error?.message || '复制任务 ID 失败')
  }
}
</script>

<template>
  <tr>
    <td>
      <span class="pill pill-sm" :class="`pill-${jobStatusMeta[job.status]?.cls || 'gray'}`">
        {{ jobStatusMeta[job.status]?.label || job.status }}
      </span>
      <div class="job-task-row">
        <span class="job-task-id mono">{{ job.id }}</span>
        <button type="button" class="btn btn-sec btn-sm job-copy-btn" @click="copyTaskId">复制</button>
      </div>
      <div class="job-run-progress">{{ job.stage || '—' }} / {{ job.progress ?? 0 }}%</div>
      <div v-if="job.cancel_requested && activeJobStatuses.has(job.status)" class="job-subtext">取消请求中</div>
    </td>
    <td>
      <div class="job-doc">
        <span class="job-doc-code mono">{{ job.doc_code || '未编号' }}</span>
        <span class="job-doc-name" :title="job.doc_name">{{ job.doc_name || '未命名' }}</span>
        <span class="job-file-id mono" :title="job.file_id">{{ job.file_id }}</span>
      </div>
    </td>
    <td>
      <div class="job-time">开始 {{ formatTime(job.started_at) }}</div>
      <div class="job-time">结束 {{ formatTime(job.completed_at) }}</div>
    </td>
    <td class="job-error" :title="job.error || job.run_error_message || ''">
      {{ job.error || job.run_error_message || '—' }}
    </td>
    <td>
      <button
        v-if="activeJobStatuses.has(job.status)"
        class="btn btn-sec btn-sm"
        :disabled="!canCancel"
        @click="emit('cancel')"
      >
        {{ canceling ? '取消中' : '取消' }}
      </button>
      <span v-else class="job-subtext">—</span>
    </td>
  </tr>
</template>

<style scoped>
.job-subtext {
  margin-top: 5px;
  color: var(--color-text-tertiary);
  font-size: 12px;
}

.job-task-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 6px;
  align-items: start;
  margin-top: 6px;
}

.job-task-id {
  color: var(--color-text-tertiary);
  font-size: 11px;
  line-height: 1.35;
  word-break: break-all;
}

.job-copy-btn {
  padding: 2px 6px;
  font-size: 11px;
  line-height: 1.4;
}

.job-run-progress {
  margin-top: 5px;
  color: var(--color-text-secondary);
  font-size: 12px;
}

.job-doc {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.job-doc-code {
  color: var(--main-600);
  font-size: 12px;
  font-weight: 600;
}

.job-doc-name {
  overflow: hidden;
  color: var(--color-text);
  font-size: 13px;
  font-weight: 550;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.job-file-id {
  overflow: hidden;
  color: var(--color-text-tertiary);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.job-time {
  margin-bottom: 3px;
  color: var(--color-text-secondary);
  font-size: 12px;
}

.job-error {
  overflow: hidden;
  color: var(--color-error-700);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
