import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { createServer } from 'vite'

async function withServer(run) {
  const server = await createServer({
    server: { middlewareMode: true, hmr: false },
    appType: 'custom'
  })
  try {
    await run(server)
  } finally {
    await server.close()
  }
}

test('governance badges use the shared Chinese dictionary', async () => {
  await withServer(async server => {
    const { STANDARD_GOVERNANCE_LABELS } = await server.ssrLoadModule(
      '/src/constants/standardGovernance.js'
    )
    assert.equal(STANDARD_GOVERNANCE_LABELS.layers.authority, '权威')
    assert.equal(STANDARD_GOVERNANCE_LABELS.layers.reviewed, '已核验')
    assert.equal(STANDARD_GOVERNANCE_LABELS.layers.candidate, '候选')
    assert.equal(STANDARD_GOVERNANCE_LABELS.registryStatuses.registered, '已注册')
    assert.equal(STANDARD_GOVERNANCE_LABELS.canonicalStatuses.registered, '已登记')
    assert.equal(STANDARD_GOVERNANCE_LABELS.sources.enrich, '机器抽取')
    assert.equal(STANDARD_GOVERNANCE_LABELS.sources.expert, '专家行')
  })
})

test('governance screen does not render native selects or raw enum badges', () => {
  const source = readFileSync(
    new URL('../../src/views/StandardGovernanceView.vue', import.meta.url),
    'utf8'
  )
  const template = source.slice(0, source.indexOf('</template>'))
  assert.doesNotMatch(template, /<select\b/)
  assert.doesNotMatch(template, /\{\{\s*row\.layer\s*\}\}/)
  assert.doesNotMatch(template, /\{\{\s*row\.source\s*\}\}/)
  assert.doesNotMatch(template, />\s*(registered|missing|candidate|authority|reviewed|enrich|expert)\s*</)
  const workbenchSource = readFileSync(
    new URL('../../src/components/standard-governance/StandardGovernanceWorkbench.vue', import.meta.url),
    'utf8'
  )
  assert.match(workbenchSource, /STANDARD_GOVERNANCE_LABELS/)
  assert.doesNotMatch(workbenchSource.slice(0, workbenchSource.indexOf('</template>')), /<select\b/)
  assert.doesNotMatch(workbenchSource, /\{\{\s*row\.source\s*\}\}/)
})
