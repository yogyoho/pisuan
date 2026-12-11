import { apiGet } from './base'

/** 报告工作台接口：只读取当前用户可发现的报告项目与上下文摘要。 */
export const workbenchApi = {
  getProjects: (limit = 100) => apiGet(`/api/domain-factory/workbench/projects?limit=${encodeURIComponent(limit)}`)
}
