import assert from 'node:assert/strict'
import test from 'node:test'
import { createClient } from '../src/api/client.ts'
import { checkHealth } from '../src/api/health.ts'

test('使用配置路径和超时，仅接受健康响应', async () => {
  const client = createClient({ baseUrl: '/custom', timeout: 500 })
  for (const [status, data, expected] of [
    [200, { status: 'ok' }, true], [201, { status: 'ok' }, false],
    [200, '<html/>', false], [200, null, false], [200, { status: 'error' }, false],
  ] as const) {
    let uri, timeout
    client.defaults.adapter = async config => {
      uri = client.getUri(config)
      timeout = config.timeout
      return { data, status, config, headers: {}, statusText: '' }
    }
    assert.equal(await checkHealth(client), expected)
    assert.equal(uri, '/custom/health')
    assert.equal(timeout, 500)
  }
  client.defaults.adapter = async () => { throw new Error('网络异常') }
  assert.equal(await checkHealth(client), false)
})
