<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useProject } from '../stores/project'
import { useConfiguration } from '../stores/configuration'
import { configurationApi } from '../composables/useConfigurationApi'
import { taskApi } from '../composables/useTaskApi'
import { createClient } from '../api/client'
import { createCaseApi } from '../api/cases'
import { config } from '../config'
import { taskError } from '../api/tasks'
import type { CandidateCase } from '../types/case'
import { groupCases, selectCases, regressionInput } from '../composables/regression'

const project = useProject()
const configs = useConfiguration()
const router = useRouter()
const api = createCaseApi(createClient(config))
const pid = computed(() => project.current?.id ?? null)
const records = ref<CandidateCase[]>([])
const selected = ref(new Map<string,number>())
const query = ref('')
const moduleFilter = ref('')
const types = ref<string[]>([])
const name = ref('')
const headed = ref(false)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const warning = ref('')
const all = computed(() => groupCases(records.value, '', [], ''))
const labels = computed(() => [...new Set(records.value.flatMap(c => c.official?.types ?? []))])
const groups = computed(() => groupCases(records.value, moduleFilter.value, types.value, query.value))
const matches = computed(() => groups.value.flatMap(g => g.rows))
const hidden = computed(() => selected.value.size - matches.value.filter(c => selected.value.has(c.case_id!)).length)
const excluded = computed(() => matches.value.filter(c => !c.executable).length)
const preview = computed(() => {
  const index = new Map(records.value.map(c => [c.case_id, c]))
  return Array.from(selected.value, ([id, version]) => {
    const item = index.get(id)
    const problem = !item ? '用例不可用' : item.case_version !== version ? '版本变化，请重新选择' :
      !item.executable ? item.unavailable_reason : ''
    return { id, title:item?.official?.title ?? id, problem }
  })
})
const ready = computed(() => configs.current && name.value.trim() && selected.value.size
  && !preview.value.some(r => r.problem) && !busy.value && !loading.value && !configs.loading)
let generation = 0
let request: {key:string,id:string} | null = null

async function refresh() {
  const projectId = pid.value
  const token = ++generation
  error.value = warning.value = ''
  loading.value = !!projectId
  if (!projectId) return
  try {
    const data = await api.list(projectId)
    if (token !== generation) return
    records.value = data.items
    warning.value = data.warning ?? ''
  } catch (cause) {
    if (token === generation) error.value = taskError(cause, '查询检查失败')
  } finally {
    if (token === generation) loading.value = false
  }
}

watch(pid, id => {
  records.value = []
  selected.value.clear()
  types.value = []
  query.value = moduleFilter.value = name.value = ''
  busy.value = headed.value = false
  request = null
  void configs.switchProject(configurationApi, id)
  void refresh()
}, {immediate:true,flush:'sync'})

async function submit() {
  const projectId = pid.value
  const configId = configs.current?.id
  if (!ready.value || !projectId || !configId) return
  const data = regressionInput(name.value, configId, headed.value, selected.value)
  const key = JSON.stringify([projectId,data])
  if (request?.key !== key) request = { key,id:crypto.randomUUID() }
  const token = generation
  busy.value = true
  error.value = ''
  try {
    const task = await taskApi.create(projectId, {...data, request_id:request.id})
    if (generation !== token) return
    request = null
    await router.push({name:'tasks', query:{task:task.id}})
  } catch (cause) {
    if (generation === token) error.value = taskError(cause,'提交失败，请核对清单')
  } finally {
    if (generation === token) busy.value = false
  }
}
</script>

<template>
  <section>
    <header class="workflow-heading">
      <div><h1>回归测试</h1><p>按模块和测试类型选择正式用例。</p></div>
      <RouterLink class="workflow-secondary" to="/assets/cases">用例管理</RouterLink>
    </header>
    <div v-if="!pid" class="workflow-panel workflow-empty">请先在顶栏选择项目 <RouterLink class="workflow-link" to="/projects">项目管理</RouterLink></div>
    <div v-else class="layout">
      <section class="workflow-panel">
        <fieldset :disabled="busy">
          <div class="workflow-toolbar">
            <input type="search" v-model="query" aria-label="搜索回归用例" placeholder="搜索用例、模块或操作" />
            <select v-model="moduleFilter" aria-label="功能模块">
              <option value="">全部模块</option><option v-for="g in all" :key="g.name">{{ g.name }}</option>
            </select>
            <button class="workflow-secondary" :disabled="loading" @click="refresh">刷新</button>
          </div>
          <div class="tags" aria-label="测试类型">
            <label v-for="t in labels" :key="t"><input type="checkbox" v-model="types" :value="t" /> {{ t }}</label>
            <button v-if="types.length" class="workflow-link" @click="types=[]">重置类型</button>
          </div>
          <div v-if="warning" class="workflow-error">{{ warning }}</div>
          <div class="workflow-toolbar">
            <button class="workflow-secondary" :disabled="!matches.length || excluded===matches.length"
              @click="selected=selectCases(selected,matches,true)">全选匹配的可执行项</button>
            <span>{{ matches.length }} 条匹配 · {{ excluded }} 条不可选</span>
          </div>
          <p v-if="loading" class="workflow-empty">加载中…</p>
          <p v-else-if="!matches.length" class="workflow-empty">{{ all.length ? '没有匹配项' : '暂无正式用例，请先通过评审' }}</p>
          <section v-for="group in groups" :key="group.name">
            <h2>{{ group.name }} · {{ group.rows.length }}</h2>
            <label class="row" v-for="item in group.rows" :key="item.case_id!">
              <input type="checkbox" :checked="selected.has(item.case_id!)" :disabled="!item.executable"
                @change="selected=selectCases(selected,[item],($event.target as HTMLInputElement).checked)" />
              <span><strong>{{ item.official!.title }}</strong>
                <small>{{ item.official!.types.join(' · ') }}</small>
                <small v-if="!item.executable" class="reason">{{ item.unavailable_reason }}</small>
              </span>
            </label>
          </section>
        </fieldset>
      </section>
      <form class="workflow-panel workflow-content" @submit.prevent="submit">
        <fieldset :disabled="busy">
          <div class="workflow-actions"><strong>已选 {{ selected.size }} 条</strong>
            <button class="workflow-link" type="button" @click="selected.clear()">清空</button></div>
          <small>其中 {{ hidden }} 条位于当前筛选范围外</small>
          <ol>
            <li v-for="row in preview" :key="row.id">{{ row.title }}
              <button type="button" class="workflow-link" @click="selected.delete(row.id)">移除</button>
              <small class="reason" v-if="row.problem">{{ row.problem }}</small></li>
          </ol>
          <p v-if="!selected.size">请先勾选可执行用例</p>
          <label>任务名称<input required v-model="name" placeholder="例如：发布前检查" /></label>
          <label>测试配置<select :value="configs.selectedId ?? ''" :disabled="configs.loading"
            @change="configs.select(configurationApi, ($event.target as HTMLSelectElement).value)">
            <option value="" disabled>请选择测试配置</option>
            <option v-for="cfg in configs.records" :key="cfg.id" :value="cfg.id">{{ cfg.name }}</option>
          </select></label>
          <p v-if="configs.error" role="alert">{{ configs.error }}</p>
          <RouterLink v-if="!configs.records.length" to="/test-configurations" class="workflow-link">创建测试配置</RouterLink>
          <small v-if="configs.current">{{ configs.current.url }} · {{ configs.current.browser_channel }} · {{ configs.current.auth_mode }}</small>
          <label>浏览器显示方式<select v-model="headed">
            <option :value="false">无界面运行（默认）</option><option :value="true">打开桌面浏览器</option>
          </select></label>
          <div v-if="error" role="alert" class="workflow-error">{{ error }}</div>
          <button class="workflow-primary" :disabled="!ready">{{ busy ? '正在提交…' : '确认启动回归' }}</button>
        </fieldset>
      </form>
    </div>
  </section>
</template>

<style src="./workflow.css" scoped></style>
<style scoped>
.layout { display:grid; grid-template-columns:minmax(0,1fr) minmax(300px,35%); gap:18px; align-items:start; }
fieldset { min-width:0; border:0; margin:0; padding:0; }
.workflow-toolbar,.tags,.row { display:flex; gap:12px; align-items:center; padding:14px 18px; flex-wrap:wrap; }
.tags { padding-block:0; }
.row { border-top:1px solid #edf1f7; cursor:pointer; flex-wrap:nowrap; overflow-wrap:anywhere; }
.row:hover { background:#f5f8ff; }
h2 { padding:12px 18px; background:#f4f7fc; color:#32486a; font-size:16px; margin:0; }
small { display:block; color:#60718d; margin:6px 0; }
.reason { color:#975215; }
form label { display:block; margin-top:14px; }
input:not([type=checkbox]),select { font:inherit; padding:10px; border:1px solid #dce3ef; border-radius:8px; max-width:100%; background:white; }
form select,form input { display:block; width:100%; margin:6px 0 12px; }
ol { padding-left:20px; overflow-wrap:anywhere; max-height:310px; overflow:auto; }
@media(max-width:950px) { .layout { grid-template-columns:1fr; } }
</style>
