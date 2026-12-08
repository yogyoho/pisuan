<script setup>
import { computed, ref, watch } from 'vue'
import { Box, ChevronRight, Folder, FolderOpen, Plus, Search, Trash2 } from '@lucide/vue'

const props = defineProps({
  treeData: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  selectedKeys: { type: Array, default: () => [] }
})

const emit = defineEmits(['select', 'delete'])

const searchKeyword = ref('')
const expandedKeys = ref([])
const autoExpandParent = ref(true)

// 数据刷新后展开全部分类；用户手动的展开/收起在 handleExpand 里覆盖
watch(
  () => props.treeData,
  (nodes) => {
    if (nodes.length) expandedKeys.value = nodes.map((node) => node.key)
  },
  { immediate: true }
)

// 选中的实体可能有更深层级的父节点：确保其所在分类是展开的
watch(
  () => props.selectedKeys,
  (keys) => {
    const key = keys[0]
    if (!key?.startsWith('entity_')) return
    const parent = props.treeData.find((domain) =>
      domain.children?.some((child) => child.key === key)
    )
    if (parent && !expandedKeys.value.includes(parent.key)) {
      expandedKeys.value = [...expandedKeys.value, parent.key]
    }
  },
  { immediate: true }
)

const filteredTreeData = computed(() => {
  if (!searchKeyword.value) return props.treeData
  const keyword = searchKeyword.value.toLowerCase()
  const filter = (nodes) =>
    nodes
      .map((node) => {
        const match = (node.search_text || node.title).toLowerCase().includes(keyword)
        const filtered = node.children ? filter(node.children) : []
        if (match || filtered.length) {
          return { ...node, children: filtered.length ? filtered : node.children }
        }
        return null
      })
      .filter((node) => node !== null)
  return filter(props.treeData)
})

const handleSearch = () => {
  if (searchKeyword.value) autoExpandParent.value = true
}

// 标题命中高亮：按关键词切段，命中段用 <mark> 包起来（文本插值，不走 v-html）
const highlightParts = (text) => {
  const keyword = searchKeyword.value.trim().toLowerCase()
  const source = text || ''
  if (!keyword || !source) return [{ text: source, hit: false }]
  const lower = source.toLowerCase()
  const parts = []
  let cursor = 0
  while (cursor < source.length) {
    const index = lower.indexOf(keyword, cursor)
    if (index < 0) {
      parts.push({ text: source.slice(cursor), hit: false })
      break
    }
    if (index > cursor) parts.push({ text: source.slice(cursor, index), hit: false })
    parts.push({ text: source.slice(index, index + keyword.length), hit: true })
    cursor = index + keyword.length
  }
  return parts
}

const handleExpand = (keys) => {
  expandedKeys.value = keys
  autoExpandParent.value = false
}

const handleSelect = (keys) => {
  emit('select', keys?.[0] || '')
}

const handleDelete = (entityId) => emit('delete', entityId)
</script>

<template>
  <div class="left-panel">
    <div class="panel-header">
      <a-input
        v-model:value="searchKeyword"
        placeholder="搜索实体..."
        allow-clear
        @change="handleSearch"
      >
        <template #prefix><Search :size="14" aria-hidden="true" /></template>
      </a-input>
    </div>
    <div class="taxonomy-tree">
      <a-spin :spinning="loading">
        <a-tree
          v-if="filteredTreeData.length > 0"
          :tree-data="filteredTreeData"
          :selected-keys="selectedKeys"
          :expanded-keys="expandedKeys"
          :auto-expand-parent="autoExpandParent"
          :open-animation="false"
          @select="handleSelect"
          @expand="handleExpand"
        >
          <template #switcherIcon="{ expanded, isLeaf }">
            <ChevronRight
              v-if="!isLeaf"
              :size="14"
              class="tree-switcher-icon"
              :class="{ 'is-open': expanded }"
              aria-hidden="true"
            />
          </template>
          <template #title="{ title, count, entity_id, isNew, expanded }">
            <div class="tree-node-row">
              <span v-if="isNew" class="tree-node-icon new-icon">
                <Plus :size="13" aria-hidden="true" />
              </span>
              <span v-else-if="entity_id" class="tree-node-icon entity-icon">
                <Box :size="14" aria-hidden="true" />
              </span>
              <span v-else class="tree-node-icon domain-icon">
                <FolderOpen v-if="expanded" :size="14" aria-hidden="true" />
                <Folder v-else :size="14" aria-hidden="true" />
              </span>
              <span class="tree-node-title" :title="title">
                <template v-for="(part, index) in highlightParts(title)" :key="index">
                  <mark v-if="part.hit">{{ part.text }}</mark>
                  <template v-else>{{ part.text }}</template>
                </template>
              </span>
              <span v-if="count != null" class="tree-node-count">{{ count }}</span>
              <!-- 删除确认统一由页面弹（含引用影响面），这里只发意图 -->
              <button
                v-if="entity_id && !isNew"
                type="button"
                class="tree-delete-icon lucide-icon-btn"
                :aria-label="'删除实体 ' + title"
                @click.stop="handleDelete(entity_id)"
              >
                <Trash2 :size="12" aria-hidden="true" />
              </button>
            </div>
          </template>
        </a-tree>
        <a-empty v-else :description="treeData.length === 0 ? '暂无分类数据' : '未找到匹配实体'" />
      </a-spin>
    </div>
  </div>
</template>

<style scoped lang="less">
.left-panel {
  width: 280px;
  background: var(--gray-0);
  border-radius: 8px;
  border: 1px solid var(--gray-150);
  padding: 16px;
  overflow: hidden;
  display: flex;
  flex-direction: column;

  .panel-header {
    margin-bottom: 12px;
  }

  .taxonomy-tree {
    flex: 1;
    overflow-y: auto;
    scrollbar-width: thin;
    scrollbar-color: var(--gray-300) transparent;

    &::-webkit-scrollbar {
      width: 8px;
    }
    &::-webkit-scrollbar-thumb {
      background: var(--gray-200);
      border-radius: 999px;
      border: 2px solid transparent;
      background-clip: content-box;
    }
    &::-webkit-scrollbar-thumb:hover {
      background: var(--gray-300);
      background-clip: content-box;
    }

    :deep(.ant-tree) {
      background: transparent;
      padding: 0;
      color: var(--gray-700);
      font-size: 13px;
    }

    :deep(.ant-tree-treenode) {
      position: relative;
      align-items: center;
      width: 100%;
      padding: 0 !important;
      border-radius: 6px;
      outline: none;
    }

    // 隐藏 a-tree 的缩进占位，实体与新建行的 20px 缩进由内容层接管
    :deep(.ant-tree-indent) {
      display: none;
    }

    :deep(.ant-tree-switcher) {
      display: flex;
      flex: none;
      align-items: center;
      justify-content: center;
      width: 18px;
      height: 36px;
      margin: 0;
      border-radius: 4px;
      color: var(--gray-500);
      transition:
        background-color 0.14s,
        color 0.14s;
    }

    :deep(.ant-tree-switcher:hover) {
      background: var(--gray-100);
      color: var(--gray-700);
    }

    :deep(.ant-tree-switcher-noop) {
      display: none;
    }

    :deep(.tree-switcher-icon) {
      transition: transform 0.15s;
    }

    :deep(.tree-switcher-icon.is-open) {
      transform: rotate(90deg);
    }

    // 显式高度与节点行一致，避免 wrapper 以内容高度塌陷导致选中背景不铺满
    :deep(.ant-tree-node-content-wrapper) {
      display: flex;
      flex: 1;
      align-items: center;
      min-width: 0;
      height: 36px;
      padding: 0 6px 0 0;
      border-radius: 7px;
      background: transparent;
    }

    :deep(.entity-tree-domain .ant-tree-node-content-wrapper) {
      height: 42px;
    }

    :deep(.ant-tree .ant-tree-node-content-wrapper:hover) {
      background: var(--gray-50);
    }

    :deep(.ant-tree-title) {
      display: block;
      flex: 1;
      height: 100%;
      min-width: 0;
    }

    // 选中态只作用于实体；分类被点击时不产生第二套高亮
    :deep(.entity-tree-entity.ant-tree-treenode-selected .ant-tree-node-content-wrapper) {
      background: var(--main-50);
    }

    :deep(.entity-tree-entity.ant-tree-treenode-selected .tree-node-title) {
      color: var(--main-700);
      font-weight: 600;
    }

    :deep(.entity-tree-entity.ant-tree-treenode-selected .ant-tree-node-content-wrapper .tree-node-row .entity-icon) {
      background: var(--main-600);
      color: var(--color-on-primary);
    }

    :deep(.entity-tree-domain) {
      min-height: 42px;
    }

    :deep(.entity-tree-domain .ant-tree-switcher) {
      height: 42px;
    }

    :deep(.entity-tree-domain .tree-node-title) {
      color: var(--gray-800);
      font-weight: 600;
    }

    // 实体与新建行是分类的子级；20px 缩进放在内容层，整行背景仍从行首铺开
    :deep(.entity-tree-entity),
    :deep(.entity-tree-new) {
      min-height: 36px;
    }

    :deep(.entity-tree-entity .ant-tree-node-content-wrapper),
    :deep(.entity-tree-new .ant-tree-node-content-wrapper) {
      padding-left: 20px;
    }

    :deep(.entity-tree-entity .tree-node-title) {
      font-weight: 400;
    }

    :deep(.entity-tree-entity .ant-tree-node-content-wrapper:hover .entity-icon) {
      background: var(--main-50);
      color: var(--main-600);
    }

    :deep(.entity-tree-new .tree-node-title) {
      color: var(--gray-500);
      font-size: 12.5px;
      font-weight: 400;
    }

    :deep(.entity-tree-new .ant-tree-node-content-wrapper:hover) {
      background: var(--main-10);
    }

    :deep(.entity-tree-new:hover .tree-node-title) {
      color: var(--main-600);
    }

    :deep(.entity-tree-new:hover .new-icon) {
      border-color: var(--main-300);
      background: var(--main-10);
      color: var(--main-500);
    }

    .tree-node-row {
      display: flex;
      align-items: center;
      gap: 9px;
      width: 100%;
      min-width: 0;
      height: 100%;
    }

    .tree-node-icon {
      display: flex;
      flex: none;
      align-items: center;
      justify-content: center;
    }

    .domain-icon {
      width: 26px;
      height: 26px;
      border-radius: 7px;
      background: var(--main-50);
      color: var(--main-600);
    }

    .entity-icon {
      width: 24px;
      height: 24px;
      border-radius: 6px;
      background: var(--gray-100);
      color: var(--gray-600);
      transition:
        background-color 0.14s,
        color 0.14s;
    }

    .new-icon {
      width: 24px;
      height: 24px;
      border: 1px dashed var(--gray-300);
      border-radius: 6px;
      background: transparent;
      color: var(--gray-500);
    }

    .tree-node-title {
      flex: 1;
      min-width: 0;
      overflow: hidden;
      font-weight: 500;
      text-overflow: ellipsis;
      white-space: nowrap;

      mark {
        padding: 0 1px;
        border-radius: 2px;
        background: var(--color-warning-100);
        color: inherit;
      }
    }

    .tree-node-count {
      display: inline-flex;
      flex: none;
      align-items: center;
      height: 18px;
      padding: 0 7px;
      border-radius: 999px;
      background: var(--gray-100);
      color: var(--gray-600);
      font-size: 11px;
      font-weight: 500;
      font-variant-numeric: tabular-nums;
    }

    .tree-delete-icon {
      display: flex;
      flex: none;
      align-items: center;
      justify-content: center;
      width: 20px;
      height: 20px;
      margin-left: 2px;
      padding: 0;
      border: 0;
      border-radius: 4px;
      background: transparent;
      color: var(--gray-400);
      cursor: pointer;
      opacity: 0;
      pointer-events: none;
      transition:
        opacity 0.14s,
        color 0.14s,
        background-color 0.14s;

      &:hover {
        color: var(--color-error-500);
        background: var(--color-error-50);
      }

      &:focus {
        opacity: 1;
        pointer-events: auto;
        outline: 2px solid var(--main-500);
        outline-offset: 1px;
      }
    }

    .tree-node-row:hover .tree-delete-icon,
    .tree-node-row:focus-within .tree-delete-icon {
      opacity: 1;
      pointer-events: auto;
    }
  }
}
</style>
