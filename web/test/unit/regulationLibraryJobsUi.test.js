// 任务记录交互的源码契约：不挂载组件、不 mock API，直接断言视图源码。
// 任务卡片的真实点击行为由真实页面验证；接口契约由 regulationLibraryApiBackend.test.js 覆盖。
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { parse } from 'vue/compiler-sfc'

const viewSource = readFileSync(
  new URL('../../src/views/RegulationLibraryView.vue', import.meta.url),
  'utf8'
)

test('视图 SFC 可解析', () => {
  const { errors, descriptor } = parse(viewSource)
  assert.deepEqual(errors, [])
  assert.ok(descriptor.template, '应有模板')
})

test('任务记录入口保留,旧 enrich 任务入口不再引用', () => {
  // 旧 enrich 任务入口已由「任务记录」抽屉承载;文档列表不得再暴露旧入口或直连旧 API
  assert.match(viewSource, /任务记录/)
  assert.match(viewSource, /openDirectJobs/)
  assert.doesNotMatch(viewSource, /listEnrichJobs\(/)
  assert.doesNotMatch(viewSource, /enqueue_batch_enrich_jobs/)
  assert.doesNotMatch(viewSource, /regulationApi\.listEnrichJobs/)
})

test('任务卡片保留复制 ID 与失败页重试交互', () => {
  assert.match(viewSource, /copyJobTaskId/)
  assert.match(viewSource, /retryFailedPages/)
  // 失败页契约读取与按钮显隐条件(partial/failed 且有失败页)
  assert.match(viewSource, /job\.result\?\.failed_pages/)
  assert.match(viewSource, /\['partial', 'failed'\]\.includes\(job\.status\) && jobFailedPages\(job\)\.length/)
})
