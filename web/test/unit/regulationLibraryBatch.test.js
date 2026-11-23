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
        name: 'regulation-library-message-api',
        enforce: 'pre',
        resolveId(id) {
          return id === 'ant-design-vue' ? '\0regulation-library-message-api' : null
        },
        load(id) {
          if (id !== '\0regulation-library-message-api') return null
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

test('createEnrichJobs submits only ordered kb and file IDs', async () => {
  await withServer(async (server) => {
    setActivePinia(createPinia())
    const { useUserStore } = await server.ssrLoadModule('/src/stores/user.js')
    useUserStore().userRole = 'admin'
    useUserStore().token = 'admin-storage-token'
    const requests = []
    globalThis.fetch = async (url, options) => {
      requests.push({ url: String(url), options })
      return new Response(JSON.stringify({ job_id: 'job-1', tasks: [] }), {
        headers: { 'content-type': 'application/json' }
      })
    }

    const { regulationApi } = await server.ssrLoadModule(
      '/src/extensions/regulation-library/regulation_api.js'
    )
    await regulationApi.createEnrichJobs({ kb_id: 'kb-1', file_ids: ['file-c', 'file-a', 'file-b'] })

    assert.equal(requests.length, 1)
    assert.equal(requests[0].url, '/api/regulation-library/jobs')
    assert.equal(requests[0].options.method, 'POST')
    const payload = JSON.parse(requests[0].options.body)
    assert.deepEqual(payload, { kb_id: 'kb-1', file_ids: ['file-c', 'file-a', 'file-b'] })
    assert.deepEqual(Object.keys(payload).sort(), ['file_ids', 'kb_id'])
    assert.ok(!('options' in payload))
  })
})

test('listEnrichJobs encodes query parameters', async () => {
  await withServer(async (server) => {
    setActivePinia(createPinia())
    const { useUserStore } = await server.ssrLoadModule('/src/stores/user.js')
    useUserStore().userRole = 'admin'
    useUserStore().token = 'admin-storage-token'
    const requests = []
    globalThis.fetch = async (url, options) => {
      requests.push({ url: String(url), options })
      return new Response(JSON.stringify({ items: [], total: 0 }), {
        headers: { 'content-type': 'application/json' }
      })
    }

    const { regulationApi } = await server.ssrLoadModule(
      '/src/extensions/regulation-library/regulation_api.js'
    )
    await regulationApi.listEnrichJobs({ kb_id: 'kb a/1', status: 'running', limit: 50 })

    assert.equal(requests.length, 1)
    assert.equal(requests[0].options.method, 'GET')
    const url = new URL(requests[0].url, 'http://pisuan.local')
    assert.equal(url.pathname, '/api/regulation-library/jobs')
    assert.equal(url.searchParams.get('kb_id'), 'kb a/1')
    assert.equal(url.searchParams.get('status'), 'running')
    assert.equal(url.searchParams.get('limit'), '50')
  })
})

test('cancelEnrichJob encodes the task ID', async () => {
  await withServer(async (server) => {
    setActivePinia(createPinia())
    const { useUserStore } = await server.ssrLoadModule('/src/stores/user.js')
    useUserStore().userRole = 'admin'
    useUserStore().token = 'admin-storage-token'
    const requests = []
    globalThis.fetch = async (url, options) => {
      requests.push({ url: String(url), options })
      return new Response(JSON.stringify({ id: 'task/a' }), {
        headers: { 'content-type': 'application/json' }
      })
    }

    const { regulationApi } = await server.ssrLoadModule(
      '/src/extensions/regulation-library/regulation_api.js'
    )
    await regulationApi.cancelEnrichJob('task/a')

    assert.equal(requests.length, 1)
    assert.equal(requests[0].url, '/api/regulation-library/jobs/task%2Fa/cancel')
    assert.equal(requests[0].options.method, 'POST')
  })
})
