<script setup lang="ts">
import { useHealth } from '../composables/useHealth'
const { state, refresh } = useHealth()
const labels = { checking: '正在检查后端', online: '后端已连接', offline: '后端连接不可用' }
</script>

<template>
  <div class="health" :class="state" role="status">
    {{ labels[state] }}
    <button v-if="state === 'offline'" @click="refresh">重试</button>
  </div>
</template>

<style scoped>
.health { margin-left: auto; display: flex; align-items: center; gap: 9px; color: #536581; font-size: 13px; }
.health::before { content: ''; width: 7px; height: 7px; border-radius: 50%; background: #8496b1; }
.online::before { background: #13a67e; box-shadow: 0 0 0 4px #e1f8f1; }
.offline::before { background: #df8d19; }
.health button { color: #2055d5; font-size: 13px; }
</style>
