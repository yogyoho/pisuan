<template>
  <div class="workbench-page">
    <header class="wb-header">
      <div class="wb-header-copy">
        <p class="wb-kicker"><span class="wb-kicker-line"></span>WORKBENCH</p>
        <h1>工作台</h1>
        <p class="wb-sub">应用、报告项目与当前项目上下文同屏。只展示真实存在的章节、待办与交付文件。</p>
      </div>
      <div class="wb-actions">
        <a-input
          v-model:value="searchText"
          class="wb-search"
          allow-clear
          placeholder="搜索报告或项目"
          aria-label="搜索报告或项目"
        >
          <template #prefix><Search :size="15" /></template>
        </a-input>
        <a-button @click="goImport">
          <template #icon><Upload :size="15" /></template>
          导入报告
        </a-button>
        <a-button type="primary" @click="goNewReport">
          <template #icon><Plus :size="15" /></template>
          新建报告
        </a-button>
      </div>
    </header>

    <a-alert
      v-if="error"
      class="wb-alert"
      type="error"
      show-icon
      :message="error"
    >
      <template #action>
        <a-button size="small" @click="load()">重试</a-button>
      </template>
    </a-alert>

    <div v-if="loading" class="wb-loading" aria-live="polite" aria-busy="true">
      <div v-for="n in 4" :key="n" class="wb-skeleton-row">
        <span class="wb-skeleton-line is-short"></span>
        <span class="wb-skeleton-line"></span>
        <span class="wb-skeleton-line is-medium"></span>
      </div>
    </div>

    <div v-else class="wb-grid">
      <aside class="wb-panel wb-apps" aria-label="写作应用">
        <header class="wb-panel-head">
          <div>
            <h2>写作应用</h2>
            <span>按报告类型</span>
          </div>
        </header>
        <div class="wb-app-list">
          <button
            type="button"
            class="wb-app-item"
            :class="{ selected: !selectedApp }"
            @click="selectApplication('')"
          >
            <span class="wb-app-icon tone-neutral"><LayoutDashboard :size="16" /></span>
            <span class="wb-app-copy">
              <strong>全部报告</strong>
              <small>所有写作应用</small>
            </span>
            <span class="wb-count">{{ error && !projects.length ? '—' : total }}</span>
          </button>
          <button
            v-for="(application, index) in applications"
            :key="application.code"
            type="button"
            class="wb-app-item"
            :class="{ selected: selectedApp === application.code }"
            @click="selectApplication(application.code)"
          >
            <span class="wb-app-icon" :class="appTone(index)"><FileText :size="16" /></span>
            <span class="wb-app-copy">
              <strong>{{ application.name }}</strong>
              <small>{{ application.project_count ? `${application.project_count} 个项目` : '暂无项目' }}</small>
            </span>
            <span class="wb-count">{{ application.project_count }}</span>
          </button>
          <p v-if="error && !applications.length" class="wb-empty-inline is-error">应用入口加载失败。</p>
          <p v-else-if="!applications.length" class="wb-empty-inline">还没有可用的报告类型。</p>
        </div>
        <button type="button" class="wb-block-action" @click="goNewReport">
          <Plus :size="14" />
          用对话新建报告
        </button>
      </aside>

      <section class="wb-panel wb-projects" aria-label="报告项目">
        <header class="wb-panel-head">
          <div>
            <h2>报告项目</h2>
            <span>{{ error ? '刷新失败' : `${filteredProjects.length} 个` }}</span>
          </div>
          <button type="button" class="wb-icon-btn" title="刷新项目" aria-label="刷新项目" @click="load()">
            <RefreshCw :size="15" :class="{ spinning: loading }" />
          </button>
        </header>

        <div v-if="filteredProjects.length" class="wb-project-list">
          <article
            v-for="project in filteredProjects"
            :key="project.id"
            class="wb-project"
            :class="{ selected: selectedProject?.id === project.id }"
            @click="selectedProjectId = project.id"
          >
            <div class="wb-project-main">
              <div class="wb-project-title">
                <button type="button" class="wb-project-name" @click.stop="openConversation(project)">
                  {{ project.title }}
                </button>
                <span class="wb-status" :class="`tone-${projectStatus(project).tone}`">
                  {{ projectStatus(project).label }}
                </span>
              </div>
              <p class="wb-project-meta">
                {{ project.report_type_name }} · {{ project.thread_id ? '来自对话' : '未绑定对话' }}
              </p>
              <p v-if="project.recent_chapter" class="wb-project-recent">
                <BookOpen :size="12" />
                最近编辑 {{ project.recent_chapter.title }} · {{ formatTime(project.recent_chapter.updated_at) }}
              </p>
              <p v-else class="wb-project-recent is-muted">
                <Clock :size="12" />
                尚无章节
              </p>
              <div class="wb-project-links">
                <button type="button" @click.stop="openFiles(project)">
                  <FolderOpen :size="12" />文件
                </button>
                <button type="button" @click.stop="openConversation(project, 'context')">
                  <Layers :size="12" />上下文
                </button>
                <button type="button" @click.stop="openConversation(project, 'memory')">
                  <BookOpen :size="12" />记忆
                </button>
                <button
                  v-if="project.review_count"
                  type="button"
                  class="is-warning"
                  @click.stop="openConversation(project)"
                >
                  <FileCheck :size="12" />审阅 {{ project.review_count }}
                </button>
                <button
                  v-if="project.pending_data_count"
                  type="button"
                  class="is-warning"
                  @click.stop="openConversation(project)"
                >
                  <AlertCircle :size="12" />待补数据 {{ project.pending_data_count }}
                </button>
                <button
                  v-if="project.pending_param_count"
                  type="button"
                  class="is-warning"
                  @click.stop="openConversation(project)"
                >
                  <ListChecks :size="12" />待填参数 {{ project.pending_param_count }}
                </button>
              </div>
            </div>
            <div class="wb-project-side">
              <span class="wb-agent" :title="agentLabel(project)">
                <span class="wb-avatar">{{ agentInitial(project) }}</span>
                <span>{{ agentLabel(project) }}</span>
              </span>
              <a-button
                size="small"
                :type="selectedProject?.id === project.id ? 'primary' : 'default'"
                :disabled="!project.thread_available"
                @click.stop="openConversation(project)"
              >
                进入对话
              </a-button>
            </div>
          </article>
        </div>

        <div v-else-if="error" class="wb-empty-state">
          <span class="wb-empty-icon is-error"><AlertCircle :size="22" /></span>
          <strong>报告项目加载失败</strong>
          <p>没有拿到可展示的报告项目，请重试或检查网络。</p>
          <a-button type="primary" @click="load()">重试</a-button>
        </div>
        <div v-else class="wb-empty-state">
          <span class="wb-empty-icon"><Inbox :size="22" /></span>
          <strong>{{ projects.length ? '没有匹配的报告' : '还没有报告项目' }}</strong>
          <p v-if="projects.length">调整写作应用或搜索词后再试。</p>
          <p v-else>报告项目由对话中的写作 Agent 创建，完成创建后会出现在这里。</p>
          <a-button v-if="!projects.length" type="primary" @click="goNewReport">去对话新建报告</a-button>
          <a-button v-else @click="clearFilters">清除筛选</a-button>
        </div>
      </section>

      <aside class="wb-context" aria-label="当前项目上下文">
        <template v-if="selectedProject">
          <section class="wb-card wb-current">
            <header class="wb-card-head">
              <h2>当前项目</h2>
              <span class="wb-status" :class="`tone-${projectStatus(selectedProject).tone}`">
                {{ projectStatus(selectedProject).label }}
              </span>
            </header>
            <div class="wb-current-body">
              <strong class="wb-current-title">{{ selectedProject.title }}</strong>
              <p>{{ selectedProject.report_type_name }} · {{ selectedProject.thread_id ? '来自对话' : '未绑定对话' }}</p>
              <p v-if="selectedProject.recent_chapter" class="wb-muted">
                <Clock :size="12" />
                最近编辑 {{ selectedProject.recent_chapter.title }} ·
                {{ formatTime(selectedProject.recent_chapter.updated_at) }}
              </p>
              <p v-else class="wb-muted"><Clock :size="12" />尚无章节</p>
              <p class="wb-muted">最近活动 {{ formatTime(selectedProject.updated_at) }}</p>
            </div>
            <div class="wb-context-links">
              <button type="button" @click="openFiles(selectedProject)"><FolderOpen :size="13" />文件</button>
              <button type="button" @click="openConversation(selectedProject, 'context')">
                <Layers :size="13" />上下文
              </button>
              <button type="button" @click="openConversation(selectedProject, 'memory')">
                <BookOpen :size="13" />记忆
              </button>
              <span v-if="selectedProject.pending_param_count" class="wb-context-count">
                待填参数 {{ selectedProject.pending_param_count }}
              </span>
            </div>
            <a-button
              type="primary"
              block
              :disabled="!selectedProject.thread_available"
              @click="openConversation(selectedProject)"
            >
              进入对话
            </a-button>
          </section>

          <section class="wb-card">
            <header class="wb-card-head">
              <h2>待处理</h2>
              <span>{{ selectedTodoTotal }} 项</span>
            </header>
            <div v-if="selectedTodos.length" class="wb-todo-list">
              <button
                v-for="todo in selectedTodos"
                :key="todo.key"
                type="button"
                class="wb-todo"
                @click="openConversation(selectedProject)"
              >
                <component :is="todo.icon" :size="14" />
                <span>{{ todo.label }}</span>
                <span class="wb-status" :class="`tone-${todo.tone}`">{{ todo.tag }}</span>
              </button>
            </div>
            <p v-else class="wb-empty-inline">当前项目没有待处理项。</p>
          </section>

          <section class="wb-card">
            <header class="wb-card-head">
              <h2>最近文件</h2>
              <span>{{ selectedArtifacts.length }} 个</span>
            </header>
            <div v-if="artifactsLoading" class="wb-file-loading">加载中…</div>
            <p v-else-if="artifactsError" class="wb-empty-inline is-error">{{ artifactsError }}</p>
            <div v-else-if="selectedArtifacts.length" class="wb-file-list">
              <button
                v-for="artifact in selectedArtifacts"
                :key="artifact.path"
                type="button"
                class="wb-file"
                @click="openArtifact(artifact)"
              >
                <FileCheck :size="14" />
                <span>{{ artifact.name }}</span>
                <small>{{ formatTime(artifact.presented_at) }}</small>
              </button>
            </div>
            <p v-else class="wb-empty-inline">这个项目还没有最近交付文件。</p>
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

        <section v-else class="wb-card wb-context-empty">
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
  BookOpen,
  Clock,
  FileCheck,
  FileText,
  FolderOpen,
  Inbox,
  Layers,
  LayoutDashboard,
  ListChecks,
  Plus,
  RefreshCw,
  Search,
  Upload
} from '@lucide/vue'

import { threadApi } from '@/apis/agent_api'
import { resolveApiErrorMessage } from '@/apis/base'
import { workbenchApi } from '@/apis/workbench_api'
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
      icon: FileCheck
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
      tone: 'primary',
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

function goNewReport() {
  router.push({ name: 'AgentComp' })
}

function goImport() {
  router.push({ name: 'GeneralData' })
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
.workbench-page {
  min-height: 100%;
  padding: var(--page-padding);
  overflow: auto;
  background: var(--bg-page);
}

.wb-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 16px;
}

.wb-header-copy {
  min-width: 0;
}

.wb-kicker {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0 0 4px;
  color: var(--main-600);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.wb-kicker-line {
  width: 18px;
  height: 2px;
  border-radius: 999px;
  background: var(--main-500);
}

.wb-header h1 {
  margin: 0;
  color: var(--color-text);
  font-size: 23px;
  line-height: 1.25;
  font-weight: 650;
}

.wb-sub {
  max-width: 680px;
  margin: 5px 0 0;
  color: var(--gray-600);
  font-size: 12px;
  line-height: 1.6;
}

.wb-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.wb-search {
  width: 210px;
}

.wb-alert {
  margin-bottom: 12px;
}

.wb-loading {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 18px;
  border: 1px solid var(--gray-150);
  border-radius: var(--radius-control);
  background: var(--gray-0);
}

.wb-skeleton-row {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 10px 0;
  border-bottom: 1px solid var(--gray-100);
}

.wb-skeleton-row:last-child {
  border-bottom: 0;
}

.wb-skeleton-line {
  display: block;
  height: 9px;
  border-radius: 999px;
  background: var(--gray-100);
}

.wb-skeleton-line.is-short {
  width: 32%;
}

.wb-skeleton-line.is-medium {
  width: 58%;
}

.wb-grid {
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr) 300px;
  gap: 14px;
  align-items: start;
}

.wb-panel,
.wb-card {
  border: 1px solid var(--gray-150);
  border-radius: var(--radius-control);
  background: var(--gray-0);
  overflow: hidden;
}

.wb-panel-head,
.wb-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 41px;
  padding: 9px 13px;
  border-bottom: 1px solid var(--gray-100);
}

.wb-panel-head > div {
  display: flex;
  align-items: baseline;
  gap: 7px;
  min-width: 0;
}

.wb-panel-head h2,
.wb-card-head h2 {
  margin: 0;
  color: var(--color-text);
  font-size: 12px;
  font-weight: 650;
}

/* 逐页确认：写作应用/报告项目面板标题与应用名、空态文案统一 13px。 */
.wb-apps h2,
.wb-projects h2,
.wb-empty-state strong,
.wb-context-empty strong {
  font-size: var(--type-dense-size);
}

.wb-panel-head span,
.wb-card-head > span {
  color: var(--gray-500);
  font-size: 10px;
  white-space: nowrap;
}

.wb-icon-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--gray-500);
  cursor: pointer;
}

.wb-icon-btn:hover {
  color: var(--main-600);
  background: var(--gray-100);
}

.wb-app-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 5px 6px 8px;
}

.wb-app-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s;
}

.wb-app-item:hover {
  background: var(--gray-50);
}

.wb-app-item.selected {
  border-color: var(--main-200);
  background: var(--main-50);
}

.wb-app-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: 7px;
}

.wb-app-copy {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.35;
}

.wb-app-copy strong {
  overflow: hidden;
  color: var(--color-text);
  font-size: var(--type-dense-size);
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.wb-app-copy small {
  overflow: hidden;
  margin-top: 1px;
  color: var(--gray-500);
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.wb-count {
  margin-left: auto;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--gray-100);
  color: var(--gray-600);
  font-size: 10px;
  font-variant-numeric: tabular-nums;
}

.wb-app-item.selected .wb-count {
  background: var(--main-100);
  color: var(--main-700);
}

.wb-block-action {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: calc(100% - 20px);
  margin: 0 10px 10px;
  padding: 7px 10px;
  border: 1px solid var(--gray-200);
  border-radius: var(--radius-control);
  background: var(--gray-0);
  color: var(--gray-700);
  font-size: 11px;
  cursor: pointer;
}

.wb-block-action:hover {
  border-color: var(--main-300);
  color: var(--main-600);
}

.wb-project-list {
  display: flex;
  flex-direction: column;
}

.wb-project {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 10px;
  padding: 12px 14px;
  border-bottom: 1px solid var(--gray-100);
  cursor: pointer;
  transition: background 0.12s;
}

.wb-project:last-child {
  border-bottom: 0;
}

.wb-project:hover,
.wb-project.selected {
  background: var(--gray-50);
}

.wb-project.selected {
  box-shadow: inset 3px 0 0 var(--main-500);
}

.wb-project-main {
  min-width: 0;
}

.wb-project-title {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.wb-project-name {
  min-width: 0;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--color-text);
  font-size: 12px;
  font-weight: 550;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  overflow: hidden;
  cursor: pointer;
}

.wb-project-name:hover {
  color: var(--main-600);
}

.wb-status {
  display: inline-flex;
  align-items: center;
  flex: none;
  height: 18px;
  padding: 0 7px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
}

.wb-project-meta,
.wb-project-recent {
  display: flex;
  align-items: center;
  gap: 4px;
  overflow: hidden;
  margin: 4px 0 0;
  color: var(--gray-500);
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.wb-project-recent {
  color: var(--gray-600);
}

.wb-project-recent.is-muted {
  color: var(--gray-500);
}

.wb-project-links {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
  margin-top: 6px;
}

.wb-project-links button,
.wb-context-links button {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--gray-500);
  font-size: 10px;
  cursor: pointer;
}

.wb-project-links button:hover,
.wb-context-links button:hover {
  color: var(--main-600);
}

.wb-project-links button.is-warning {
  color: var(--color-warning-700);
}

.wb-project-side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: space-between;
  gap: 8px;
  min-width: 76px;
}

.wb-agent {
  display: flex;
  align-items: center;
  gap: 5px;
  max-width: 96px;
  color: var(--gray-500);
  font-size: 10px;
  white-space: nowrap;
}

.wb-agent > span:last-child {
  overflow: hidden;
  text-overflow: ellipsis;
}

.wb-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--main-50);
  color: var(--main-700);
  font-size: 9px;
  font-weight: 700;
}

.wb-context {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}

.wb-card-head {
  min-height: 38px;
  padding: 8px 12px;
}

.wb-current-body {
  padding: 10px 12px 4px;
}

.wb-current-title {
  display: block;
  color: var(--color-text);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.45;
}

.wb-current-body p {
  display: flex;
  align-items: center;
  gap: 4px;
  margin: 4px 0 0;
  color: var(--gray-500);
  font-size: 10px;
  line-height: 1.55;
}

.wb-current-body p.wb-muted {
  color: var(--gray-600);
}

.wb-context-links {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 0 12px 8px;
}

.wb-context-count {
  margin-left: auto;
  color: var(--color-warning-700);
  font-size: 10px;
}

.wb-card > .ant-btn-block {
  width: calc(100% - 24px);
  margin: 0 12px 12px;
}

.wb-todo-list {
  display: flex;
  flex-direction: column;
}

.wb-todo {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  padding: 8px 12px;
  border: 0;
  border-bottom: 1px solid var(--gray-100);
  background: transparent;
  color: var(--gray-700);
  text-align: left;
  cursor: pointer;
}

.wb-todo:last-child {
  border-bottom: 0;
}

.wb-todo:hover {
  background: var(--gray-50);
}

.wb-todo > span:nth-child(2) {
  min-width: 0;
  overflow: hidden;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.wb-todo .wb-status {
  margin-left: auto;
}

.wb-file-list {
  display: flex;
  flex-direction: column;
}

.wb-file {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  padding: 8px 12px;
  border: 0;
  border-bottom: 1px solid var(--gray-100);
  background: transparent;
  color: var(--gray-700);
  text-align: left;
  cursor: pointer;
}

.wb-file:last-child {
  border-bottom: 0;
}

.wb-file:hover {
  background: var(--gray-50);
}

.wb-file span {
  min-width: 0;
  overflow: hidden;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.wb-file small {
  margin-left: auto;
  color: var(--gray-500);
  font-size: 9px;
  white-space: nowrap;
}

.wb-file-loading {
  padding: 10px 12px;
  color: var(--gray-500);
  font-size: 10px;
}

.wb-summary {
  margin: 0;
  padding: 10px 12px 4px;
  color: var(--gray-600);
  font-size: 11px;
  line-height: 1.65;
}

.wb-summary-meta {
  margin: 0;
  padding: 0 12px 11px;
  color: var(--gray-500);
  font-size: 9px;
}

.wb-empty-inline {
  margin: 0;
  padding: 10px 12px;
  color: var(--gray-500);
  font-size: 10px;
  line-height: 1.6;
}

.wb-empty-inline.is-error {
  color: var(--color-error-700);
}

.wb-empty-state,
.wb-context-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 34px 18px;
  text-align: center;
}

.wb-empty-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: var(--gray-100);
  color: var(--gray-500);
}

.wb-empty-icon.is-error {
  background: var(--color-error-50);
  color: var(--color-error-700);
}

.wb-empty-state strong,
.wb-context-empty strong {
  color: var(--color-text);
  font-size: 12px;
  font-weight: 600;
}

.wb-empty-state p,
.wb-context-empty p {
  max-width: 300px;
  margin: 0 0 4px;
  color: var(--gray-500);
  font-size: 10px;
  line-height: 1.6;
}

.wb-status.tone-primary {
  border-color: var(--main-200);
  background: var(--main-50);
  color: var(--main-700);
}

.wb-status.tone-warning {
  border-color: var(--color-warning-100);
  background: var(--color-warning-50);
  color: var(--color-warning-700);
}

.wb-status.tone-success {
  border-color: var(--color-success-100);
  background: var(--color-success-50);
  color: var(--color-success-700);
}

.wb-status.tone-neutral {
  border-color: var(--gray-150);
  background: var(--gray-100);
  color: var(--gray-600);
}

.tone-neutral {
  background: var(--gray-100);
  color: var(--gray-600);
}

.tone-indigo {
  background: var(--main-50);
  color: var(--main-700);
}

.tone-teal {
  background: var(--color-accent-50);
  color: var(--color-accent-700);
}

.tone-orange {
  background: var(--second-50);
  color: var(--second-700);
}

.tone-blue {
  background: var(--color-info-50);
  color: var(--color-info-700);
}

.spinning {
  animation: wb-spin 0.9s linear infinite;
}

@keyframes wb-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 1280px) {
  .wb-grid {
    grid-template-columns: 230px minmax(0, 1fr) 270px;
  }
}

@media (max-width: 1100px) {
  .wb-grid {
    grid-template-columns: 230px minmax(0, 1fr);
  }

  .wb-context {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .wb-context > .wb-card:last-child {
    grid-column: 1 / -1;
  }
}

@media (max-width: 840px) {
  .wb-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .wb-actions {
    width: 100%;
    justify-content: flex-start;
  }

  .wb-search {
    flex: 1;
    min-width: 170px;
  }

  .wb-grid {
    grid-template-columns: 1fr;
  }

  .wb-context {
    grid-template-columns: 1fr;
  }

  .wb-context > .wb-card:last-child {
    grid-column: auto;
  }

  .wb-project-side {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
  }
}

@media (max-width: 680px) {
  .workbench-page {
    padding: 12px;
  }

  .wb-project {
    grid-template-columns: 1fr;
  }

  .wb-project-side {
    align-items: center;
  }

  .wb-project-name {
    white-space: normal;
  }
}
</style>
