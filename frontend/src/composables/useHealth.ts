import { onMounted, ref } from 'vue'
import { createClient } from '../api/client'
import { checkHealth } from '../api/health'
import { config } from '../config'

const client = createClient(config)

export function useHealth() {
  const state = ref<'checking' | 'online' | 'offline'>('checking')
  let pending = false
  async function refresh() {
    if (pending) return
    pending = true
    state.value = 'checking'
    state.value = await checkHealth(client) ? 'online' : 'offline'
    pending = false
  }
  onMounted(refresh)
  return { state, refresh }
}
