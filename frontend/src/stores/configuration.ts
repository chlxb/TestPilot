import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { configurationErrorMessage } from '../api/configurations.ts'
import type { ConfigurationApi } from '../api/configurations.ts'
import type { AuthStatus, ConfigurationFields, TestConfiguration } from '../types/configuration.ts'

const key = (project: string) => `testpilot.configuration.${project}`

function remember(project: string, id: string | null) {
  try {
    if (id) localStorage.setItem(key(project), id)
    else localStorage.removeItem(key(project))
  } catch { /* Storage can be unavailable. */ }
}

function recall(project: string): string | null {
  try { return localStorage.getItem(key(project)) } catch { return null }
}

export const useConfiguration = defineStore('configuration', () => {
  const projectId = ref<string | null>(null)
  const records = ref<TestConfiguration[]>([])
  const selectedId = ref<string | null>(null)
  const current = computed(() => records.value.find(item => item.id === selectedId.value) ?? null)
  const loading = ref(false)
  const error = ref('')
  const detailLoading = ref(false)
  const detailError = ref('')
  const authLoading = ref(false)
  const authError = ref('')
  const authStatus = ref<AuthStatus | null>(null)
  let scope = 0
  let listRequest = 0
  let selection = 0
  let authRequest = 0

  function resetAuth() {
    authRequest++
    authStatus.value = null
    authError.value = ''
    authLoading.value = false
  }

  function clearSelection() {
    selection++
    selectedId.value = null
    detailLoading.value = false
    detailError.value = ''
    resetAuth()
  }

  async function refreshAuth(api: ConfigurationApi) {
    const project = projectId.value, id = selectedId.value
    if (!project || !id) return
    const request = ++authRequest
    authLoading.value = true
    authError.value = ''
    authStatus.value = null
    try {
      const result = await api.authStatus(project, id)
      if (request === authRequest) authStatus.value = result
    } catch (cause) {
      if (request === authRequest) authError.value = configurationErrorMessage(cause, '登录态状态查询失败')
    } finally {
      if (request === authRequest) authLoading.value = false
    }
  }

  async function select(api: ConfigurationApi, id: string) {
    const project = projectId.value
    if (!project || !records.value.some(item => item.id === id)) return
    const request = ++selection
    selectedId.value = id
    remember(project, id)
    resetAuth()
    detailLoading.value = true
    detailError.value = ''
    try {
      const item = await api.get(project, id)
      if (request !== selection) return
      records.value = records.value.map(record => record.id === id ? item : record)
      void refreshAuth(api)
    } catch (cause) {
      if (request === selection) detailError.value = configurationErrorMessage(cause, '配置详情查询失败')
    } finally {
      if (request === selection) detailLoading.value = false
    }
  }

  async function load(api: ConfigurationApi) {
    const project = projectId.value
    if (!project) return
    const request = ++listRequest
    loading.value = true
    error.value = ''
    try {
      const items = await api.list(project)
      if (request !== listRequest) return
      records.value = items
      const selected = selectedId.value ?? recall(project)
      if (selected && items.some(item => item.id === selected)) await select(api, selected)
      else {
        clearSelection()
        remember(project, null)
      }
    } catch (cause) {
      if (request === listRequest) error.value = configurationErrorMessage(cause, '测试配置查询失败')
    } finally {
      if (request === listRequest) loading.value = false
    }
  }

  async function switchProject(api: ConfigurationApi, project: string | null) {
    scope++
    listRequest++
    projectId.value = project
    records.value = []
    loading.value = false
    error.value = ''
    clearSelection()
    if (project) await load(api)
  }

  async function save(api: ConfigurationApi, data: ConfigurationFields, id?: string) {
    const project = projectId.value
    if (!project) return false
    const generation = scope
    const item = id ? await api.update(project, id, data) : await api.create(project, data)
    if (generation !== scope) {
      if (project === projectId.value) await load(api)
      return false
    }
    // Invalidate any list response captured before the write.
    listRequest++
    loading.value = false
    const index = records.value.findIndex(record => record.id === item.id)
    if (index < 0) records.value.push(item)
    else records.value[index] = item
    void select(api, item.id)
    return true
  }

  return { projectId, records, selectedId, current, loading, error, detailLoading, detailError,
    authLoading, authError, authStatus, switchProject, load, select, save, refreshAuth }
})
