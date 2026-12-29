<script setup lang="ts">
import { ref, watch, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useProject } from '../stores/project'
import { useConfiguration } from '../stores/configuration'
import { configurationApi } from '../composables/useConfigurationApi'
import { taskApi } from '../composables/useTaskApi'
import { taskError } from '../api/tasks'
const projects = useProject()
const configs = useConfiguration()
const router = useRouter()
import ExplorationGoal from '../components/ExplorationGoal.vue'
import type { GoalInput } from '../types/task'
const guided = ref(true)
function fresh(url:string):GoalInput {
  return {url,objective:'',expected:'',constraints:'',standards:[],anonymous:false,identity:'',
    auth_actions:[],grant:null}
}
const goal=ref(fresh(''))
const name = ref('')
const limit = ref(1)
const headed = ref(false)
const error = ref('')
const submitting = ref(false)
const projectId = computed(() => projects.current?.id ?? null)
let scope = 0
let request: { key: string; id: string } | null = null
watch(projectId, id => {
  guided.value=true
  goal.value=fresh('')
  scope++
  request = null
  name.value = ''
  limit.value = 1
  headed.value = false
  error.value = ''
  submitting.value = false
  void configs.switchProject(configurationApi, id)
}, { immediate: true, flush: 'sync' })

watch(()=>configs.current, cfg=>{
  goal.value = fresh(cfg?.url ?? '')
},{immediate:true})

async function submit() {
  const pid = projectId.value, configuration = configs.current
  if (!pid || !configuration || submitting.value) return
  if (guided.value) {
    const input = goal.value
    try {
      const start = new URL(input.url)
      if (start.origin!==new URL(configuration.url).origin || start.username || start.password) throw Error()
    } catch {error.value='请填写与测试配置同源且不含账号密码的起始地址';return}
    if(!input.objective.trim()) {error.value='请填写本次探索目标';return}
  } else if (!name.value.trim() || !Number.isInteger(limit.value) || limit.value < 1 || limit.value > 30) {
    error.value = '请填写任务名称和 1 至 30 的整数页数'
    return
  }
  const base = {
    name: guided.value ? '目标探索' : name.value.trim(),
    configuration_id: configuration.id,
    headed: headed.value,
  }
  const data = guided.value ? {...base, mode:'goal_explore' as const, goal:{...goal.value}}
                            : {...base, mode:'explore' as const, page_limit:limit.value}
  const key = JSON.stringify([pid, data])
  if (request?.key !== key) request = { key, id: crypto.randomUUID() }
  const generation = scope
  submitting.value = true
  error.value = ''
  try {
    const task = await taskApi.create(pid, { ...data, request_id: request.id })
    if (generation !== scope) return
    request = null
    await router.push({ name: 'tasks', query: { task: task.id } })
  } catch (cause) {
    if (generation === scope) error.value = taskError(cause)
  } finally {
    if (generation === scope) submitting.value = false
  }
}
</script>

<template>
  <section>
    <div class="workflow-heading"><div><h1>探索测试</h1><p>从起始网址验证业务目标，或按页数快速巡检。</p></div>
      <RouterLink class="workflow-secondary" to="/tasks">查看测试任务</RouterLink></div>
    <div v-if="!projects.current" class="workflow-panel workflow-empty"><strong>请先选择测试项目</strong><p>在顶栏选择已就绪项目。</p><RouterLink class="workflow-primary" to="/projects">项目管理</RouterLink></div>
    <div v-else class="workflow-panel workflow-content">
      <form class="workflow-form" @submit.prevent="submit">
        <h2>新建探索任务</h2>
        <div class="modes" aria-label="探索方式" role="group">
          <button type="button" :aria-pressed="guided" :disabled="submitting" @click="guided=true">按目标探索</button>
          <button type="button" :aria-pressed="!guided" :disabled="submitting" @click="guided=false">快速巡检</button>
        </div>
        <label>当前项目<input :value="projects.current.name" readonly /></label>
        <div v-if="configs.error" class="workflow-error" role="alert">{{ configs.error }} <button type="button" @click="configs.load(configurationApi)">重试</button></div>
        <label>测试配置
          <select :value="configs.selectedId ?? ''" :disabled="submitting || configs.loading" @change="configs.select(configurationApi, ($event.target as HTMLSelectElement).value)">
            <option value="" disabled>请选择测试配置</option>
            <option v-for="item in configs.records" :key="item.id" :value="item.id">{{ item.name }}</option>
          </select>
        </label>
        <RouterLink v-if="!configs.records.length" class="workflow-link" to="/test-configurations">创建测试配置</RouterLink>
        <dl v-if="configs.current"><dt>目标 URL</dt><dd>{{ configs.current.url }}</dd><dt>浏览器</dt><dd>{{ configs.current.browser_channel }}</dd>
          <dt>认证方式</dt><dd>{{ configs.current.auth_mode === 'anonymous' ? '匿名访问' : '使用登录态' }}</dd></dl>
        <label v-if="!guided">任务名称<input v-model="name" :disabled="submitting" required placeholder="例如：首页巡检" /></label>
        <label>浏览器显示方式
          <select v-model="headed" :disabled="submitting">
            <option :value="false">无界面运行（默认）</option>
            <option :value="true">打开桌面浏览器</option>
          </select>
        </label>
        <p v-if="headed">浏览器会在测试引擎所在电脑的桌面打开，任务结束后自动关闭。</p>
        <fieldset v-if="guided && configs.current && projectId" :disabled="submitting">
          <ExplorationGoal :key="projectId" v-model="goal" :project="projectId" :url="configs.current.url"
            :stored="configs.current.auth_mode!=='anonymous'" />
        </fieldset>
        <template v-if="!guided">
        <label>探索页数<input v-model.number="limit" :disabled="submitting" type="number" min="1" max="30" step="1" required /></label>
        <p>请在已授权的测试站点执行。默认探索入口一页。</p>
        </template>
        <div v-if="error" role="alert" class="workflow-error">{{ error }}</div>
        <button class="workflow-primary" :disabled="!configs.current || submitting">{{ submitting ? '提交中…' : guided ? '启动探索' : '启动快速巡检' }}</button>
      </form>
    </div>
  </section>
</template>
<style scoped>
fieldset{min-width:0;border:0;padding:0;margin:0}
.modes{display:flex;padding:4px;border-radius:10px;background:#eff3fa;gap:4px;margin:12px 0}
.modes button{flex:1;border:0;padding:11px;border-radius:7px;color:#435375;background:transparent;cursor:pointer}
.modes [aria-pressed=true]{color:#2456d7;background:white;box-shadow:0 2px 5px #24468d1a;font-weight:600}
</style>
<style src="./workflow.css" scoped></style>
