/**
 * 标准规范库 API
 */
import { apiAdminGet, apiAdminPost, apiGet } from './base'

export const regulationApi = {
  getBinding: () => apiAdminGet('/api/regulation-library/kb/binding'),

  getQualityReport: () => apiAdminGet('/api/regulation-library/quality/report'),

  bindKnowledgeBase: (kbId) =>
    apiAdminPost('/api/regulation-library/kb/bind', { kb_id: kbId }),

  listDocuments: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== '')
    ).toString()
    return apiAdminGet('/api/regulation-library/documents' + (qs ? `?${qs}` : ''))
  },

  getDocumentDetail: (kbId, fileId) =>
    apiAdminGet(
      `/api/regulation-library/documents/${encodeURIComponent(fileId)}/detail?kb_id=${encodeURIComponent(kbId)}`
    ),

  enrichFile: (payload) => apiAdminPost('/api/regulation-library/enrich', payload),

  createEnrichJobs: (payload) => apiAdminPost('/api/regulation-library/jobs', payload),

  listEnrichJobs: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== '')
    ).toString()
    return apiAdminGet('/api/regulation-library/jobs' + (qs ? `?${qs}` : ''))
  },

  cancelEnrichJob: (taskId) =>
    apiAdminPost(`/api/regulation-library/jobs/${encodeURIComponent(taskId)}/cancel`),
  createPdfExtractJobs: (payload) =>
    apiAdminPost('/api/regulation-library/pdf-extract/jobs', payload),

  listPdfExtractJobs: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== '')
    ).toString()
    return apiAdminGet('/api/regulation-library/pdf-extract/jobs' + (qs ? `?${qs}` : ''))
  },

  getPdfExtractJob: (jobId) =>
    apiAdminGet(`/api/regulation-library/pdf-extract/jobs/${encodeURIComponent(jobId)}`),

  listPdfExtractIndicators: (jobId, params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== '')
    ).toString()
    return apiAdminGet(
      `/api/regulation-library/pdf-extract/jobs/${encodeURIComponent(jobId)}/indicators` + (qs ? `?${qs}` : '')
    )
  },

  reviewPdfExtractIndicator: (candidateId, payload) =>
    apiAdminPost(
      `/api/regulation-library/pdf-extract/indicators/${encodeURIComponent(candidateId)}/review`,
      payload
    ),

  batchReviewPdfExtractIndicators: (payload) =>
    apiAdminPost('/api/regulation-library/pdf-extract/indicators/batch-review', payload),

  savePdfExtractTableCorrection: (tableId, payload) =>
    apiAdminPost(
      `/api/regulation-library/pdf-extract/tables/${encodeURIComponent(tableId)}/correction`,
      payload
    ),

  reparsePdfExtractTableIndicators: (tableId) =>
    apiAdminPost(
      `/api/regulation-library/pdf-extract/tables/${encodeURIComponent(tableId)}/reparse-indicators`,
      {}
    ),

  retryPdfExtractFailedPages: (jobId, payload) =>
    apiAdminPost(
      `/api/regulation-library/pdf-extract/jobs/${encodeURIComponent(jobId)}/retry`,
      payload || {}
    ),

  cancelPdfExtractJob: (jobId) =>
    apiAdminPost(`/api/regulation-library/pdf-extract/jobs/${encodeURIComponent(jobId)}/cancel`),
  retryExtractTable: (runId, unitNo) =>
    apiAdminPost('/api/regulation-library/governance/tables/retry', {
      run_id: runId,
      unit_no: unitNo
    }),

  getPdfResponse: (kbId, fileId) =>
    apiGet(`/api/regulation-library/files/${encodeURIComponent(fileId)}/pdf?kb_id=${encodeURIComponent(kbId)}`, {}, true, 'blob'),

  listIndicators: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== '')
    ).toString()
    return apiAdminGet('/api/regulation-library/indicators' + (qs ? `?${qs}` : ''))
  },

  listTaxonomyRows: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== '')
    ).toString()
    return apiAdminGet('/api/regulation-library/taxonomy/rows' + (qs ? `?${qs}` : ''))
  }
}
