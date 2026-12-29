<script setup lang="ts">
import { useProject } from '../stores/project'
import RequirementWorkspace from '../components/RequirementWorkspace.vue'
import './requirements.css'
const projects=useProject()
</script>

<template>
  <section class="req">
    <div v-if="!projects.current" class="workflow-panel workflow-content">
      <h1>需求管理</h1>
      <p>请先在顶栏选择项目，或前往 <RouterLink to="/projects">项目管理</RouterLink> 创建项目。</p>
    </div>
    <RequirementWorkspace v-else :key="projects.current.id" :pid="projects.current.id" />
  </section>
</template>
