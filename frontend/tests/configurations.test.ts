import test from 'node:test'
import assert from 'node:assert/strict'
import { createPinia } from 'pinia'
import { createClient } from '../src/api/client.ts'
import { createConfigurationApi, configurationErrorMessage } from '../src/api/configurations.ts'
import type { ConfigurationApi } from '../src/api/configurations.ts'
import type { TestConfiguration, ConfigurationFields, AuthStatus } from '../src/types/configuration.ts'
import { useConfiguration } from '../src/stores/configuration.ts'

const fields: ConfigurationFields = {
  name: '开发', url: 'https://example.test', browser_channel: 'default', auth_mode: 'storage_state', description: '',
}
const first: TestConfiguration = { ...fields, id: 'a', project_id: 'one', created_at: 'time', updated_at: 'time' }
const second: TestConfiguration = { ...first, id: 'b', project_id: 'two' }
const status: AuthStatus = { configuration_id: 'a', auth_mode: 'storage_state', auth_state: 'missing', asset_path: 'sample/a/state.json' }

test('测试配置客户端使用项目范围的五个 HTTP 接口', async () => {
  const client = createClient({ baseUrl: '/api', timeout: 500 })
  const api = createConfigurationApi(client)
  const calls: string[] = []
  client.defaults.adapter = async config => {
    calls.push(`${config.method} ${client.getUri(config)}`)
    return { data: config.url?.endsWith('auth-status') ? status : first, status: 200, config, headers: {}, statusText: '' }
  }
  await api.list('one')
  await api.get('one', 'a')
  await api.create('one', fields)
  await api.update('one', 'a', { name: '新名称' })
  assert.deepEqual(await api.authStatus('one', 'a'), status)
  assert.deepEqual(calls, [
    'get /api/projects/one/test-configurations', 'get /api/projects/one/test-configurations/a',
    'post /api/projects/one/test-configurations', 'patch /api/projects/one/test-configurations/a',
    'get /api/projects/one/test-configurations/a/auth-status',
  ])
  assert.match(configurationErrorMessage({ isAxiosError: true, response: { status: 422 } }), /目标 URL/)
  assert.equal(configurationErrorMessage({ isAxiosError: true, response: { status: 409, data: { detail: { message: '重名' } } } }), '重名')
})

test('配置选择按项目隔离并拒绝迟到的列表、详情及保存结果', async () => {
  const storage = new Map<string, string>()
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem: (key: string) => storage.delete(key),
  } })
  try {
    let data = [first, second]
    const api: ConfigurationApi = {
      list: async project => data.filter(record => record.project_id === project),
      get: async (project, id) => data.find(record => record.project_id === project && record.id === id)!,
      create: async project => { const item = { ...first, id: 'new', project_id: project }; data.push(item); return item },
      update: async () => first,
      authStatus: async (_, id) => ({ ...status, configuration_id: id }),
    }
    const store = useConfiguration(createPinia())
    await store.switchProject(api, 'one')
    assert.equal(store.current, null)
    await store.select(api, 'a')
    assert.equal(store.selectedId, 'a')
    await store.switchProject(api, 'two')
    assert.equal(store.current, null)
    await store.select(api, 'b')
    await store.switchProject(api, 'one')
    assert.equal(store.selectedId, 'a')
    await store.save(api, fields)
    assert.equal(store.selectedId, 'new')
    const refreshed = useConfiguration(createPinia())
    await refreshed.switchProject(api, 'one')
    assert.equal(refreshed.selectedId, 'new')
    data = [first, second]
    await refreshed.load(api)
    assert.equal(refreshed.current, null)

    let resolveList!: (value: TestConfiguration[]) => void
    const old = store.switchProject({ ...api, list: () => new Promise(resolve => { resolveList = resolve }) }, 'one')
    await store.switchProject(api, 'two')
    resolveList([first])
    await old
    assert.deepEqual(store.records, [second])
    assert.equal(store.selectedId, 'b')

    let resolveDetail!: (value: TestConfiguration) => void
    const oldDetail = store.select({ ...api, get: () => new Promise(resolve => { resolveDetail = resolve }) }, 'b')
    await store.switchProject(api, 'one')
    resolveDetail(second)
    await oldDetail
    assert.deepEqual(store.records, [first])
    let resolveSave!: (value: TestConfiguration) => void
    const oldSave = store.save({ ...api, create: () => new Promise(resolve => { resolveSave = resolve }) }, fields)
    await store.switchProject(api, 'two')
    resolveSave(first)
    assert.equal(await oldSave, false)
    assert.deepEqual(store.records, [second])
  } finally {
    if (descriptor) Object.defineProperty(globalThis, 'localStorage', descriptor)
    else Reflect.deleteProperty(globalThis, 'localStorage')
  }
})
