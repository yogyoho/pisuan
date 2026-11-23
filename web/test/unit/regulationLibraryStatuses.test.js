import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { parse } from 'vue/compiler-sfc'

test('regulation library uses one canonical status taxonomy across API and UI', async () => {
  const constants = await import('../../src/constants/regulationLibrary.js')
  const source = readFileSync(
    new URL('../../src/views/RegulationLibraryView.vue', import.meta.url),
    'utf8'
  )
  parse(source)

  assert.deepEqual(constants.REGULATION_STATUS_ORDER, [
    'not_extracted',
    'queued',
    'running',
    'success',
    'partial',
    'failed',
    'conflict',
    'canceled'
  ])
  assert.equal(constants.regulationStatusLabel('not_extracted'), '未提取')
  assert.equal(constants.regulationStatusLabel('queued'), '已排队')
  assert.equal(constants.regulationStatusLabel('partial'), '部分成功')
  assert.equal(constants.regulationStatusLabel('canceled'), '已取消')
  assert.equal(constants.regulationStatusClass('not_extracted'), 'gray')

  assert.match(source, /statusCounts = computed\(\(\) => summary\.value\.status_counts/)
  assert.match(source, /DIRECT_STATUS_CHIPS/)
  assert.match(source, /regulationStatusLabel\(record\.run_status, '未提取'\)/)
  assert.doesNotMatch(source, /process_status_counts/)
  assert.doesNotMatch(source, /runStatusCounts = computed/)
  assert.doesNotMatch(source, /run_status_counts/)
  assert.doesNotMatch(source, /runMeta = \{/)
})
