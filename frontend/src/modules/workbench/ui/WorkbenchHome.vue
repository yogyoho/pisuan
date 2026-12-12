<template>
  <div class="workbench-page">
    <header class="wb-page-head">
      <div class="wb-ph-icon"><LayoutDashboard :size="18" /></div>
      <div>
        <h2>工作台</h2>
        <div class="wb-ph-sub">选择写作应用发起任务，或继续已有报告项目。</div>
      </div>
      <div class="wb-ph-actions">
        <a-input v-model:value="searchText" class="wb-search" placeholder="搜索报告或项目" allow-clear>
          <template #prefix><Search :size="15" /></template>
        </a-input>
      </div>
    </header>

    <div class="wb-filter-bar" role="group" aria-label="按写作应用筛选报告项目">
      <button
        v-for="item in filterItems"
        :key="item.code"
        type="button"
        class="wb-filter-pill"
        :class="{ 'is-active': selectedApp === item.code }"
        :aria-pressed="selectedApp === item.code"
        @click="selectApplication(item.code)"
      >
        <span>{{ item.name }}</span>
        <span class="wb-pill-count">{{ item.count }}</span>
      </button>
    </div>

    <div v-if="error" class="wb-alert">
      <a-alert type="error" :message="error" show-icon />
    </div>

    <div class="wb-grid">
      <!-- 左栏：写作应用（任务入口） -->
      <aside class="wb-panel wb-apps" aria-label="写作应用">
        <header class="wb-panel-head">
          <div>
            <h2>写作应用</h2>
            <p>选择应用，直接发起新任务</p>
          </div>
          <span class="wb-panel-badge">{{ applications.length }} 个应用</span>
        </header>
        <p class="wb-panel-hint">
          写作应用是任务入口。点击应用或「新建任务」进入对话；「查看项目」只切换项目列表筛选。
        </p>
        <div class="wb-app-list">
          <article
            v-for="(application, index) in applications"
            :key="application.code"
            class="wb-app-card"
            role="button"
            tabindex="0"
            :aria-label="`新建${application.name}任务`"
            @click="createTaskFor(application)"
            @keydown.enter.prevent="createTaskFor(application)"
          >
            <div class="wb-app-card-top">
              <span class="wb-app-icon" :class="appTone(index)"><LayoutDashboard :size="17" /></span>
              <div class="wb-app-card-copy">
                <div class="wb-app-card-title-row">
                  <h3>{{ application.name }}</h3>
                  <span class="wb-app-count" :class="{ 'is-empty': !application.project_count }">
                    {{ application.project_count ? `${application.project_count} 个项目` : '暂无项目' }}
                  </span>
                </div>
              </div>
            </div>
            <p v-if="application.description" class="wb-app-desc">{{ application.description }}</p>
            <div class="wb-app-agent">
              <span class="wb-agent-dot">写</span>
              <span>写作 Agent</span>
            </div>
            <div class="wb-app-actions">
              <button
                type="button"
                class="wb-app-link"
                :disabled="!application.project_count"
                @click.stop="selectApplication(application.code)"
              >
                {{ application.project_count ? `查看 ${application.project_count} 个项目` : '还没有项目' }}
              </button>
              <button type="button" class="wb-btn-create" @click.stop="createTaskFor(application)">
                <Plus :size="13" />新建任务
              </button>
            </div>
          </article>
          <p v-if="error && !applications.length" class="wb-empty-inline is-error">应用入口加载失败。</p>
          <p v-else-if="!loading && !applications.length" class="wb-empty-inline">还没有可用的报告类型。</p>
        </div>
        <div class="wb-panel-footnote">
          <Info :size="13" />
          <span>应用由报告类型提供，执行 Agent 可在创建任务时确认。</span>
        </div>
      </aside>

      <!-- 中栏：报告项目 -->
      <section class="wb-panel wb-projects" aria-label="报告项目">
        <header class="wb-panel-head">
          <div>
            <h2>报告项目</h2>
            <p>{{ projectCountHint }}</p>
          </div>
          <button
            type="button"
            class="wb-icon-btn"
            :class="{ 'is-spinning': loading }"
            aria-label="刷新项目"
            title="刷新项目"
            @click="refresh"
          >
            <RefreshCw :size="15" />
          </button>
        </header>

        <div v-if="loading" class="wb-loading">
          <span v-for="row in 5" :key="row" class="wb-skeleton-line" :class="{ 'is-medium': row % 2 === 0 }"></span>
        </div>

        <div v-else-if="filteredProjects.length" class="wb-project-list">
          <article
            v-for="project in filteredProjects"
            :key="project.id"
            class="wb-project"
            :class="{ 'is-selected': project.id === selectedProjectId }"
            tabindex="0"
            :aria-label="`${project.title}，${projectStatus(project).label}`"
            @click="selectedProjectId = project.id"
            @keydown.enter.prevent="selectedProjectId = project.id"
          >
            <div class="wb-project-title-row">
              <button type="button" class="wb-project-name" @click.stop="openConversation(project)">
                {{ project.title }}
              </button>
              <span class="wb-status-pill" :class="`tone-${projectStatus(project).tone}`">
                {{ projectStatus(project).label }}
              </span>
            </div>
            <p class="wb-project-meta">
              <span>{{ project.report_type_name || '报告' }}</span>
              <span class="wb-meta-dot">·</span>
              <span>{{ project.thread_id ? '来自对话' : '未绑定对话' }}</span>
              <span v-if="project.review_count" class="wb-chip is-warning">审阅 {{ project.review_count }}</span>
              <span v-if="project.pending_data_count" class="wb-chip is-warning">数据 {{ project.pending_data_count }}</span>
              <span v-if="project.pending_param_count" class="wb-chip is-info">参数 {{ project.pending_param_count }}</span>
            </p>
            <p class="wb-project-recent">
              <Clock :size="12" />
              <span>最近编辑 <b>{{ project.recent_chapter?.title || '—' }}</b></span>
              <span class="wb-meta-dot">·</span>
              <span>{{ formatTime(project.updated_at) }}</span>
            </p>
            <div class="wb-project-foot">
              <div class="wb-quick-links">
                <button type="button" :disabled="!project.thread_available" @click.stop="openFiles(project)">文件</button>
                <button type="button" :disabled="!project.thread_available" @click.stop="openConversation(project, 'context')">上下文</button>
                <button type="button" :disabled="!project.thread_available" @click.stop="openConversation(project, 'memory')">记忆</button>
              </div>
              <div class="wb-project-owner">
                <span class="wb-agent-avatar">{{ agentInitial(project) }}</span>
                <span class="wb-agent-name">{{ agentLabel(project) }}</span>
                <button
                  v-if="project.thread_available"
                  type="button"
                  class="wb-enter-btn"
                  @click.stop="openConversation(project)"
                >
                  进入对话 <ArrowRight :size="12" />
                </button>
                <button
                  v-else
                  type="button"
                  class="wb-enter-btn"
                  @click.stop="createTaskFor(appByCode(project.report_type_code))"
                >
                  新建任务 <Plus :size="12" />
                </button>

              </div>
            </div>
          </article>
        </div>

        <div v-else class="wb-empty-state">
          <span class="wb-empty-icon"><Inbox :size="22" /></span>
          <strong>{{ selectedApp ? '该应用下还没有报告项目' : '没有匹配的报告项目' }}</strong>
          <p>{{ selectedApp ? '可以从左侧写作应用直接新建任务；创建后会出现在这个列表中。' : '调整搜索词后再试，或清除筛选查看全部项目。' }}</p>
          <div class="wb-empty-actions">
            <a-button @click="clearFilters">{{ selectedApp ? '查看全部项目' : '清除搜索' }}</a-button>
          </div>
        </div>
      </section>

      <!-- 右栏：当前项目上下文 -->
      <aside class="wb-context-panel" aria-label="当前项目上下文">
        <template v-if="selectedProject">
          <section class="wb-card">
            <header class="wb-card-head">
              <h2>当前项目</h2>
              <span class="wb-status-pill" :class="`tone-${projectStatus(selectedProject).tone}`">
                {{ projectStatus(selectedProject).label }}
              </span>
            </header>
            <h3 class="wb-current-title">{{ selectedProject.title }}</h3>
            <p class="wb-current-meta">
              {{ selectedProject.report_type_name || '报告' }} ·
              {{ selectedProject.thread_id ? '来自对话' : '未绑定对话' }}
            </p>
            <p class="wb-current-recent">
              <Clock :size="12" />
              <span>最近编辑 <b>{{ selectedProject.recent_chapter?.title || '—' }}</b></span>
              <span class="wb-meta-dot">·</span>
              <span>{{ formatTime(selectedProject.updated_at) }}</span>
            </p>
            <div class="wb-context-links">
              <button type="button" :disabled="!selectedProject.thread_available" @click="openFiles(selectedProject)">文件</button>
              <button type="button" :disabled="!selectedProject.thread_available" @click="openConversation(selectedProject, 'context')">上下文</button>
              <button type="button" :disabled="!selectedProject.thread_available" @click="openConversation(selectedProject, 'memory')">记忆</button>
            </div>
            <a-button
              v-if="selectedProject.thread_available"
              type="primary"
              block
              @click="openConversation(selectedProject)"
            >
              进入对话
            </a-button>
            <a-button
              v-else
              type="primary"
              block
              @click="createTaskFor(appByCode(selectedProject.report_type_code))"
            >
              从应用新建任务
            </a-button>
            <p v-if="!selectedProject.thread_available" class="wb-inline-hint">
              该项目还没有来源对话；新建任务会进入新对话。
            </p>

          </section>

          <section class="wb-card">
            <header class="wb-card-head">
              <h2>待处理</h2>
              <span>{{ selectedTodos.length }} 项</span>
            </header>
            <div v-if="selectedTodos.length" class="wb-todo-list">
              <button
                v-for="todo in selectedTodos.slice(0, 6)"
                :key="todo.key"
                type="button"
                class="wb-todo-row"
                @click="openConversation(selectedProject)"
              >
                <span class="wb-todo-kind" :class="`is-${todo.tone}`">{{ todo.tag }}</span>
                <span class="wb-todo-copy"><strong>{{ todo.label }}</strong></span>
                <ChevronRight :size="13" />
              </button>
            </div>
            <p v-else class="wb-context-empty"><CheckCircle2 :size="14" />暂无待处理事项</p>
          </section>

          <section class="wb-card">
            <header class="wb-card-head">
              <h2>最近文件</h2>
              <span>{{ selectedArtifacts.length }} 个</span>
            </header>
            <div v-if="selectedArtifacts.length" class="wb-file-list">
              <button
                v-for="artifact in selectedArtifacts.slice(0, 5)"
                :key="artifact.path"
                type="button"
                class="wb-file-row"
                @click="openArtifact(artifact)"
              >
                <span class="wb-file-icon"><FileText :size="14" /></span>
                <span class="wb-file-copy">
                  <strong>{{ artifact.name || artifact.path }}</strong>
                  <small>{{ formatTime(artifact.updated_at) }}</small>
                </span>
                <ExternalLink :size="13" />
              </button>
            </div>
            <p v-else-if="artifactsError" class="wb-context-empty is-error">{{ artifactsError }}</p>
            <p v-else class="wb-context-empty"><FolderOpen :size="14" />这个项目还没有最近交付文件。</p>
          </section>

          <section class="wb-card">
            <header class="wb-card-head">
              <h2>项目摘要</h2>
              <span>章节</span>
            </header>
            <p class="wb-summary">
              {{ selectedProject.recent_chapter?.summary || '该报告还没有章节摘要。' }}
            </p>
            <p v-if="selectedProject.recent_chapter" class="wb-summary-meta">
              最近编辑 {{ selectedProject.recent_chapter.title }}
            </p>
          </section>
        </template>

        <section v-else class="wb-card wb-context-empty-card">
          <span class="wb-empty-icon"><LayoutDashboard :size="22" /></span>
          <strong>选择一个报告项目</strong>
          <p>右侧会展示该项目的待处理事项、最近交付文件与章节摘要。</p>
        </section>
      </aside>
    </div>

  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  Clock,
  ExternalLink,
  FileText,
  FolderOpen,
  Info,
  Inbox,
  LayoutDashboard,
  Plus,
  ListChecks,
  RefreshCw,
  Search,
} from '@lucide/vue'

import { threadApi } from '@/apis/agent_api'
import { resolveApiErrorMessage } from '@/apis/base'
import { workbenchApi } from '@/apis/workbench_api'
import { entryDraftHandoff } from '@/modules/session'
import { useAgentStore } from '@/modules/agents'
import { formatRelativeTime } from '@/shared/lib/file_utils'

const router = useRouter()
const agentStore = useAgentStore()

const loading = ref(true)
const error = ref('')
const projects = ref([])
const applications = ref([])
const total = ref(0)
const searchText = ref('')
const selectedApp = ref('')
const selectedProjectId = ref('')
const recentArtifacts = ref([])
const artifactsLoading = ref(true)
const artifactsError = ref('')

const filteredProjects = computed(() => {
  const keyword = searchText.value.trim().toLowerCase()
  return projects.value.filter((project) => {
    if (selectedApp.value && project.report_type_code !== selectedApp.value) return false
    if (!keyword) return true
    return [project.title, project.report_type_name, project.thread_title]
      .filter(Boolean)
      .some((value) => String(value).toLowerCase().includes(keyword))
  })
})

const projectCountHint = computed(() => {
  const shown = filteredProjects.value.length
  return shown === projects.value.length ? `${shown} 个` : `${shown} / ${projects.value.length} 个`
})

const filterItems = computed(() => [
  { code: '', name: '全部', count: projects.value.length },
  ...applications.value.map((application) => ({
    code: application.code,
    name: application.name,
    count: application.project_count
  }))
])

const selectedProject = computed(
  () => filteredProjects.value.find((project) => project.id === selectedProjectId.value) || filteredProjects.value[0] || null
)

const selectedArtifacts = computed(() => {
  const threadId = selectedProject.value?.thread_id
  if (!threadId) return []
  return recentArtifacts.value.filter((artifact) => artifact.thread_id === threadId)
})

const selectedTodoTotal = computed(() => {
  const project = selectedProject.value
  if (!project) return 0
  return (project.review_count || 0) + (project.pending_data_count || 0) + (project.pending_param_count || 0)
})

const selectedTodos = computed(() => {
  const project = selectedProject.value
  if (!project) return []
  const todos = []
  for (const chapter of project.review_chapters || []) {
    todos.push({
      key: `review-${chapter.canonical_chapter_key}`,
      label: `${chapter.title} 等待审阅`,
      tag: '审阅',
      tone: 'warning',
      icon: FileText
    })
  }
  for (const chapter of project.pending_data_chapters || []) {
    todos.push({
      key: `data-${chapter.canonical_chapter_key}`,
      label: `${chapter.title} 等待补充数据`,
      tag: '数据',
      tone: 'warning',
      icon: AlertCircle
    })
  }
  for (const param of project.pending_params || []) {
    todos.push({
      key: `param-${param.entity_key}`,
      label: `补充参数：${param.name}`,
      tag: '参数',
      tone: 'info',
      icon: ListChecks
    })
  }
  return todos
})

watch(
  filteredProjects,
  (items) => {
    if (!items.some((project) => project.id === selectedProjectId.value)) {
      selectedProjectId.value = items[0]?.id || ''
    }
  },
  { immediate: true }
)

onMounted(async () => {
  if (!agentStore.agents.length) {
    void agentStore.fetchAgents().catch(() => {})
  }
  await Promise.all([load(), loadArtifacts()])
})

/** 读取当前用户的报告项目；失败时保留错误状态，不伪造空列表。 */
async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await workbenchApi.getProjects(200)
    projects.value = data.projects || []
    applications.value = data.applications || []
    total.value = Number(data.total) || 0
    if (!projects.value.some((project) => project.id === selectedProjectId.value)) {
      selectedProjectId.value = projects.value[0]?.id || ''
    }
  } catch (loadError) {
    error.value = resolveApiErrorMessage(loadError, '工作台项目加载失败')
  } finally {
    loading.value = false
  }
}

/** 最近文件来自用户真实交付记录，只展示与当前项目来源会话匹配的项。 */
async function loadArtifacts() {
  artifactsLoading.value = true
  artifactsError.value = ''
  try {
    const data = await threadApi.getRecentArtifacts()
    recentArtifacts.value = data.items || []
  } catch (loadError) {
    artifactsError.value = resolveApiErrorMessage(loadError, '最近交付文件加载失败')
  } finally {
    artifactsLoading.value = false
  }
}

async function refresh() {
  await Promise.all([load(), loadArtifacts()])
  message.success('项目列表已刷新')
}

/** 发起任务：应用上下文经入口草稿预填输入框，进入新对话后由 create_report 写库。 */
function createTaskFor(application) {
  if (!application) return
  entryDraftHandoff.save(`写作应用：${application.name}`)
  router.push({ name: 'AgentComp' })
}

function selectApplication(code) {
  selectedApp.value = code
  const next = filteredProjects.value[0]
  selectedProjectId.value = next?.id || ''
}

function clearFilters() {
  selectedApp.value = ''
  searchText.value = ''
  selectedProjectId.value = projects.value[0]?.id || ''
}

function appByCode(code) {
  return applications.value.find((application) => application.code === code) || null
}

/** 次级入口落到来源对话，并让会话页打开对应侧栏。 */
function openConversation(project, panel = '') {
  if (!project?.thread_id || !project.thread_available) {
    message.info('这个报告还没有可进入的对话。')
    return
  }
  const location = {
    name: 'AgentCompWithThreadId',
    params: { thread_id: project.thread_id }
  }
  if (panel) location.query = { panel }
  router.push(location)
}

function openFiles(project) {
  if (project?.thread_id && project.thread_available) {
    openConversation(project, 'files')
    return
  }
  router.push({ name: 'WorkspaceComp' })
}

/** 最近文件直接回到来源对话并打开对应产物预览。 */
function openArtifact(artifact) {
  if (!artifact?.thread_id || !artifact.path) return
  router.push({
    name: 'AgentCompWithThreadId',
    params: { thread_id: artifact.thread_id },
    query: { file: artifact.path }
  })
}

const REPORT_STATUS = {
  draft: { label: '草稿', tone: 'neutral' },
  writing: { label: '写作中', tone: 'primary' },
  assembled: { label: '已装配', tone: 'success' }
}

function projectStatus(project) {
  if (project.review_count > 0) return { label: '待审阅', tone: 'warning' }
  if (project.pending_data_count > 0) return { label: '待补数据', tone: 'warning' }
  if (project.pending_param_count > 0) return { label: '待填参数', tone: 'primary' }
  return REPORT_STATUS[project.status] || { label: project.status || '未知', tone: 'neutral' }
}

function agentLabel(project) {
  if (!project?.agent_id) return '写作 Agent'
  const agent = agentStore.agents.find((item) => item.agent_id === project.agent_id)
  return agent?.name || project.agent_id
}

function agentInitial(project) {
  return agentLabel(project).trim().slice(0, 1) || '写'
}

function appTone(index) {
  return ['tone-indigo', 'tone-teal', 'tone-orange', 'tone-blue'][index % 4]
}

function formatTime(value) {
  return value ? formatRelativeTime(value) : '—'
}
</script>

<style scoped>
/* 工作台 · 2026-12-12 原型（task-entry）落地：写作应用为任务入口 + 筛选胶囊 + 新建任务抽屉。 */
.workbench-page {
  min-height: 100%;
  padding: var(--page-padding);
  overflow: auto;
  background: var(--bg-page);
}

/* 页头卡片：对齐标准限值治理 page-head 设计（点阵纹理 + 渐隐罩） */
.wb-page-head {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  overflow: hidden;
  padding: 14px 18px;
  margin-bottom: 12px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-0);
  background-image: radial-gradient(circle at 1px 1px, var(--main-200, #c7d2fe) 1px, transparent 0);
  background-size: 22px 22px;
  background-position: 6px 6px;
}

.wb-page-head::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, var(--gray-0) 0%, var(--gray-0) 55%, transparent 100%);
  pointer-events: none;
}

.wb-page-head > * { position: relative; z-index: 1; }

.wb-ph-icon {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  display: grid;
  place-items: center;
  color: var(--main-600);
  background: var(--main-50);
}

.wb-page-head h2 {
  margin: 0;
  color: var(--color-text);
  font-size: var(--type-page-size);
  font-weight: var(--type-weight-semibold);
}

.wb-ph-sub {
  margin-top: 2px;
  color: var(--color-text-tertiary);
  font-size: var(--type-dense-size);
  font-weight: var(--type-weight-regular);
}

.wb-ph-actions { margin-left: auto; }

.wb-search { width: 220px; }

.wb-alert { margin-bottom: 12px; }

/* 筛选胶囊：对齐标准限值治理页 src-chip 样式 */
.wb-filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 14px;
}

.wb-filter-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 22px;
  padding: 0 9px;
  border: 1px solid var(--gray-200);
  border-radius: 999px;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: var(--type-meta-size);
  font-weight: var(--type-weight-regular);
  white-space: nowrap;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.wb-filter-pill:hover {
  border-color: var(--main-300);
  background: var(--main-10);
}

.wb-filter-pill.is-active {
  border-color: var(--main-300);
  background: var(--main-10);
  color: var(--main-700);
  font-weight: 550;
}

.wb-pill-count {
  color: var(--main-600);
  font-size: var(--type-meta-size);
  font-weight: var(--type-weight-regular);
  font-variant-numeric: tabular-nums;
}

.wb-grid {
  display: grid;
  grid-template-columns: 292px minmax(0, 1fr) 332px;
  gap: 16px;
  align-items: start;
}

.wb-panel,
.wb-card {
  border: 1px solid var(--gray-150);
  border-radius: 10px;
  background: var(--gray-0);
  overflow: hidden;
}

.wb-panel-head,
.wb-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 16px 10px;
}

.wb-panel-head h2,
.wb-card-head h2 {
  margin: 0;
  color: var(--color-text);
  font-size: 15px;
  line-height: 1.4;
  font-weight: 650;
}

.wb-panel-head p,
.wb-card-head span {
  margin-top: 2px;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
}

.wb-apps .wb-card-head h2,
.wb-projects .wb-card-head h2 { font-size: var(--type-dense-size); }

.wb-panel-badge {
  flex: none;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--gray-100);
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
  white-space: nowrap;
}

.wb-panel-hint {
  padding: 0 16px 12px;
  color: var(--color-text-secondary);
  font-size: var(--type-meta-size);
  line-height: 1.6;
}

.wb-panel-footnote {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 10px 16px 14px;
  border-top: 1px solid var(--gray-150);
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
  line-height: 1.6;
}

.wb-panel-footnote svg { flex: none; margin-top: 2px; }

/* 写作应用卡片 */
.wb-app-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 0 12px 12px;
}

.wb-app-card {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 13px;
  border: 1px solid var(--gray-150);
  border-radius: 9px;
  background: var(--gray-0);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.wb-app-card:hover {
  border-color: var(--main-300);
  background: var(--main-10);
}

.wb-app-card-top { display: flex; align-items: flex-start; gap: 10px; }

.wb-app-icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  flex: none;
  border-radius: 9px;
}

.wb-app-card-copy { flex: 1; min-width: 0; }

.wb-app-card-title-row { display: flex; align-items: flex-start; gap: 8px; }

.wb-app-card-title-row h3 {
  margin: 0;
  color: var(--color-text);
  font-size: var(--type-dense-size);
  line-height: 1.35;
  font-weight: 650;
}

.wb-app-count {
  margin-left: auto;
  flex: none;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--gray-100);
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  white-space: nowrap;
}

.wb-app-count.is-empty { color: var(--color-text-tertiary); }

.wb-app-desc {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--type-meta-size);
  line-height: 1.55;
}

.wb-app-agent {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
}

.wb-agent-dot {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  flex: none;
  border-radius: 50%;
  background: var(--main-100);
  color: var(--main-700);
  font-size: var(--type-caption-size);
  font-weight: 700;
}

.wb-app-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 9px;
}



.wb-app-link {
  border: 0;
  background: none;
  padding: 0;
  color: var(--color-text-secondary);
  font-size: var(--type-meta-size);
  white-space: nowrap;
  cursor: pointer;
}

.wb-app-link:hover:not(:disabled) { color: var(--main-700); text-decoration: underline; }

.wb-btn-create {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 29px;
  padding: 0 10px;
  border: 1px solid var(--main-600);
  border-radius: 7px;
  background: var(--main-600);
  color: #ffffff;
  font-size: var(--type-meta-size);
  font-weight: 550;
  white-space: nowrap;
  cursor: pointer;
}

.wb-btn-create:hover { background: var(--main-700); border-color: var(--main-700); }

.wb-app-link:disabled { color: var(--color-text-tertiary); cursor: not-allowed; text-decoration: none; }

.tone-indigo { background: var(--main-100); color: var(--main-700); }
.tone-teal { background: #e6fffb; color: #08979c; }
.tone-orange { background: #fff7e6; color: #d46b08; }
.tone-blue { background: var(--main-50); color: var(--main-700); }

/* 报告项目卡片 */
.wb-icon-btn {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: none;
  border: 0;
  border-radius: 7px;
  background: none;
  color: var(--color-text-secondary);
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease;
}

.wb-icon-btn:hover { background: var(--gray-100); color: var(--color-text); }

.wb-icon-btn.is-spinning svg { animation: wb-spin 0.7s linear infinite; }

@keyframes wb-spin { to { transform: rotate(360deg); } }

.wb-project-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 0 12px 12px;
}

.wb-project {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 12px 13px;
  border: 1px solid var(--gray-150);
  border-radius: 9px;
  background: var(--gray-0);
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.wb-project:hover { border-color: var(--gray-200); background: var(--gray-25); }

.wb-project.is-selected {
  border-color: var(--main-300);
  background: var(--main-10);
  box-shadow: inset 3px 0 0 var(--main-600);
}

.wb-project-title-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.wb-project-name {
  flex: 1;
  min-width: 0;
  border: 0;
  background: none;
  padding: 0;
  text-align: left;
  color: var(--color-text);
  font-size: var(--type-dense-size);
  line-height: 1.4;
  font-weight: 600;
  cursor: pointer;
}

.wb-project-name:hover { color: var(--main-700); }

.wb-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: none;
  height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  font-size: var(--type-meta-size);
  font-weight: 550;
  white-space: nowrap;
}

.wb-status-pill::before {
  content: '';
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
}

.wb-status-pill.tone-warning { background: #fffbe6; color: #ad6800; }
.wb-status-pill.tone-primary { background: var(--main-50); color: var(--main-700); }
.wb-status-pill.tone-success { background: #f6ffed; color: #389e0d; }
.wb-status-pill.tone-neutral { background: var(--gray-100); color: var(--color-text-secondary); }
.wb-status-pill.tone-info { background: var(--main-50); color: var(--main-700); }

.wb-project-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
}

.wb-meta-dot { color: var(--gray-200); }

.wb-chip {
  display: inline-flex;
  align-items: center;
  height: 19px;
  padding: 0 6px;
  border-radius: 5px;
  font-size: var(--type-caption-size);
  font-weight: 500;
}

.wb-chip.is-warning { background: #fffbe6; color: #ad6800; }
.wb-chip.is-info { background: var(--main-50); color: var(--main-700); }

.wb-project-recent {
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 0;
  min-width: 0;
  color: var(--color-text-secondary);
  font-size: var(--type-meta-size);
}

.wb-project-recent svg { color: var(--color-text-tertiary); }
.wb-project-recent b { font-weight: 550; color: var(--color-text); }

.wb-project-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding-top: 2px;
}

.wb-quick-links { display: flex; align-items: center; gap: 2px; }

.wb-quick-links button {
  padding: 3px 6px;
  border: 0;
  border-radius: 5px;
  background: none;
  color: var(--color-text-secondary);
  font-size: var(--type-meta-size);
  cursor: pointer;
}

.wb-quick-links button:hover:not(:disabled) { background: var(--gray-100); color: var(--color-text); }

.wb-quick-links button:disabled { color: var(--color-text-tertiary); cursor: not-allowed; }

.wb-project-owner {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
  min-width: 0;
}

.wb-agent-avatar {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  flex: none;
  border-radius: 50%;
  background: var(--main-100);
  color: var(--main-700);
  font-size: var(--type-caption-size);
  font-weight: 700;
}

.wb-agent-name {
  max-width: 92px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
}

.wb-enter-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 27px;
  padding: 0 8px;
  border: 1px solid var(--gray-150);
  border-radius: 6px;
  background: var(--gray-0);
  color: var(--color-text);
  font-size: var(--type-meta-size);
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
}

.wb-enter-btn:hover {
  border-color: var(--main-300);
  color: var(--main-700);
  background: var(--main-10);
}

/* 空态 */
.wb-loading {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0 16px 16px;
  padding: 18px;
}

.wb-skeleton-line {
  display: block;
  height: 9px;
  border-radius: 999px;
  background: var(--gray-100);
  animation: wb-pulse 1.2s ease-in-out infinite;
}

.wb-skeleton-line.is-medium { width: 58%; }

@keyframes wb-pulse { 50% { opacity: 0.55; } }

.wb-empty-state,
.wb-context-empty-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 230px;
  padding: 28px 20px;
  text-align: center;
}

.wb-empty-icon {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  margin-bottom: 10px;
  border-radius: 12px;
  background: var(--gray-100);
  color: var(--color-text-tertiary);
}

.wb-empty-state strong,
.wb-context-empty-card strong {
  margin: 0;
  color: var(--color-text);
  font-size: var(--type-dense-size);
  font-weight: 600;
}

.wb-empty-state p,
.wb-context-empty-card p {
  margin: 4px 0 0;
  max-width: 280px;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
  line-height: 1.6;
}

.wb-empty-actions {
  display: flex;
  gap: 8px;
  margin-top: 14px;
  flex-wrap: wrap;
  justify-content: center;
}

.wb-empty-inline {
  padding: 14px 16px;
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
}

.wb-empty-inline.is-error { color: #cf1322; }

/* 右栏上下文 */
.wb-context-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.wb-card { padding: 0; }

.wb-current-title {
  margin: 0 16px 0;
  color: var(--color-text);
  font-size: var(--type-body-size);
  line-height: 1.45;
  font-weight: 650;
}

.wb-current-meta {
  margin: 4px 16px 0;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
}

.wb-current-recent {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
  margin: 7px 16px 0;
  color: var(--color-text-secondary);
  font-size: var(--type-meta-size);
}

.wb-current-recent svg { color: var(--color-text-tertiary); }
.wb-current-recent b { font-weight: 550; color: var(--color-text); }

.wb-context-links {
  display: flex;
  gap: 4px;
  margin: 11px 16px 9px;
  padding-top: 9px;
  border-top: 1px solid var(--gray-150);
}

.wb-context-links button {
  flex: 1;
  height: 27px;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--color-text-secondary);
  font-size: var(--type-meta-size);
  cursor: pointer;
}

.wb-context-links button:hover:not(:disabled) { background: var(--gray-100); color: var(--color-text); }

.wb-context-links button:disabled { color: var(--color-text-tertiary); cursor: not-allowed; }

.wb-inline-hint {
  margin: 7px 0 0;
  text-align: center;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
}

.wb-todo-list { display: flex; flex-direction: column; gap: 2px; padding: 0 10px 10px; }

.wb-todo-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 7px 6px;
  border: 0;
  border-radius: 6px;
  background: none;
  text-align: left;
  cursor: pointer;
}

.wb-todo-row:hover { background: var(--gray-25); }

.wb-todo-kind {
  display: grid;
  place-items: center;
  width: 34px;
  height: 20px;
  flex: none;
  border-radius: 5px;
  font-size: var(--type-caption-size);
  font-weight: 550;
}

.wb-todo-kind.is-warning { background: #fffbe6; color: #ad6800; }
.wb-todo-kind.is-info { background: var(--main-50); color: var(--main-700); }

.wb-todo-copy {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: var(--color-text);
  font-size: var(--type-meta-size);
  font-weight: 550;
}

.wb-todo-row > svg { color: var(--color-text-tertiary); }

.wb-context-empty {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 9px 16px 13px;
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--type-meta-size);
}

.wb-context-empty.is-error { color: #cf1322; }

.wb-file-list { display: flex; flex-direction: column; gap: 3px; padding: 0 10px 10px; }

.wb-file-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 6px;
  border: 0;
  border-radius: 6px;
  background: none;
  text-align: left;
  cursor: pointer;
}

.wb-file-row:hover { background: var(--gray-25); }

.wb-file-icon {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: 7px;
  background: var(--main-50);
  color: var(--main-700);
}

.wb-file-copy {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}

.wb-file-copy strong {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: var(--color-text);
  font-size: var(--type-meta-size);
  font-weight: 550;
}

.wb-file-copy small { color: var(--color-text-tertiary); font-size: var(--type-caption-size); }

.wb-file-row > svg { color: var(--color-text-tertiary); }

.wb-summary {
  margin: 0;
  padding: 0 16px 6px;
  color: var(--color-text-secondary);
  font-size: var(--type-meta-size);
  line-height: 1.7;
}

.wb-summary-meta {
  margin: 0;
  padding: 9px 16px 14px;
  border-top: 1px solid var(--gray-150);
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}


@media (max-width: 1400px) {
  .wb-grid { grid-template-columns: 280px minmax(0, 1fr) 320px; }
}

@media (max-width: 1120px) {
  .wb-grid { grid-template-columns: 244px minmax(0, 1fr) 280px; gap: 12px; }
}

@media (max-width: 1023px) {
  .wb-grid { grid-template-columns: 1fr; }
  .wb-context-panel { display: grid; grid-template-columns: 1fr 1fr; align-items: start; }
  .wb-app-list { display: grid; grid-template-columns: 1fr 1fr; }
  .wb-search { flex: 1 1 200px; width: auto; max-width: 320px; }
}

@media (max-width: 720px) {
  .wb-app-list { grid-template-columns: 1fr; }
  .wb-context-panel { grid-template-columns: 1fr; }
  .wb-filter-pill { height: 30px; padding: 0 10px; font-size: var(--type-meta-size); }
}
</style>
