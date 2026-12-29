import test from 'node:test'
import assert from 'node:assert/strict'
import { pages, shortcuts, resources } from '../src/router/navigation.ts'

test('十一个入口地址和名称唯一，快捷入口使用相同定义', () => {
  assert.equal(new Set(pages.map(p => p.path)).size, 11)
  assert.equal(new Set(pages.map(p => p.name)).size, 11)
  assert.equal(pages.length, 11)
  assert.deepEqual(shortcuts.map(p => p.path), [
    '/execution/acceptance', '/execution/explore', '/execution/regression',
  ])
  assert.deepEqual(resources.map(p => p.name), ['projects', 'test-configurations', 'requirements', 'cases', 'tasks', 'reports'])
  for (const p of pages) {
    assert.equal(p.group === '测试资产', p.path.startsWith('/assets/'))
    assert.equal(p.group === '测试执行', p.path.startsWith('/execution/'))
  }
})
