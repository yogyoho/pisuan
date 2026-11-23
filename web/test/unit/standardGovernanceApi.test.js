import assert from 'node:assert/strict'
import test from 'node:test'
import { createPinia, setActivePinia } from 'pinia'
import { createServer } from 'vite'

const storageValues = new Map()
globalThis.localStorage = {
  getItem: (key) => storageValues.get(key) ?? null,
  setItem: (key, value) => storageValues.set(key, String(value)),
  removeItem: (key) => storageValues.delete(key),
  clear: () => storageValues.clear()
}

async function withServer(run) {
  const server = await createServer({
    server: { middlewareMode: true, hmr: false },
    appType: 'custom',
    plugins: [
      {
        name: 'standard-governance-message-api',
        enforce: 'pre',
        resolveId(id) {
          return id === 'ant-design-vue' ? '\0standard-governance-message-api' : null
        },
        load(id) {
          if (id !== '\0standard-governance-message-api') return null
          return 'export const message = { error() {}, success() {} }'
        }
      }
    ]
  })

  try {
    await run(server)
  } finally {
    await server.close()
  }
}

test('getSnapshot requests the governance owner with encoded filters', async () => {
  await withServer(async (server) => {
    setActivePinia(createPinia())
    const { useUserStore } = await server.ssrLoadModule('/src/stores/user.js')
    useUserStore().userRole = 'admin'
    useUserStore().token = 'admin-storage-token'
    const requests = []
    globalThis.fetch = async (url, options) => {
      requests.push({ url: String(url), options })
      return new Response(JSON.stringify({ contracts: {}, summary: {}, standards: [] }), {
        headers: { 'content-type': 'application/json' }
      })
    }

    const { standardGovernanceApi } = await server.ssrLoadModule(
      '/src/apis/standard-governance.js'
    )
    await standardGovernanceApi.getSnapshot({
      domain: 'eia',
      source: 'registry',
      layer: 'authority',
      keyword: 'GB 123/2025'
    })

    assert.equal(requests.length, 1)
    assert.equal(requests[0].options.method, 'GET')
    const url = new URL(requests[0].url, 'http://pisuan.local')
    assert.equal(url.pathname, '/api/regulation-library/governance/standards')
    assert.equal(url.searchParams.get('domain'), 'eia')
    assert.equal(url.searchParams.get('source'), 'registry')
    assert.equal(url.searchParams.get('layer'), 'authority')
    assert.equal(url.searchParams.get('keyword'), 'GB 123/2025')
  })
})
