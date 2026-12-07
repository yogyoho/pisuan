/**
 * Standard Governance API
 * 领域无关标准限值治理只读桥（references registry + PostgreSQL indicators）。
 */
import { apiAdminGet, apiAdminPost, buildQuery } from '@/apis/base'

export const standardGovernanceApi = {
  /** 统一治理快照：{ contracts, summary, standards } */
  getSnapshot: (params = {}) => {
    const query = buildQuery(params)
    return apiAdminGet(
      '/api/regulation-library/governance/standards' + (query ? `?${query}` : '')
    )
  },

  /** 将 references standards projection 导入 DB canonical registry；checksum 幂等 */
  importReferenceRegistry: () =>
    apiAdminPost('/api/regulation-library/governance/registry/import')
}
