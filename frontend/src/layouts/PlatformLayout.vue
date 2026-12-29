<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { Expand, Fold } from '@element-plus/icons-vue'
import { useRoute } from 'vue-router'
import { pages } from '../router/navigation'
import { useLayout } from '../stores/layout'
import { useProject } from '../stores/project'
import { projectApi } from '../composables/useProjectApi'
import Navigation from './Navigation.vue'
import BackendStatus from '../components/BackendStatus.vue'

const layout = useLayout()
const projects = useProject()
onMounted(() => projects.restore(projectApi))
function chooseProject(event:Event) {
  const field=event.target as HTMLSelectElement
  if(projects.select(field.value || null)===false)field.value=projects.current?.id ?? ''
}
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
      <div class="project-selector">
        <label for="current-project">当前项目</label>
        <select id="current-project" :value="projects.current?.id ?? ''" @change="chooseProject">
          <option value="">{{ projects.loading ? '正在加载项目' : '未选择项目' }}</option>
          <option v-for="project in projects.readyProjects" :key="project.id" :value="project.id">{{ project.name }}（{{ project.code }}）</option>
        </select>
        <RouterLink v-if="!projects.readyProjects.length && !projects.error && !projects.loading" to="/projects">创建项目</RouterLink>
        <button v-if="projects.error" class="retry-projects" @click="projects.load(projectApi)">重查项目</button>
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
.project-selector { display: flex; align-items: center; gap: 8px; font-size: 13px; margin-left: auto; color: #536581; }
.project-selector select { border: 1px solid #dce3ef; border-radius: 7px; padding: 7px 9px; max-width: 220px; color: #405678; font: inherit; background: #fff; }
.project-selector a, .project-selector .retry-projects { color: #2456d7; font-size: 13px; white-space: nowrap; }
@media(max-width: 767px) { .project-selector { margin-left: 0; flex-wrap: wrap; } .project-selector select { max-width: 175px; } }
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
