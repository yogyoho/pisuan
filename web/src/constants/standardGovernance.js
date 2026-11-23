/**
 * 标准限值治理展示字典。
 * 状态、层级和来源徽标必须从这些字典取中文；禁止在组件模板里硬编码英文枚举。
 */

export const STANDARD_GOVERNANCE_LABELS = Object.freeze({
  domains: Object.freeze({
    all: '全部领域',
    eia: '环评域',
    general: '通用域'
  }),
  sources: Object.freeze({
    all: '全部来源',
    registry: '文件注册',
    postgres: '数据库行',
    enrich: '机器抽取',
    expert: '专家行'
  }),
  layers: Object.freeze({
    all: '全部层级',
    authority: '权威',
    reviewed: '已核验',
    candidate: '候选',
    conflict: '冲突',
    discarded: '已丢弃'
  }),
  registryStatuses: Object.freeze({
    registered: '已注册',
    unregistered: '仅数据库'
  }),
  canonicalStatuses: Object.freeze({
    registered: '已登记',
    missing: '未登记'
  }),
  layersSummary: Object.freeze({
    authority: '权威',
    reviewed: '已核验',
    candidate: '候选'
  }),
  tierTypes: Object.freeze({
    framework: '框架标准',
    quality_limit: '质量限值',
    emission_limit: '排放限值',
    method_param: '方法参数',
    pending: '待定级'
  }),
  verificationStates: Object.freeze({
    needs_verification: '待人工核对',
    verified: '已核对'
  }),
  sourceOwners: Object.freeze({
    reference_file: '文件注册投影',
    postgres: '数据库',
    none: '无'
  }),
  rowSources: Object.freeze({
    enrich: '机器抽取',
    expert: '专家行'
  }),
  extractStatuses: Object.freeze({
    success: '成功',
    failed: '失败',
    skipped: '跳过',
    conflict: '冲突'
  }),
  unitStates: Object.freeze({
    verified: '已核验',
    pending: '待核验',
    mixed: '部分核验'
  }),
  reviewActions: Object.freeze({
    confirm: '确认',
    modify: '修改后核验',
    discard: '丢弃',
    resolve_conflict: '冲突裁决'
  }),
  reviewResults: Object.freeze({
    confirm: '已确认',
    modify: '已修改核验',
    discard: '已丢弃',
    resolve_conflict: '已完成冲突裁决'
  })
})

export const STANDARD_GOVERNANCE_FILTER_OPTIONS = Object.freeze({
  domain: Object.freeze([
    Object.freeze({ value: 'all', label: STANDARD_GOVERNANCE_LABELS.domains.all }),
    Object.freeze({ value: 'eia', label: STANDARD_GOVERNANCE_LABELS.domains.eia }),
    Object.freeze({ value: 'general', label: STANDARD_GOVERNANCE_LABELS.domains.general })
  ]),
  source: Object.freeze([
    Object.freeze({ value: 'all', label: STANDARD_GOVERNANCE_LABELS.sources.all }),
    Object.freeze({ value: 'registry', label: STANDARD_GOVERNANCE_LABELS.sources.registry }),
    Object.freeze({ value: 'postgres', label: STANDARD_GOVERNANCE_LABELS.sources.postgres }),
    Object.freeze({ value: 'enrich', label: STANDARD_GOVERNANCE_LABELS.sources.enrich }),
    Object.freeze({ value: 'expert', label: STANDARD_GOVERNANCE_LABELS.sources.expert })
  ]),
  layer: Object.freeze([
    Object.freeze({ value: 'all', label: STANDARD_GOVERNANCE_LABELS.layers.all }),
    Object.freeze({ value: 'authority', label: STANDARD_GOVERNANCE_LABELS.layers.authority }),
    Object.freeze({ value: 'reviewed', label: STANDARD_GOVERNANCE_LABELS.layers.reviewed }),
    Object.freeze({ value: 'candidate', label: STANDARD_GOVERNANCE_LABELS.layers.candidate }),
    Object.freeze({ value: 'conflict', label: STANDARD_GOVERNANCE_LABELS.layers.conflict }),
    Object.freeze({ value: 'discarded', label: STANDARD_GOVERNANCE_LABELS.layers.discarded })
  ])
})

export function standardGovernanceLabel(dictionary, key, fallback = '—') {
  return dictionary?.[key] || fallback
}

export function standardGovernanceVerification(key) {
  const normalized = key ? 'needs_verification' : 'verified'
  return STANDARD_GOVERNANCE_LABELS.verificationStates[normalized]
}
