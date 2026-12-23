import test from 'node:test'
import assert from 'node:assert/strict'
import { createPinia } from 'pinia'
import { createClient } from '../src/api/client.ts'
import { createProjectApi, projectErrorMessage } from '../src/api/projects.ts'
import type { ProjectApi } from '../src/api/projects.ts'
import type { Project } from '../src/types/project.ts'
import { useProject } from '../src/stores/project.ts'

const first: Project = { id: 'one', code: 'ifec', name: 'IFEC 平台', description: '',
  created_at: '2026-12-23T00:00:00Z', updated_at: '2026-12-23T00:00:00Z', asset_path: 'ifec', state: 'ready' }
const second: Project = { ...first, id: 'two', code: 'other', name: '第二项目', asset_path: 'other' }
const pending: Project = { ...first, id: 'pending', code: 'pending', asset_path: 'pending', state: 'provisioning' }

test('项目 API 使用相同 HTTP 基地址，正确传递查询和数据', async () => {
  const client = createClient({ baseUrl: '/api', timeout: 500 })
  const api = createProjectApi(client)
  const calls: { method?: string; uri: string; data: unknown }[] = []
  client.defaults.adapter = async config => {
    calls.push({ method: config.method, uri: client.getUri(config), data: config.data })
    return { data: config.method === 'get' && config.url === '/projects' ? [first] : first,
      status: 200, config, headers: {}, statusText: '' }
  }
  assert.deepEqual(await api.list('中文 & ifec'), [first])
  assert.equal(new URL(calls[0].uri, 'http://localhost').searchParams.get('q'), '中文 & ifec')
  assert.equal((await api.get('one')).id, 'one')
  await api.create({ name: first.name, code: first.code, description: '' })
  await api.update('one', { name: '修改', description: '更新' })
  assert.deepEqual(calls.slice(1).map(c => [c.method, c.uri]), [['get', '/api/projects/one'], ['post', '/api/projects'], ['patch', '/api/projects/one']])
  assert.deepEqual(JSON.parse(String(calls[2].data)), { name: first.name, code: 'ifec', description: '' })
  assert.deepEqual(JSON.parse(String(calls[3].data)), { name: '修改', description: '更新' })
  assert.equal(projectErrorMessage({ isAxiosError: true, response: { status: 409, data: { detail: { message: '项目已存在' } } } }), '项目已存在')
  assert.match(projectErrorMessage({ isAxiosError: true }), /无法连接/)
})

test('当前项目选择跨页面共享，刷新验证存储的 ID，错误时保留选择', async () => {
  const data = new Map<string, string>()
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => data.set(key, value),
    removeItem: (key: string) => data.delete(key),
  } })
  try {
    let records = [first, second, pending]
    let unavailable = false
    const api: ProjectApi = {
      list: async () => { if (unavailable) throw new Error('offline'); return records },
      get: async () => first, create: async () => first, update: async () => first,
    }
    const pinia = createPinia()
    const store = useProject(pinia)
    await store.restore(api)
    assert.equal(store.readyProjects.length, 2)
    store.select('pending')
    assert.equal(store.current?.id ?? null, null)
    store.record(first)
    store.select('one')
    assert.equal(useProject(pinia).current?.id, 'one')
    store.select('two')
    assert.equal(store.current?.id, 'two')
    const refreshed = useProject(createPinia())
    unavailable = true
    await refreshed.restore(api)
    assert.equal(refreshed.selectedId, 'two')
    assert.equal(refreshed.current?.id ?? null, null)
    assert.ok(refreshed.error)
    unavailable = false
    await refreshed.load(api)
    assert.equal(refreshed.current?.id, 'two')
    records = [first, { ...second, name: '更名项目' }]
    await refreshed.load(api)
    assert.equal(refreshed.current?.name, '更名项目')
    records = [first]
    await refreshed.load(api)
    assert.equal(refreshed.selectedId, null)
  } finally {
    if (descriptor) Object.defineProperty(globalThis, 'localStorage', descriptor)
    else Reflect.deleteProperty(globalThis, 'localStorage')
  }
})
