<script setup>
import { watch } from 'vue'
import { Modal } from 'ant-design-vue'
import { Info, RotateCcw, Trash2 } from '@lucide/vue'

// 回收站：软删实体列表。恢复与彻底删除都交给页面（composable 里带 reload 与提示），
// 本组件只负责展示与二次确认，避免状态在两处维护。
const props = defineProps({
  trash: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  categories: { type: Array, default: () => [] }
})
const emit = defineEmits(['restore', 'purge', 'open'])

const open = defineModel('open', { type: Boolean, default: false })

// 每次打开都重新拉取：回收站内容会随他人操作变化
watch(open, (visible) => {
  if (visible) emit('open')
})

const categoryLabel = (code) =>
  props.categories.find((item) => item.code === code)?.name_cn || code || '未分类'

const formatTime = (value) => (value ? new Date(value).toLocaleString('zh-CN') : '-')

const confirmPurge = (entity) => {
  Modal.confirm({
    title: `彻底删除「${entity.name_cn || entity.entity_key}」？`,
    content:
      '彻底删除后该实体定义（含属性与关系规则）从库中移除，无法恢复；模板与报告参数里的引用会变成悬空字符串。',
    okText: '彻底删除',
    cancelText: '取消',
    okButtonProps: { danger: true },
    onOk: () => emit('purge', entity.entity_id)
  })
}
</script>

<template>
  <a-drawer v-model:open="open" :width="520" placement="right">
    <template #title>
      <div class="drawer-title">
        <Trash2 :size="15" />
        <span>回收站</span>
        <span v-if="trash.length" class="count">{{ trash.length }}</span>
      </div>
    </template>
    <p class="hint">
      <Info :size="16" />
      <span>
        删除的实体先进入回收站，可随时恢复到原分类；彻底删除才是不可逆操作。回收站里的实体不参与
        实体树、泛化提示词、导出与引用扫描。
      </span>
    </p>
    <a-spin :spinning="loading">
      <div class="trash-list">
        <div v-for="entity in trash" :key="entity.entity_id" class="trash-row">
          <div class="meta">
            <div class="name" :title="entity.name_cn || entity.entity_key">
              {{ entity.name_cn || entity.entity_key }}
            </div>
            <div class="sub">
              <code>{{ entity.entity_key }}</code>
              <span>· {{ categoryLabel(entity.category) }}</span>
              <span class="time">· 删除于 {{ formatTime(entity.deleted_at) }}</span>
            </div>
          </div>
          <div class="actions">
            <button class="act act-restore" @click="emit('restore', entity.entity_id)">
              <RotateCcw :size="13" /> 恢复
            </button>
            <button class="act act-purge" @click="confirmPurge(entity)">
              <Trash2 :size="13" /> 彻底删除
            </button>
          </div>
        </div>
        <div v-if="!trash.length && !loading" class="empty">
          <a-empty description="回收站是空的" />
          <p>删除实体后会暂存在这里，可随时恢复或彻底清除。</p>
        </div>
      </div>
    </a-spin>
  </a-drawer>
</template>

<style scoped lang="less">
/* a-drawer teleport 到 body，拿不到 .ewp 命名空间的 factory-ui 配方，
   按钮与提示条在组件内按 data-factory-ui.md §3.1/§3.14 落地。 */
.drawer-title {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-text);

  .count {
    min-width: 20px;
    height: 18px;
    padding: 0 6px;
    border-radius: 999px;
    background: var(--gray-100);
    color: var(--gray-600);
    font-size: 11px;
    font-weight: 600;
    line-height: 1;
    font-variant-numeric: tabular-nums;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }
}

.hint {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 12px;
  padding: 9px 12px;
  border-radius: 6px;
  background: var(--color-info-50);
  color: var(--color-info-700);
  font-size: 12px;
  line-height: 1.7;

  svg {
    flex: none;
    margin-top: 2px;
  }
}

.trash-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.trash-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border: 1px solid var(--gray-150);
  border-radius: 8px;
  background: var(--gray-0);
  transition:
    border-color 0.15s,
    background 0.15s;

  &:hover {
    border-color: var(--gray-200);
    background: var(--gray-50);
  }

  .meta {
    min-width: 0;

    .name {
      font-weight: 500;
      color: var(--gray-900);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .sub {
      display: flex;
      flex-wrap: wrap;
      gap: 4px;
      margin-top: 2px;
      color: var(--gray-500);
      font-size: 12px;

      code {
        color: var(--gray-700);
        background: var(--gray-100);
        border-radius: 4px;
        padding: 1px 6px;
      }

      .time {
        font-variant-numeric: tabular-nums;
      }
    }
  }

  .actions {
    display: flex;
    flex-shrink: 0;
    gap: 8px;
  }
}

/* 恢复 = 正向主操作（主色浅底）；彻底删除 = 不可逆危险操作（静默错误色，红色只用于危险语义） */
.act {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 26px;
  padding: 0 10px;
  border: 1px solid transparent;
  border-radius: 6px;
  font-size: 12px;
  font-family: inherit;
  white-space: nowrap;
  cursor: pointer;
  transition: all 0.15s;

  &.act-restore {
    background: var(--main-50);
    color: var(--main-600);

    &:hover {
      border-color: var(--main-400);
      color: var(--main-700);
    }
  }

  &.act-purge {
    background: var(--color-error-50);
    color: var(--color-error-700);

    &:hover {
      border-color: var(--color-error-500);
      color: var(--color-error-900);
    }
  }
}

.empty {
  padding: 32px 0 24px;
  text-align: center;

  p {
    margin: 0;
    font-size: 12px;
    color: var(--color-text-tertiary);
  }
}
</style>
