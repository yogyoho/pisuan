import assert from 'node:assert/strict'
import test from 'node:test'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
import { readFileSync, mkdirSync, writeFileSync } from 'node:fs'
import { Window } from 'happy-dom'
import { compileScript, parse } from 'vue/compiler-sfc'

const browserWindow = new Window({ url: 'http://localhost:5173/' })
globalThis.window = browserWindow
globalThis.document = browserWindow.document
globalThis.Element = browserWindow.Element
globalThis.Node = browserWindow.Node
globalThis.SVGElement = browserWindow.SVGElement
Object.defineProperty(globalThis, 'navigator', { configurable: true, value: browserWindow.navigator })

const standards = [
  {
    doc_code: 'GB 3838-2002',
    title: '地表水环境质量标准',
    domain: 'eia',
    registry_status: 'registered',
    canonical_status: 'registered',
    registry: { owner: 'reference_file', path: 'references/standards_index.json', tier: 'quality_limit', needs_verification: true },
    canonical: { source_batch_id: 'ref-test-1', imported_at: '2026-11-21T00:00:00Z' },
    limit_tables: [{ key: 'gb3838', desc: '地表水限值', seed_row_count: 1, needs_verification: true }],
    indicators: [
      {
        id: 'candidate-1', doc_code: 'GB 3838-2002', unit_no: '表1', pollutant: '总磷',
        metric: '最高允许浓度', limit_value: 0.2, unit: 'mg/L', condition: '湖库',
        category: 'III 类', period: '月均', source: 'enrich', layer: 'candidate', verified_at: null,
        conflict_state: 'none',
        provenance: { chunk_id: 'chunk-1', table_key: 'gb3838', storage: 'postgres', table: 'standard_indicators' }
      },
      {
        id: 'expert-1', doc_code: 'GB 3838-2002', unit_no: '表1', pollutant: '溶解氧',
        metric: '最低浓度', limit_value: 5, unit: 'mg/L', condition: 'III 类',
        category: '', period: '', source: 'expert', layer: 'authority',
        conflict_state: 'unresolved',
        verified_at: '2026-11-20T00:00:00Z', verified_by: 'expert',
        provenance: { chunk_id: null, table_key: 'gb3838', storage: 'postgres', table: 'standard_indicators' }
      },
      {
        id: 'conflict-1', doc_code: 'GB 3838-2002', unit_no: '表1', pollutant: '汞',
        metric: '最高允许浓度', limit_value: 0.05, unit: 'mg/L', condition: '湖库',
        category: 'III 类', period: '月均', source: 'enrich', layer: 'conflict',
        review_state: 'active', verified_at: null, conflict_state: 'unresolved',
        provenance: { chunk_id: 'chunk-4', table_key: 'gb3838', storage: 'postgres', table: 'standard_indicators' }
      },
      {
        id: 'discarded-1', doc_code: 'GB 3838-2002', unit_no: '表1', pollutant: '镉',
        metric: '最高允许浓度', limit_value: 0.01, unit: 'mg/L', condition: '湖库',
        category: 'III 类', period: '月均', source: 'enrich', layer: 'candidate',
        review_state: 'discarded', discarded_by: 'reviewer',
        discarded_at: '2026-11-20T00:00:00Z', conflict_state: 'none',
        verified_at: null,
        provenance: { chunk_id: 'chunk-3', table_key: null, storage: 'postgres', table: 'standard_indicators' }
      }
    ],
    indicator_summary: { total: 3, authority: 1, reviewed: 0, candidate: 1 }
  },
  {
    doc_code: 'GB 3095-2012',
    title: '环境空气质量标准',
    domain: 'eia',
    registry_status: 'registered',
    canonical_status: 'registered',
    registry: { owner: 'reference_file', path: 'references/standards_index.json', tier: 'quality_limit', needs_verification: true },
    canonical: { source_batch_id: 'ref-test-1' },
    limit_tables: [],
    indicators: [
      {
        id: 'verified-1', doc_code: 'GB 3095-2012', unit_no: '表1', pollutant: 'SO2',
        metric: '年均', limit_value: 60, unit: 'μg/m³', condition: '二级',
        category: '二级', period: '年均', source: 'enrich', layer: 'reviewed',
        verified_at: '2026-11-20T00:00:00Z', verified_by: 'reviewer',
        provenance: { chunk_id: 'chunk-2', table_key: null, storage: 'postgres', table: 'standard_indicators' }
      }
    ],
    indicator_summary: { total: 1, authority: 0, reviewed: 1, candidate: 0 }
  }
]

async function mountWorkbench({ filters = { domain: 'all', source: 'all', layer: 'all' } } = {}) {
  const source = readFileSync(
    new URL('../../src/components/standard-governance/StandardGovernanceWorkbench.vue', import.meta.url),
    'utf8'
  )
  const compiled = compileScript(parse(source).descriptor, {
    id: 'standard-governance-workbench-test',
    inlineTemplate: true
  }).content
    .replace(
      /from ["']@\/apis\/regulation_library_api["']/,
      `from "${pathToFileURL(path.resolve('.tmp/standard-governance-workbench-api.js')).href}"`
    )
    .replace(
      /from ["']@\/constants\/standardGovernance["']/,
      `from "${pathToFileURL(path.resolve('src/constants/standardGovernance.js')).href}"`
    )

  mkdirSync(path.resolve('.tmp'), { recursive: true })
  writeFileSync(path.resolve('.tmp/standard-governance-workbench-api.js'), `
    export const regulationLibraryApi = {
      verifyUnit: async (...args) => { globalThis.__verifyCalls.push(args); return { updated: 2 } },
      unverifyUnit: async (...args) => { globalThis.__unverifyCalls.push(args); return { updated: 1 } },
      reviewIndicator: async (...args) => {
        if (globalThis.__reviewError) throw new Error(globalThis.__reviewError)
        globalThis.__reviewCalls.push(args)
        return { updated: 1 }
      }
    }
  `)
  writeFileSync(path.resolve('.tmp/StandardGovernanceWorkbench.js'), compiled)

  const { flushPromises, mount } = await import('@vue/test-utils')
  globalThis.__verifyCalls = []
  globalThis.__unverifyCalls = []
globalThis.__reviewCalls = []
  globalThis.__mountSequence = (globalThis.__mountSequence || 0) + 1
  const wrapper = mount((await import(`${pathToFileURL(path.resolve('.tmp/StandardGovernanceWorkbench.js')).href}?test=${globalThis.__mountSequence}`)).default, {
    attachTo: document.body,
    props: { standards, filters }
  })
  await flushPromises()
  return { wrapper, flush: flushPromises }
}

test('workbench renders master queue and groups indicators by unit', async () => {
  const { wrapper } = await mountWorkbench()
  try {
    const queue = wrapper.findAll('.fam-item')
    assert.equal(queue.length, 2)
    assert.equal(wrapper.find('.detail-head h3').text(), 'GB 3838-2002')
    assert.ok(wrapper.find('.fam-search .inp').exists(), 'queue should use paradigm search style')
    assert.ok(wrapper.find('.fam-main').exists(), 'queue item should use paradigm list layout')
    assert.ok(wrapper.find('.mini-dot').exists(), 'candidate indicator should show mini dot')
    assert.equal(wrapper.find('.fam-cnt.num').text().trim(), '1 候选')
    assert.equal(wrapper.find('.fam-cnt').attributes('title'), '候选指标行数')
    assert.match(wrapper.find('.unit-head').text(), /表1/)
    assert.match(wrapper.find('.unit-head').text(), /待核验/)
    assert.equal(wrapper.findAll('.indicator-card').length, 4)
    assert.match(wrapper.find('.indicator-card').text(), /权威/)
    assert.doesNotMatch(wrapper.find('.indicator-card').text(), /authority/)
    const governanceOptions = await import('../../src/constants/standardGovernance.js')
    assert.deepEqual(
      governanceOptions.STANDARD_GOVERNANCE_FILTER_OPTIONS.layer.map(item => item.value),
      ['all', 'authority', 'reviewed', 'candidate', 'conflict', 'discarded']
    )
  } finally {
    wrapper.unmount()
  }
})

test('unit verification calls the owning API and requests a reload', async () => {
  const { wrapper, flush } = await mountWorkbench()
  try {
    await wrapper.find('.unit-action').trigger('click')
    await flush()
    assert.deepEqual(globalThis.__verifyCalls, [['GB 3838-2002', '表1']])
    assert.deepEqual(globalThis.__unverifyCalls, [])
    assert.match(wrapper.find('.action-message').text(), /已核验/)
    assert.equal(wrapper.emitted('reload')?.length, 1)
  } finally {
    wrapper.unmount()
  }
})

test('verified enrich-only unit exposes undo through the same owning API', async () => {
  const { wrapper, flush } = await mountWorkbench()
  try {
    await wrapper.findAll('.fam-item')[1].trigger('click')
    await flush()
    await wrapper.find('.unit-action').trigger('click')
    await flush()
    assert.deepEqual(globalThis.__unverifyCalls, [['GB 3095-2012', '表1']])
    assert.equal(wrapper.emitted('reload')?.length, 1)
  } finally {
    wrapper.unmount()
  }
})

test('unit actions explicitly apply to the whole unit', async () => {
  const { wrapper } = await mountWorkbench()
  try {
    assert.equal(wrapper.find('.unit-action').attributes('title'), '操作作用于整个条款 / 表单元')
    assert.equal(wrapper.find('.unit-action').attributes('disabled'), undefined)
  } finally {
    wrapper.unmount()
  }
})

test('candidate filtering keeps unit verification available', async () => {
  const { wrapper } = await mountWorkbench()
  try {
    assert.equal(wrapper.find('.unit-action').text(), '单元核验')
    assert.equal(wrapper.find('.unit-action').attributes('title'), '操作作用于整个条款 / 表单元')
  } finally {
    wrapper.unmount()
  }
})

test('candidate rows expose row review while authority rows stay protected', async () => {
  const { wrapper } = await mountWorkbench()
  try {
    const cards = wrapper.findAll('.indicator-card')
    const candidateCard = cards.find(card => card.text().includes('总磷'))
    const conflictCard = cards.find(card => card.text().includes('汞'))
    const authorityCard = cards.find(card => card.text().includes('溶解氧'))
    const discardedCard = cards.find(card => card.text().includes('镉'))
    assert.deepEqual(
      candidateCard.findAll('.row-action').map(button => button.text()),
      ['确认', '修改后核验', '丢弃']
    )
    assert.equal(authorityCard.findAll('.row-action').length, 0)
    assert.deepEqual(
      conflictCard.findAll('.row-action').map(button => button.text()),
      ['丢弃', '冲突裁决']
    )
    assert.equal(discardedCard.findAll('.row-action').length, 0)
    assert.match(discardedCard.text(), /已丢弃 · reviewer/)
  } finally {
    wrapper.unmount()
  }
})

test('confirm submits the owning row review API and reloads', async () => {
  const { wrapper, flush } = await mountWorkbench()
  try {
    await wrapper.find('.indicator-card .row-action').trigger('click')
    assert.ok(wrapper.find('.review-modal').exists())
    await wrapper.find('.review-submit').trigger('click')
    await flush()
    assert.deepEqual(globalThis.__reviewCalls, [[
      'candidate-1',
      { action: 'confirm', updates: {}, note: '' }
    ]])
    assert.equal(wrapper.emitted('reload')?.length, 1)
    assert.match(wrapper.find('.action-message').text(), /已确认/)
    assert.equal(wrapper.find('.review-modal').exists(), false)
  } finally {
    wrapper.unmount()
  }
})

test('modify sends only changed values and reloads', async () => {
  const { wrapper, flush } = await mountWorkbench()
  try {
    await wrapper.findAll('.indicator-card .row-action')[1].trigger('click')
    await wrapper.find('input[name="pollutant"]').setValue('总磷（以 P 计）')
    await wrapper.find('input[name="limit_value"]').setValue('0.25')
    await wrapper.find('.review-submit').trigger('click')
    await flush()
    assert.deepEqual(globalThis.__reviewCalls, [[
      'candidate-1',
      {
        action: 'modify',
        updates: { pollutant: '总磷（以 P 计）', limit_value: 0.25 },
        note: ''
      }
    ]])
    assert.equal(wrapper.emitted('reload')?.length, 1)
  } finally {
    wrapper.unmount()
  }
})

test('modify rejects a cleared numeric limit instead of submitting zero', async () => {
  const { wrapper, flush } = await mountWorkbench()
  try {
    await wrapper.findAll('.indicator-card .row-action')[1].trigger('click')
    await wrapper.find('input[name="limit_value"]').setValue('')
    await wrapper.find('.review-submit').trigger('click')
    await flush()
    assert.match(wrapper.find('.review-error').text(), /限值/)
    assert.deepEqual(globalThis.__reviewCalls, [])
    assert.ok(!wrapper.emitted('reload'))
  } finally {
    wrapper.unmount()
  }
})

test('discard requires an audit note before submission', async () => {
  const { wrapper, flush } = await mountWorkbench()
  try {
    await wrapper.findAll('.indicator-card .row-action')[2].trigger('click')
    await wrapper.find('.review-submit').trigger('click')
    assert.deepEqual(globalThis.__reviewCalls, [])
    assert.match(wrapper.find('.review-error').text(), /必须填写/)

    await wrapper.find('textarea[name="note"]').setValue('重复抽取，保留权威行')
    await wrapper.find('.review-submit').trigger('click')
    await flush()
    assert.deepEqual(globalThis.__reviewCalls, [[
      'candidate-1',
      { action: 'discard', updates: {}, note: '重复抽取，保留权威行' }
    ]])
    assert.equal(wrapper.emitted('reload')?.length, 1)
  } finally {
    wrapper.unmount()
  }
})

test('row review API failures stay visible and do not reload', async () => {
  const { wrapper, flush } = await mountWorkbench()
  try {
    globalThis.__reviewError = '该候选已被其他治理员处理'
    await wrapper.find('.indicator-card .row-action').trigger('click')
    await wrapper.find('.review-submit').trigger('click')
    await flush()
    assert.match(wrapper.find('.review-error').text(), /该候选已被其他治理员处理/)
    assert.deepEqual(globalThis.__reviewCalls, [])
    assert.ok(!wrapper.emitted('reload'))
    assert.ok(wrapper.find('.review-modal').exists(), 'failure keeps the dialog open')
  } finally {
    wrapper.unmount()
  }
})
