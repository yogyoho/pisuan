/**
 * 标准规范库处理状态字典；后端 run_status 直接使用同一枚举。
 */

export const REGULATION_STATUS_ORDER = Object.freeze([
  'not_extracted',
  'queued',
  'running',
  'success',
  'partial',
  'failed',
  'conflict',
  'canceled'
])

export const REGULATION_STATUS_LABELS = Object.freeze({
  not_extracted: '未提取',
  empty: '无索引',
  indexed: '待加工',
  queued: '已排队',
  running: '加工中',
  success: '加工成功',
  partial: '部分成功',
  failed: '加工失败',
  conflict: '存在冲突',
  canceled: '已取消'
})

export const REGULATION_STATUS_CLASSES = Object.freeze({
  not_extracted: 'gray',
  empty: 'gray',
  indexed: 'warn',
  queued: 'main',
  running: 'main',
  success: 'ok',
  partial: 'warn',
  failed: 'err',
  conflict: 'orange',
  canceled: 'gray'
})

export const REGULATION_TABLE_ROLE_LABELS = Object.freeze({
  limit: '限值表',
  method: '方法表',
  criteria: '判定表',
  param: '参数表',
  review_pending: '待分类',
  other: '其他'
})

export const REGULATION_TABLE_ROLE_CLASSES = Object.freeze({
  limit: 'main',
  method: 'ok',
  criteria: 'violet',
  param: 'orange',
  review_pending: 'warn',
  other: 'gray'
})

export const PDF_DIRECT_INDICATOR_STATUS_LABELS = Object.freeze({
  candidate: '候选',
  published: '已发布',
  discarded: '已丢弃'
})

export const PDF_DIRECT_INDICATOR_STATUS_CLASSES = Object.freeze({
  candidate: 'orange',
  published: 'ok',
  discarded: 'gray'
})

export function regulationStatusLabel(status, fallback = status || '—') {
  return REGULATION_STATUS_LABELS[status] || fallback
}

export function regulationStatusClass(status) {
  return REGULATION_STATUS_CLASSES[status] || 'gray'
}

export function regulationTableRoleLabel(role, fallback = role || '未分类') {
  return REGULATION_TABLE_ROLE_LABELS[role] || fallback
}

export function regulationTableRoleClass(role) {
  return REGULATION_TABLE_ROLE_CLASSES[role] || 'gray'
}

export function pdfDirectIndicatorStatusLabel(status, fallback = status || '—') {
  return PDF_DIRECT_INDICATOR_STATUS_LABELS[status] || fallback
}

export function pdfDirectIndicatorStatusClass(status) {
  return PDF_DIRECT_INDICATOR_STATUS_CLASSES[status] || 'gray'
}
