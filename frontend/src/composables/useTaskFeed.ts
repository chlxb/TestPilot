import { onScopeDispose, ref, watch, type Ref } from 'vue'
import { taskError } from '../api/tasks.ts'
import type { TestTask } from '../types/task.ts'

export function useTaskFeed<T>(
  project: Ref<string | null>, selected: Ref<string | null>,
  list: (project: string) => Promise<TestTask[]>,
  detail: (project: string, id: string) => Promise<T>,
  shouldPoll: (items: TestTask[]) => boolean,
) {
  const records = ref<TestTask[]>([])
  const current = ref<T | null>(null) as Ref<T | null>
  const loading = ref(false)
  const error = ref('')
  const detailError = ref('')
  let generation = 0
  let timer: ReturnType<typeof setTimeout> | undefined

  function stop() {
    generation++
    clearTimeout(timer)
  }

  async function refresh() {
    clearTimeout(timer)
    const request = ++generation
    const pid = project.value, id = selected.value
    if (!pid) return
    loading.value = true
    error.value = ''
    detailError.value = ''
    try {
      const items = await list(pid)
      if (request !== generation) return
      records.value = items
      if (id) {
        try {
          const result = await detail(pid, id)
          if (request === generation) current.value = result
        } catch (cause) {
          if (request === generation) {
            detailError.value = taskError(cause, '详情查询失败，请重试')
            current.value = null
          }
        }
      } else current.value = null
    } catch (cause) {
      if (request === generation) error.value = taskError(cause, '查询失败，请重试')
    } finally {
      if (request === generation) {
        loading.value = false
        if (shouldPoll(records.value)) timer = setTimeout(refresh, 2000)
      }
    }
  }

  watch([project, selected], ([pid], [old]) => {
    stop()
    if (pid !== old) records.value = []
    current.value = null
    loading.value = false
    error.value = ''
    detailError.value = ''
    void refresh()
  }, { immediate: true, flush: 'sync' })
  onScopeDispose(stop)
  return { records, current, loading, error, detailError, refresh }
}
