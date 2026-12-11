import { createRouter, createWebHistory } from 'vue-router'
import BlankLayout from '@/app/layouts/BlankLayout.vue'
import { readDemoLoginLink, sanitizeRedirect, useUserStore } from '@/modules/identity'
import { message } from 'ant-design-vue'

const AppLayout = () => import('@/app/layouts/AppLayout.vue')

/** 在全局导航跟踪之后、下载受保护页面之前检查访客身份。 */
function requireAuth(meta = {}) {
  return { beforeEnter: redirectGuest, meta: { ...meta, requiresAuth: true } }
}

/** 将会话身份绑定到路由实例，保活页面不读取其他会话的路由参数。 */
const sessionRouteProps = (route) => ({
  memberSessionId: typeof route.query.member_session_id === 'string' ? route.query.member_session_id : '',
  threadId: typeof route.params.thread_id === 'string' ? route.params.thread_id : '',
  agentId: typeof route.query.agent_id === 'string' ? route.query.agent_id : '',
  projectId: typeof route.query.project_id === 'string' ? route.query.project_id : '',
  panel: typeof route.query.panel === 'string' ? route.query.panel : '',
  file: typeof route.query.file === 'string' ? route.query.file : ''
})

// createWebHistory 会保存初始地址，先取走 fragment，避免凭据进入路由与导航历史。
let demoLogin = typeof window === 'undefined' ? null : readDemoLoginLink(window)

/** 只把凭据交给首次挂载的登录页。 */
function takeDemoLogin() {
  const login = demoLogin
  demoLogin = null
  return login
}

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'main',
      component: BlankLayout,
      children: [
        {
          path: '',
          name: 'Home',
          component: () => import('../../pages/HomeView.vue'),
          meta: { keepAlive: true, requiresAuth: false }
        }
      ]
    },
    {
      path: '/login',
      name: 'login',
      component: () => import('../../pages/LoginView.vue'),
      props: { takeDemoLogin },
      meta: { requiresAuth: false }
    },
    {
      path: '/auth/oidc/callback', // oidc登录回调页面
      name: 'OIDCCallback',
      component: () => import('@/pages/OIDCCallbackView.vue'),
      meta: { requiresAuth: false }
    },
    {
      path: '/auth/provider',
      name: 'OIDCProvider',
      component: () => import('@/pages/OIDCProviderView.vue'),
      ...requireAuth()
    },
    {
      path: '/auth/cli/authorize',
      name: 'CLIAuthAuthorize',
      component: () => import('@/pages/CLIAuthAuthorizeView.vue'),
      ...requireAuth()
    },
    {
      path: '/agent',
      name: 'AgentMain',
      component: AppLayout,
      children: [
        {
          path: '',
          name: 'AgentComp',
          component: () => import('../../pages/AgentView.vue'),
          props: sessionRouteProps,
          ...requireAuth({ keepAlive: true })
        },
        {
          path: ':thread_id',
          name: 'AgentCompWithThreadId',
          component: () => import('../../pages/AgentView.vue'),
          props: sessionRouteProps,
          ...requireAuth({ keepAlive: true })
        }
      ]
    },
    {
      path: '/workbench',
      name: 'workbench',
      component: AppLayout,
      children: [
        {
          path: '',
          name: 'WorkbenchComp',
          component: () => import('../../pages/WorkbenchView.vue'),
          ...requireAuth({ keepAlive: true })
        }
      ]
    },
    {
      path: '/workspace',
      name: 'workspace',
      component: AppLayout,
      children: [
        {
          path: '',
          name: 'WorkspaceComp',
          component: () => import('../../pages/WorkspaceView.vue'),
          ...requireAuth({ keepAlive: true })
        }
      ]
    },
    {
      path: '/dashboard',
      name: 'dashboard',
      redirect: (to) => {
        const { tab, ...query } = to.query
        return {
          name: 'SystemManage',
          query: { ...query, tab: tab === 'feedback' ? 'feedback' : 'overview' },
          hash: to.hash
        }
      }
    },
    {
      path: '/agent-manage',
      name: 'agent-manage',
      component: AppLayout,
      children: [
        {
          path: '',
          name: 'AgentManageComp',
          component: () => import('../../pages/AgentManageView.vue'),
          ...requireAuth({ keepAlive: false })
        }
      ]
    },
    {
      path: '/system-manage',
      component: AppLayout,
      children: [
        {
          path: '',
          name: 'SystemManage',
          component: () => import('../../pages/SystemManageView.vue'),
          ...requireAuth({ keepAlive: false, requiresAdmin: true })
        }
      ]
    },
    {
      path: '/extensions',
      name: 'extensions',
      component: AppLayout,
      children: [
        {
          path: '',
          name: 'ExtensionsComp',
          component: () => import('../../pages/ExtensionsView.vue'),
          ...requireAuth({ keepAlive: false }),
          children: [
            {
              path: 'knowledge-bases/:kbId',
              name: 'ExtensionKnowledgeBaseDetail',
              component: () => import('../../pages/KnowledgeBaseInfoView.vue'),
              ...requireAuth({ keepAlive: false, requiresAdmin: true })
            },
            {
              path: 'knowledge-bases/:kbId/evaluation/:datasetId',
              name: 'ExtensionEvaluationBenchmarkDetail',
              component: () => import('../../pages/EvaluationBenchmarkDetailView.vue'),
              ...requireAuth({ keepAlive: false, requiresAdmin: true })
            },
            {
              path: 'mcp/:slug',
              name: 'ExtensionMcpDetail',
              component: () => import('../../modules/extensions/ui/McpDetailView.vue'),
              ...requireAuth({ keepAlive: false, requiresSuperAdmin: true })
            },
            {
              path: 'skill/:slug',
              name: 'ExtensionSkillDetail',
              component: () => import('../../modules/extensions/ui/SkillDetailView.vue'),
              ...requireAuth({ keepAlive: false })
            }
          ]
        }
      ]
    },
    {
      // [pisuan-custom] 领域知识库工厂（0.7 迁入）：工厂主页 / EIA 数据工作台 / 通用域管线
      path: '/domain-factory',
      name: 'DomainFactory',
      component: AppLayout,
      children: [
        {
          path: '',
          name: 'DomainFactoryMain',
          component: () => import('../../pages/DomainFactoryView.vue'),
          ...requireAuth({ keepAlive: false })
        },
        {
          path: 'eia-data',
          component: () => import('../../modules/eia-data/ui/EiaDataLayout.vue'),
          children: [
            {
              path: '',
              name: 'EiaDataFactory',
              component: () => import('../../pages/EiaDataView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'lexicon',
              name: 'EiaDataLexicon',
              component: () => import('../../pages/EiaLexiconView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'library',
              name: 'EiaDataLibrary',
              component: () => import('../../pages/EiaLibraryView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'meta',
              name: 'EiaDataMeta',
              component: () => import('../../pages/EiaMetaView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'standards',
              name: 'EiaDataStandards',
              component: () => import('../../pages/EiaStandardsView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'sections',
              name: 'EiaDataSections',
              component: () => import('../../pages/EiaSectionsView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'expectations',
              name: 'EiaDataExpectations',
              component: () => import('../../pages/EiaExpectationsView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'formulas',
              name: 'EiaDataFormulas',
              component: () => import('../../pages/EiaFormulasView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'entities',
              name: 'EiaDataEntities',
              component: () => import('../../pages/EiaEntitiesView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'paradigms',
              name: 'EiaDataParadigms',
              component: () => import('../../pages/EiaParadigmsView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'forms',
              name: 'EiaDataForms',
              component: () => import('../../pages/EiaFormsView.vue'),
              ...requireAuth({ keepAlive: false })
            }
          ]
        },
        {
          // [pisuan-custom] 通用域：与 eia-data 平级的语料加工通用管线（壳复用 eia chrome 配方），admin 工具页一并迁入
          path: 'general',
          component: () => import('../../modules/factory-core/ui/GeneralLayout.vue'),
          children: [
            {
              // [pisuan-custom] 裸访问 /general 时默认落到总览
              path: '',
              redirect: { name: 'GeneralOverview' }
            },
            {
              path: 'overview',
              name: 'GeneralOverview',
              component: () => import('../../pages/GeneralOverviewView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'data-sources',
              name: 'GeneralData',
              component: () => import('../../pages/GeneralDataView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'workbench',
              name: 'GeneralWorkbench',
              component: () => import('../../pages/GeneralWorkbenchView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              path: 'attribution',
              name: 'GeneralAttribution',
              component: () => import('../../pages/GeneralAttributionView.vue'),
              ...requireAuth({ keepAlive: false })
            },
            {
              // [pisuan-custom] localized 线终态新增三页（D:/gitee 11-29 迭代）
              path: 'regulation-library',
              name: 'GeneralRegulationLibrary',
              component: () => import('../../pages/RegulationLibraryView.vue'),
              ...requireAuth({ keepAlive: false, requiresAdmin: true })
            },
            {
              path: 'standard-governance',
              name: 'GeneralStandardGovernance',
              component: () => import('../../pages/StandardGovernanceView.vue'),
              ...requireAuth({ keepAlive: false, requiresAdmin: true })
            },
            {
              path: 'quality-report',
              name: 'GeneralQualityReport',
              component: () => import('../../pages/QualityReportView.vue'),
              ...requireAuth({ keepAlive: false, requiresAdmin: true })
            },
            {
              path: 'prompt-config',
              name: 'DomainFactoryPromptConfig',
              component: () => import('../../pages/PromptConfigView.vue'),
              ...requireAuth({ keepAlive: false, requiresAdmin: true })
            },
            {
              path: 'outline-template',
              name: 'DomainFactoryOutlineTemplate',
              component: () => import('../../pages/DomainOutlineTemplateView.vue'),
              ...requireAuth({ keepAlive: false, requiresAdmin: true })
            },
            {
              path: 'entity-builder',
              name: 'DomainEntityBuilder',
              component: () => import('../../pages/DomainEntityBuilderView.vue'),
              ...requireAuth({ keepAlive: false, requiresAdmin: true })
            }
          ]
        }
      ]
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'NotFound',
      component: () => import('../../pages/EmptyView.vue'),
      meta: { requiresAuth: false }
    }
  ]
})

/** 保存访客的登录返回目标；异步页面解析和身份恢复都可能遇到未登录状态。 */
function redirectGuest(to) {
  if (to.matched.some((record) => record.meta.requiresAuth) && !useUserStore().isLoggedIn) {
    sessionStorage.setItem('redirect', to.fullPath)
    return '/login'
  }
}

// 按标签迁移已发布的管理链接，并保留标签之外的定位信息。
router.beforeEach((to) => {
  if (to.name !== 'login') demoLogin = null
  if (to.name !== 'AgentManageComp') return
  const { tab, agent } = to.query
  if (tab === 'providers' || tab === 'integration') {
    return { name: 'SystemManage', query: to.query, hash: to.hash }
  }
  // 智能体配置已并入扩展页，带智能体的书签仍要打开对应编辑器。
  if (tab === 'agents' || (agent && tab !== 'schedules')) {
    return { name: 'ExtensionsComp', query: { ...to.query, tab: 'agents' }, hash: to.hash }
  }
})

// 已有凭据的身份恢复仍在导航跟踪之后，服务异常沿用 App 的重试界面。
router.beforeResolve(async (to) => {
  const requiresAdmin = to.matched.some((record) => record.meta.requiresAdmin)
  const isDashboard = to.name === 'SystemManage' && ['overview', 'feedback'].includes(to.query.tab)
  const requiresSuperAdmin = isDashboard || to.matched.some((record) => record.meta.requiresSuperAdmin)

  const userStore = useUserStore()

  // 如果有 token 但用户信息未加载，先获取用户信息
  const requestToken = userStore.token
  if (requestToken && !userStore.userId) {
    try {
      await userStore.getCurrentUser()
    } catch (error) {
      // 只处理当前凭据的错误；服务异常拒绝导航并保留重试能力。
      if (userStore.token === requestToken) {
        if (error.status !== 401) throw error
        userStore.logout()
      }
    }
  }

  const login = redirectGuest(to)
  if (login) return login
  const isAdmin = userStore.isAdmin
  const isSuperAdmin = userStore.isSuperAdmin

  if ((requiresAdmin && !isAdmin) || (requiresSuperAdmin && !isSuperAdmin)) {
    message.warning(isDashboard ? '无权访问数据总览' : '无权访问此页面')
    return '/agent'
  }

  // 如果用户已登录但访问登录页，按 redirect 参数跳转
  if (to.path === '/login' && userStore.isLoggedIn && !demoLogin) {
    return sanitizeRedirect(to.query.redirect)
  }

  // 其他情况正常导航
  return true
})

export default router
