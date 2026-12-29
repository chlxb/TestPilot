<script setup lang="ts">
import { computed } from 'vue'
import type { TestTask } from '../types/task'

const props = defineProps<{task:TestTask}>()
const phase = computed(() => {
  const observation = props.task.goal?.live?.observation
  if (!observation) return '正在启动测试会话'
  if (observation.blocked) return '当前操作受阻，Agent 正在核对前提'
  if (observation.path) return 'Agent 正在分析页面'
  return 'Agent 正在核对场景与证据'
})
</script>
<template>
  <section v-if="task.goal" class="progress">
    <h3>本次探索目标</h3>
    <p>{{ task.goal.objective }}</p>
    <p v-if="task.goal.expected">预期 · {{task.goal.expected}}</p>
    <p v-if="task.goal.constraints">约束 · {{task.goal.constraints}}</p>
    <p v-if="task.state==='awaiting_claim'">旧版目标需重新核对入口和权限。点击「确认并启动」创建新任务，或取消本条记录。</p>
    <p v-else-if="task.state==='queued'">已排队，轮到本次任务时后台将自动启动探索。</p>
    <p v-else-if="task.state==='running'" role="status">
      {{phase}} · 已核对 {{ task.goal.plan.filter(s=>s.outcome).length }} 项，已规划 {{task.goal.plan.length}} 项
    </p>
    <p>已执行 {{task.goal.progress}} 步 · 浏览器操作 {{ task.goal.used ?? task.goal.live?.used ?? 0 }} 次 ·
      已用 {{Math.round(task.goal.elapsed ?? task.goal.live?.elapsed ?? 0)}} 秒</p>
    <p v-if="task.goal.live?.observation?.path">最近访问 {{ task.goal.live.observation.path }}</p>
    <p v-if="task.goal.live?.observation?.blocked">上一步受阻 · {{task.goal.live.observation.blocked}}</p>
    <ol><li v-for="s in task.goal.plan" :key="s.id">{{s.title}} · {{s.reason || s.steps || '等待核对'}}</li></ol>
  </section>
</template>
<style src="../views/workflow.css" scoped></style>
<style scoped>
.progress{padding:16px;margin-bottom:18px;background:#f4f7fd;border-radius:10px;overflow-wrap:anywhere}
p{margin:10px 0;white-space:pre-wrap}
</style>
