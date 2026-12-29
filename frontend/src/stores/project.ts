import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { projectErrorMessage } from '../api/projects.ts'
import type { ProjectApi } from '../api/projects.ts'
import type { Project } from '../types/project.ts'

const STORAGE_KEY = 'testpilot.currentProjectId'

export const useProject = defineStore('project', () => {
  const projects = ref<Project[]>([])
  const selectedId = ref<string | null>(null)
  const loading = ref(false)
  const error = ref('')
  const loaded = ref(false)
  let restored = false
  let generation = 0
  const readyProjects = computed(() => projects.value.filter(p => p.state === 'ready'))
  const current = computed(() => readyProjects.value.find(p => p.id === selectedId.value) ?? null)

  function persist() {
    if (typeof localStorage === 'undefined') return
    try {
      if (selectedId.value) localStorage.setItem(STORAGE_KEY, selectedId.value)
      else localStorage.removeItem(STORAGE_KEY)
    } catch { /* Browser storage can be unavailable. */ }
  }

  let canSwitch: (()=>boolean)|undefined
  function guardSelection(check:()=>boolean) {
    canSwitch=check
    return ()=>{ if (canSwitch===check) canSwitch=undefined }
  }
  function select(id: string | null) {
    if (id !== null && !readyProjects.value.some(p => p.id === id)) return
    if (id !== selectedId.value && canSwitch && !canSwitch()) return false
    selectedId.value = id
    persist()
    return true
  }

  async function load(api: ProjectApi) {
    const request = ++generation
    loading.value = true
    error.value = ''
    try {
      const records = await api.list()
      if (request !== generation) return
      projects.value = records
      loaded.value = true
      if (selectedId.value && !current.value) select(null)
    } catch (cause) {
      if (request === generation) error.value = projectErrorMessage(cause, '项目列表查询失败，请重试')
    } finally {
      if (request === generation) loading.value = false
    }
  }

  async function restore(api: ProjectApi) {
    if (!restored) {
      restored = true
      if (typeof localStorage !== 'undefined') {
        try { selectedId.value = localStorage.getItem(STORAGE_KEY) } catch { /* optional persistence */ }
      }
    }
    if (!loading.value) await load(api)
  }

  function record(project: Project) {
    const index = projects.value.findIndex(p => p.id === project.id)
    if (index === -1) projects.value.push(project)
    else projects.value[index] = project
  }

  return { guardSelection, projects, selectedId, readyProjects, current, loading, error, loaded, load, restore, select, record }
})
