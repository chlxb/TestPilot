import assert from 'node:assert/strict'
import { mkdtempSync, writeFileSync, unlinkSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { loadEnv } from 'vite'
import { devServer, publicConfig } from '../src/config/env.ts'

test('模式隔离和各层优先级', () => {
  const root = mkdtempSync(join(tmpdir(), 'tp-env-'))
  const files = ['.env', '.env.local', '.env.development', '.env.development.local']
  for (const file of [...files, '.env.production']) {
    writeFileSync(join(root, file), 'VITE_ORDER=' + file)
  }
  const read = (mode = 'development') => loadEnv(mode, root).VITE_ORDER
  process.env.VITE_ORDER = 'process'
  assert.equal(read(), 'process')
  delete process.env.VITE_ORDER
  assert.equal(read('production'), '.env.production')
  for (const file of files.reverse()) {
    assert.equal(read(), file)
    unlinkSync(join(root, file))
  }
  assert.equal(read(), undefined)
})

test('生产配置独立于代理，拒绝错误超时和端口', () => {
  const env = { VITE_APP_TITLE: 'TestPilot', VITE_API_BASE_URL: '/api' }
  assert.equal(publicConfig(env).timeout, 30000)
  for (const value of ['0', '-1', 'bad']) {
    assert.throws(() => publicConfig({ ...env, VITE_API_TIMEOUT: value }), /VITE_API_TIMEOUT/)
  }
  for (const port of ['0', '65536', 'bad']) {
    assert.throws(() => devServer({ VITE_DEV_PORT: port, VITE_PROXY_TARGET: 'http://localhost' }, '/api'), /VITE_DEV_PORT/)
  }
})
