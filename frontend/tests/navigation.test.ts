import test from 'node:test'
import assert from 'node:assert/strict'
import { pages, shortcuts, resources } from '../src/router/navigation.ts'

test('十个入口地址和名称唯一，快捷入口使用相同定义', () => {
  assert.equal(new Set(pages.map(p => p.path)).size, 10)
  assert.equal(new Set(pages.map(p => p.name)).size, 10)
  assert.equal(pages.length, 10)
  assert.deepEqual(shortcuts.map(p => p.path), [
    '/execution/acceptance', '/execution/explore', '/execution/regression',
  ])
  assert.deepEqual(resources.map(p => p.name), ['projects', 'requirements', 'cases', 'tasks', 'reports'])
  for (const p of pages) {
    assert.equal(p.group === '测试资产', p.path.startsWith('/assets/'))
    assert.equal(p.group === '测试执行', p.path.startsWith('/execution/'))
  }
})
