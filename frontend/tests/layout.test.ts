import assert from 'node:assert/strict'
import test from 'node:test'
import { createPinia } from 'pinia'
import { useLayout } from '../src/stores/layout.ts'

test('同一应用共享导航状态，新应用默认展开', () => {
  const pinia = createPinia()
  const layout = useLayout(pinia)
  layout.toggle()
  assert.equal(useLayout(pinia).collapsed, true)
  assert.equal(useLayout(createPinia()).collapsed, false)
  layout.toggle()
  assert.equal(layout.collapsed, false)
})
