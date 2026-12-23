<script setup lang="ts">
import { Warning } from '@element-plus/icons-vue'
import type { Page } from '../router/navigation'
defineProps<{ page?: Page }>()
</script>

<template>
  <section class="empty">
    <el-icon :size="42" color="#3265df"><component :is="page?.icon ?? Warning" /></el-icon>
    <h1>{{ page?.title ?? '未找到该页面' }}</h1>
    <p>{{ page ? page.description + '此功能暂未开放。' : '请检查地址，或从左侧导航选择模块。' }}</p>
    <RouterLink to="/dashboard">返回工作台</RouterLink>
  </section>
</template>
