<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { Expand, Fold } from '@element-plus/icons-vue'
import { useRoute } from 'vue-router'
import { pages } from '../router/navigation'
import { useLayout } from '../stores/layout'
import Navigation from './Navigation.vue'
import BackendStatus from '../components/BackendStatus.vue'

const layout = useLayout()
const route = useRoute()
const current = computed(() => pages.find(page => page.name === route.name))
const drawer = ref<HTMLDialogElement>()
const screen = matchMedia('(max-width: 767px)')
const narrow = ref(screen.matches)
const label = computed(() => narrow.value ? '打开导航' : layout.collapsed ? '展开导航' : '折叠导航')

function resize() {
  drawer.value?.close()
  narrow.value = screen.matches
}
screen.addEventListener('change', resize)
onUnmounted(() => screen.removeEventListener('change', resize))
watch(() => route.path, () => drawer.value?.close())
</script>

<template>
  <aside v-if="!narrow" :class="{ collapsed: layout.collapsed }">
    <Navigation :compact="layout.collapsed" />
  </aside>
  <dialog v-else ref="drawer" aria-label="导航菜单" @click.self="drawer?.close()">
    <div>
      <button class="close" aria-label="关闭导航" @click="drawer?.close()">×</button>
      <Navigation @select="drawer?.close()" />
    </div>
  </dialog>
  <div class="body">
    <header>
      <button :aria-label="label" :title="label" @click="narrow ? drawer?.showModal() : layout.toggle()">
        <el-icon><component :is="narrow || layout.collapsed ? Expand : Fold" /></el-icon>
      </button>
      <div class="location">
        <span v-if="current?.group">{{ current.group }}　/　</span>{{ current?.title ?? '页面未找到' }}
      </div>
      <BackendStatus />
    </header>
    <main><RouterView /></main>
  </div>
</template>

<style>
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.5 system-ui, "Microsoft YaHei", sans-serif; color: #162743; background: #f5f7fb; }
a { text-decoration: none; color: inherit; }
button { background: transparent; border: 0; color: inherit; cursor: pointer; font: inherit; }
:focus-visible { outline: 3px solid #3971ef; outline-offset: 2px; }
aside, dialog { width: 240px; background: white; border: 0; color: inherit; padding: 0; }
aside { position: fixed; inset: 0 auto 0 0; overflow: auto; border-right: 1px solid #e5eaf2; z-index: 2; }
aside.collapsed { width: 78px; }
aside + .body { margin-left: 240px; }
aside.collapsed + .body { margin-left: 78px; }
dialog { margin: 0; height: 100dvh; max-height: 100dvh; }
dialog::backdrop { background: #10264b66; }
dialog .brand { padding-right: 26px; }
.close { position: absolute; right: 8px; top: 14px; font-size: 24px; width: 36px; }
header { display: flex; align-items: center; gap: 12px; min-height: 68px; padding: 0 28px; background: white; border-bottom: 1px solid #e5eaf2; }
header button { display: grid; place-items: center; min-width: 32px; height: 34px; color: #455b7e; font-size: 20px; }
header button:hover { background: #eff4ff; border-radius: 6px; }
.location { font-weight: 600; }
.location span { color: #697b94; font-weight: 400; }
main { max-width: 1350px; margin: auto; padding: clamp(20px,3vw,48px); }
h1 { margin: 0; font-size: 30px; }
.empty { background: white; padding: 90px 16px; text-align: center; border-radius: 16px; }
.empty h1 { font-size: 23px; margin-top: 16px; }
.empty p { color: #60718a; }
.empty a { display: inline-block; margin-top: 12px; color: #2358d9; }
@media(max-width: 767px) {
  header { gap: 6px; padding: 0 12px; min-height: 58px; flex-wrap: wrap; }
  .location span { display: none; }
  main { padding: 16px; }
  h1 { font-size: 24px; }
}
</style>
