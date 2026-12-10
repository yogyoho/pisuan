<template>
  <!-- [pisuan-custom] 通用域壳：与 EiaDataLayout 同款 chrome 配方（216px 侧栏 + 分组导航 + 返回知识工厂），
       承载与环评域平级的语料加工通用管线；规范库加工为独立治理工作台 -->
  <div class="factory-chrome">
    <aside class="chrome-side" :class="{ collapsed: sideCollapsed }">
      <div class="chrome-brand">
        <div class="brand-text">
          <h1>通用域·数据加工</h1>
          <p>语料加工通用管线</p>
        </div>
        <button
          class="side-toggle"
          :title="sideCollapsed ? '展开菜单' : '收起菜单'"
          :aria-label="sideCollapsed ? '展开菜单' : '收起菜单'"
          @click="sideCollapsed = !sideCollapsed"
        >
          <PanelLeftOpen v-if="sideCollapsed" :size="16" />
          <PanelLeftClose v-else :size="16" />
        </button>
      </div>
      <div class="chrome-overview">
        <button
          class="nav-item"
          :class="{ on: route.path === '/domain-factory/general/overview' }"
          :title="sideCollapsed ? '总览' : undefined"
          @click="router.push('/domain-factory/general/overview')"
        >
          <LayoutDashboard :size="16" />
          <span>总览</span>
        </button>
      </div>
      <div v-for="g in visibleGroups" :key="g.label" class="chrome-group">
        <div class="g-label">
          {{ g.label }} <span v-if="g.tag" class="g-tag">{{ g.tag }}</span>
        </div>
        <button
          v-for="it in g.items"
          :key="it.label"
          class="nav-item"
          :class="{ on: it.to && route.path === it.to }"
          :title="sideCollapsed ? it.label : undefined"
          @click="onNav(it)"
        >
          <component :is="it.icon" :size="16" />
          <span>{{ it.label }}</span>
        </button>
      </div>
      <div class="chrome-foot">
        <button :title="sideCollapsed ? '返回知识工厂' : undefined" @click="router.push('/domain-factory')">
          <CornerDownLeft :size="16" />
          <span>返回知识工厂</span>
        </button>
      </div>
    </aside>
    <main class="chrome-main">
      <!-- 画布零内边距（EiaDataLayout 同款）：各功能屏根节点 .ewp 自带 20/24/40 边距，
           总览屏直出 Landing 全幅背景 -->
      <div class="chrome-canvas">
        <!-- 通用域 AntD 控件基准字号 13px（输入框/输入域/下拉/表格单元格/表单 label）；
             token 经 provide/inject 穿透 teleport 弹层，且只作用于通用域子树，不影响环评域 -->
        <a-config-provider :theme="providerTheme">
          <router-view />
        </a-config-provider>
      </div>
    </main>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  BookOpen,
  Box,
  ClipboardList,
  CornerDownLeft,
  Inbox,
  LayoutDashboard,
  ListChecks,
  PanelLeftClose,
  PanelLeftOpen,
  Rows3,
  ShieldCheck,
  FileSearch,
  Zap
} from '@lucide/vue'
import { useUserStore } from '@/modules/identity'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
// 通用域控件基准：AntD 默认 14px/10px 圆角与数据工厂配方（13px 正文、按钮/输入 6px 圆角）不一致，
// 统一收敛；borderRadiusLG 不覆写——卡片/弹层保持 8px，与 EIA card 配方一致
const providerTheme = { token: { fontSize: 13, borderRadius: 6 } }

const groups = [
  {
    label: '加工管线',
    tag: '3 页',
    items: [
      { to: '/domain-factory/general/data-sources', label: '数据加工', icon: Inbox },
      { to: '/domain-factory/general/workbench', label: '人工复核', icon: ClipboardList },
      { to: '/domain-factory/general/attribution', label: '归属管理', icon: Rows3 }
    ]
  }
]

const adminGroups = [
  {
    label: '数据与工具',
    tag: '3 页',
    items: [
      { to: '/domain-factory/general/regulation-library', label: '规范库加工', icon: ShieldCheck },
      { to: '/domain-factory/general/standard-governance', label: '标准限值治理', icon: ListChecks },
      { to: '/domain-factory/general/quality-report', label: '质量报告', icon: FileSearch }
    ]
  },
  {
    label: '平台配置',
    tag: '3 页',
    items: [
      { to: '/domain-factory/general/outline-template', label: '大纲模板', icon: BookOpen },
      { to: '/domain-factory/general/entity-builder', label: '实体构建', icon: Box },
      { to: '/domain-factory/general/prompt-config', label: 'Prompt管理', icon: Zap }
    ]
  }
]

const onNav = (it) => {
  router.push(it.to)
}

// 平台配置组仅管理员可见
const visibleGroups = computed(() => (userStore.isAdmin ? [...groups, ...adminGroups] : groups))

// 侧栏折叠状态本地持久化：仅通用域壳自身记忆，刷新后保持
const SIDE_COLLAPSED_KEY = 'general_side_collapsed'
const sideCollapsed = ref(localStorage.getItem(SIDE_COLLAPSED_KEY) === '1')
watch(sideCollapsed, (v) => localStorage.setItem(SIDE_COLLAPSED_KEY, v ? '1' : '0'))

</script>

<style lang="less" scoped>
.factory-chrome {
  display: flex;
  width: 100%;
  height: 100%;
  min-width: 0;
}

.chrome-side {
  display: flex;
  flex-direction: column;
  flex: none;
  width: 216px;
  overflow: hidden auto;
  background: var(--gray-0);
  border-right: 1px solid var(--gray-200);
  transition: width 0.2s ease;

  &.collapsed {
    width: 56px;

    .chrome-brand {
      justify-content: center;
      padding: 12px 8px;
    }

    .brand-text {
      display: none;
    }

    .g-label {
      display: none;
    }

    .nav-item {
      justify-content: center;
      padding: 7px 0;
    }

    .nav-item span,
    .chrome-foot button span {
      display: none;
    }

    .chrome-foot {
      padding: 12px 8px;

      button {
        justify-content: center;
        padding: 6px 0;
      }
    }
  }
}

.chrome-brand {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 18px 16px 12px;
  border-bottom: 1px solid var(--gray-200);

  .brand-text {
    min-width: 0;
    white-space: nowrap;
  }

  h1 {
    font-size: 14px;
    font-weight: 600;
    letter-spacing: 0.5px;
    color: var(--gray-800);
  }

  p {
    margin-top: 2px;
    font-size: 11px;
    color: var(--color-text-tertiary);
  }
}

.side-toggle {
  appearance: none;
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  margin-top: 2px;
  border: none;
  border-radius: 6px;
  background: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  transition:
    background 0.15s,
    color 0.15s;

  &:hover {
    background: var(--gray-50);
    color: var(--color-text);
  }
}

.chrome-overview {
  padding: 12px 8px 0;
}

.chrome-group {
  padding: 12px 8px 4px;
}

.g-label {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 8px 6px;
  font-size: var(--type-caption-size);
  font-weight: var(--type-weight-medium);
  color: var(--color-text-tertiary);

  .g-tag {
    padding: 0 5px;
    border-radius: 4px;
    background: var(--main-50);
    color: var(--main-600);
    font-size: 10px;
    font-weight: var(--type-weight-medium);
  }
}

.nav-item {
  appearance: none;
  background: none;
  border: none;
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  margin-bottom: 2px;
  padding: 7px 10px;
  border-radius: 6px;
  font-size: 13px;
  text-align: left;
  white-space: nowrap;
  color: var(--color-text-secondary);
  cursor: pointer;
  transition:
    background 0.15s,
    color 0.15s;

  &:hover {
    background: var(--gray-50);
    color: var(--color-text);
  }

  &.on {
    background: var(--main-50);
    color: var(--main-600);
    font-weight: 600;
  }
}

.chrome-foot {
  margin-top: auto;
  padding: 12px 16px;
  border-top: 1px solid var(--gray-200);

  button {
    appearance: none;
    background: none;
    border: none;
    display: flex;
    align-items: center;
    gap: 8px;
    width: 100%;
    padding: 6px 8px;
    border-radius: 6px;
    font-size: 12px;
    white-space: nowrap;
    color: var(--color-text-secondary);
    cursor: pointer;

    &:hover {
      background: var(--gray-50);
      color: var(--color-text);
    }
  }
}

.chrome-main {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
}

.chrome-canvas {
  padding: 0;
}

/* 暗色：选中底/组标签底提亮一档（EiaDataLayout 同款） */
:root.dark .factory-chrome {
  .nav-item.on {
    background: var(--main-100);
  }

  .g-label .g-tag {
    background: var(--main-100);
  }
}
</style>
