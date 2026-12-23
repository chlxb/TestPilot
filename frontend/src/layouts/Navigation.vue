<script setup lang="ts">
import { config } from '../config'
import { pages } from '../router/navigation'

defineProps<{ compact?: boolean }>()
defineEmits<{ select: [] }>()
</script>

<template>
  <nav aria-label="主导航" :class="{ compact }">
    <div class="brand" :title="config.title">
      <svg viewBox="0 0 48 48" width="34" height="34" aria-hidden="true">
        <rect width="48" height="48" rx="14" fill="#2456d7"/>
        <path d="M8 22 39 9 27 39 22 27Z" fill="#fff"/>
        <path d="M22 27 39 9 18 25Z" fill="#72d7ff"/>
      </svg>
      <b v-if="!compact" :class="{ long: config.title.length > 12 }">{{ config.title }}</b>
    </div>
    <template v-for="(page,index) in pages" :key="page.name">
      <div v-if="index && page.group !== pages[index-1].group" class="section">
        <span v-if="!compact && page.group">{{ page.group }}</span>
      </div>
      <RouterLink :to="page.path" :aria-label="page.title" @click="$emit('select')">
        <el-icon><component :is="page.icon" /></el-icon>
        <span>{{ page.title }}</span>
      </RouterLink>
    </template>
  </nav>
</template>

<style scoped>
nav { display: flex; flex-direction: column; padding: 0 14px 24px; gap: 5px; }
.brand { display: flex; gap: 10px; align-items: center; height: 68px; margin: 0 7px 14px; font-size: 18px; }
.brand svg { flex-shrink: 0; }
b { white-space: nowrap; text-overflow: ellipsis; overflow: hidden; }
b.long { font-size: 15px; }
.section { border-top: 1px solid #edf0f6; margin: 12px 8px 6px; }
.section span { display: block; padding: 18px 6px 0; font-size: 12px; font-weight: 600; color: #687993; }
a { display: flex; align-items: center; padding: 0 14px; gap: 13px; min-height: 44px; border-radius: 9px; color: #455672; }
a:hover { background: #f5f7fc; }
a.router-link-active { background: #eaf1ff; color: #2055d5; font-weight: 600; }
i { font-size: 19px; }
.compact a { justify-content: center; }
.compact a span { display: none; }
.compact a:is(:hover,:focus-visible) span {
  display: block;
  position: fixed;
  left: 70px;
  color: white;
  padding: 6px 10px;
  border-radius: 6px;
  background: #1a2945;
}
</style>
