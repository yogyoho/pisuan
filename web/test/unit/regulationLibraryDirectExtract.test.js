import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { parse } from 'vue/compiler-sfc'

const apiSource = readFileSync(
  new URL('../../src/apis/regulation-library.js', import.meta.url),
  'utf8'
)
const viewSource = readFileSync(
  new URL('../../src/views/RegulationLibraryView.vue', import.meta.url),
  'utf8'
)
const { descriptor } = parse(viewSource)
const governanceSource = readFileSync(
  new URL('../../src/views/StandardGovernanceView.vue', import.meta.url),
  'utf8'
)

test('direct extraction UI uses owning API and canonical badges', () => {
  assert.match(apiSource, /createPdfExtractJobs:/)
  assert.match(apiSource, /listPdfExtractJobs:/)
  assert.match(apiSource, /getPdfExtractJob:/)
  assert.match(apiSource, /cancelPdfExtractJob:/)
  assert.match(apiSource, /listPdfExtractIndicators:/)
  assert.match(apiSource, /reviewPdfExtractIndicator:/)

  assert.match(viewSource, /directOpen = ref\(/)
  assert.match(viewSource, /fetchDirectJobs = async/)
  assert.match(viewSource, /createDirectJobs = async/)
  assert.match(viewSource, /regulationStatusLabel\(job\.status/)
  assert.match(viewSource, /regulationStatusLabel\(directDetail\.status/)
  assert.match(viewSource, /原文直连抽取/)
  assert.doesNotMatch(viewSource, /fetch\(['"]\/api\/regulation-library\/pdf-extract/)
  assert.match(viewSource, /@click="openDirectJobs"/)
  assert.match(viewSource, /直连任务/)
  const template = descriptor.template?.content || ''
  assert.doesNotMatch(template, /@click="openJobs"/)
  assert.doesNotMatch(template, /<button[^>]*>任务<\/button>/)
})

test('selection actions render above the table header instead of below the list', () => {
  const { descriptor } = parse(viewSource)
  const template = descriptor.template?.content || ''
  const toolbarIndex = template.lastIndexOf('<div class="toolbar">')
  const selectionIndex = template.indexOf('<div v-if="items.length || isFiltered" class="batch-bar">')
  const tableIndex = template.indexOf('<div v-if="items.length" class="tbl-scroll">')

  assert.ok(toolbarIndex >= 0, 'filter toolbar should exist')
  assert.ok(selectionIndex >= 0, 'selection action bar should exist')
  assert.ok(tableIndex >= 0, 'table scroll container should exist')
  assert.ok(
    toolbarIndex < selectionIndex && selectionIndex < tableIndex,
    `selection actions must appear above the table; toolbar=${toolbarIndex}, actions=${selectionIndex}, table=${tableIndex}`
  )
})

test('direct extraction review exposes table and clause candidates', () => {
  const { descriptor } = parse(viewSource)
  const template = descriptor.template?.content || ''
  assert.match(template, /directDetailOpen/)
  assert.match(template, /directDetail\.tables/)
  assert.match(template, /directDetail\.clauses/)
  assert.match(template, /表格候选/)
  assert.match(template, /条款候选/)
})

test('record extraction replaces chunk enrichment and powers detail data', () => {
  const { descriptor } = parse(viewSource)
  const template = descriptor.template?.content || ''

  assert.match(template, /批量原文提取/)
  assert.match(template, /hasDirectExtracted\(record\) \? '重抽' : '抽取'/)
  assert.match(template, /@click="openDirectConfirm\(\[record\.file_id\]\)"/)
  assert.match(template, /directConfirmOpen/)
  assert.doesNotMatch(template, /@click="openEnrich"/)
  assert.doesNotMatch(template, /detail\.units/)
  assert.doesNotMatch(template, /确认规范加工/)
  assert.doesNotMatch(viewSource, /submitEnrich = async/)
  assert.doesNotMatch(viewSource, /regulationApi\.createEnrichJobs/)

  assert.match(viewSource, /loadRecordDirect = async/)
  assert.match(viewSource, /listPdfExtractJobs\(\{[\s\S]*?file_id/)
  assert.match(viewSource, /latestRecordJob\.value = job/)
  assert.match(viewSource, /getPdfExtractJob\(job\.job_id\)/)
  assert.match(viewSource, /scheduleRecordDirectPolling/)
  assert.match(template, /directDetailForRecord(\?)?\.(tables|indicators|clauses)/)
  assert.match(template, /表格候选/)
  assert.match(template, /指标候选/)
  assert.match(template, /条款候选/)
})

test('standard governance exposes direct extraction candidates for review', () => {
  assert.match(governanceSource, /openDirectReview/)
  assert.match(governanceSource, /getPdfExtractJob/)
  assert.match(governanceSource, /candidate-table-html/)
  assert.match(governanceSource, /条款候选/)
  assert.match(governanceSource, /指标候选/)
  assert.match(governanceSource, /reviewPdfExtractIndicator/)
  // 表格候选渲染修正优先(corrected_html ?? table_html),守护 b1fd3fb6+71cd69e6 的行为
  assert.match(governanceSource, /sanitizedTableHtml\(table\.corrected_html \|\| table\.table_html\)/)
})
