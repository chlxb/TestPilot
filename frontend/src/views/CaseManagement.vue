<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useProject } from '../stores/project'
import { createClient } from '../api/client'
import { createCaseApi } from '../api/cases'
import { projectErrorMessage } from '../api/projects'
import { config } from '../config'
import CaseReview from '../components/CaseReview.vue'
import { reviewStates } from '../types/case'
import type { CandidateCase } from '../types/case'

import { useRoute } from 'vue-router'
const route = useRoute()
const api = createCaseApi(createClient(config))
const projects = useProject()
const project = computed(() => projects.current?.id)
const items = ref<CandidateCase[]>([])
const invalid = ref(0)
const query = ref('')
const loading = ref(false)
const error = ref('')
const category = { interaction: '交互检查', navigation: '页面巡检', finding: '异常复核' }
const group = ref('')
const type = ref('')
const status = ref('')
const warning = ref('')
const modules = computed(() => [...new Set(items.value.map(item => item.module))].sort())
const labels = computed(() => [...new Set(items.value.flatMap(item => item.types))].sort())
const visible = computed(() => items.value.filter(item =>
  (!route.query.scenario || item.sources.some(s=>s.task_id===route.query.task && s.original.scenario_key==='goal.'+route.query.scenario)) &&
  (!group.value || group.value === item.module)
  && (!type.value || item.types.includes(type.value))
  && (!status.value || (status.value === 'formal' ? !!item.case_id : item.state === status.value))
  && [item.title, item.task_name, item.path, item.steps, item.expected, item.module, ...item.types]
    .some(text => text.toLowerCase().includes(query.value.trim().toLowerCase()))))
const grouped = computed(() => modules.value.map(name =>
  ({ name, cases:visible.value.filter(item => item.module === name) })).filter(row => row.cases.length))
let generation = 0

async function refresh() {
  const id = project.value
  const request = ++generation
  error.value = ''
  loading.value = Boolean(id)
  if (!id) return
  try {
    const data = await api.list(id)
    if (generation !== request) return
    warning.value = data.warning ?? ''
    items.value = data.items
    invalid.value = data.invalid_files
  } catch (cause) {
    if (generation === request) error.value = projectErrorMessage(cause, '用例查询失败，请重试')
  } finally {
    if (generation === request) loading.value = false
  }
}

watch(project, () => {
  items.value = []
  invalid.value = 0
  query.value = group.value = type.value = status.value = warning.value = ''
  void refresh()
}, { immediate: true, flush: 'sync' })
</script>

<template>
  <section>
    <div class="workflow-heading"><div><h1>用例管理</h1><p>按模块评审探索发现，关联已验证的回归检查。</p></div>
      <RouterLink v-if="project" class="workflow-primary" to="/execution/explore">探索测试</RouterLink>
    </div>
    <div v-if="!project" class="workflow-panel workflow-empty">请先选择测试项目 <RouterLink class="workflow-link" to="/projects">项目管理</RouterLink></div>
    <section v-else class="workflow-panel" aria-label="探索候选用例">
      <div class="workflow-toolbar">
        <input v-model="query" aria-label="搜索用例" type="search" placeholder="搜索用例、路由或任务" />
        <select v-model="group" aria-label="筛选模块"><option value="">所有模块</option>
          <option v-for="name in modules" :key="name">{{ name }}</option>
        </select>
        <select v-model="type" aria-label="筛选类型"><option value="">全部类型</option>
          <option v-for="name in labels" :key="name">{{ name }}</option>
        </select>
        <select v-model="status" aria-label="评审状态"><option value="">全部状态</option>
          <option value="formal">正式用例</option>
          <option v-for="(label,key) in reviewStates" :key="key" :value="key">{{ label }}</option>
        </select>
        <span>{{ visible.length }} 条用例</span>
        <button class="workflow-secondary" :disabled="loading" @click="refresh">刷新</button>
      </div>
      <div v-if="error" role="alert" class="workflow-error">{{ error }}</div>
      <div v-if="warning" role="alert" class="workflow-error">{{ warning }}</div>
      <p v-if="route.query.scenario">当前查看指定来源场景 · <RouterLink class="workflow-link" to="/assets/cases">显示全部用例</RouterLink></p>
      <div v-if="invalid" role="alert" class="workflow-error">{{ invalid }} 份用例文件无法校验，请检查项目资产。</div>
      <p v-if="loading" class="workflow-empty">正在加载用例…</p>
      <p v-else-if="!visible.length && !error" class="workflow-empty">{{ query.trim() ? '没有匹配的用例' : '暂无探索候选用例' }}</p>
      <section v-for="block in grouped" :key="block.name">
        <h2>{{ block.name }} · {{ block.cases.length }}</h2>
        <details v-for="item in block.cases" :key="[item.id,item.version,item.case_version,item.executable].join('/')">
          <summary><strong>{{ item.title }}</strong>
            <span>{{ item.types.join(' · ') || category[item.kind] }}</span>
            <span>{{ reviewStates[item.state] }}</span>
            <span v-if="item.case_id" class="state">{{ item.executable ? '可执行' : '待关联' }}</span>
            <span :class="item.outcome">{{ item.outcome === 'matched' ? '观察符合预期' : '待核实异常' }}</span>
          </summary>
          <div class="workflow-content">
            <dl><dt>页面</dt><dd>{{ item.path }}</dd><dt>实际观察</dt><dd>{{ item.observed }}</dd>
              <dt>观察次数</dt><dd>{{ item.observations }}</dd>
              <dt v-if="item.official && item.state !== 'approved'">当前生效预期</dt>
              <dd v-if="item.official && item.state !== 'approved'">{{ item.official.expected }}</dd>
            </dl>
            <CaseReview v-if="project" :item="item" :cases="items" :project="project" @saved="refresh" />
          </div>
        </details>
      </section>
    </section>
  </section>
</template>
<style src="./workflow.css" scoped></style>
<style scoped>
.workflow-toolbar { flex-wrap:wrap; justify-content:flex-start; }
select { padding:10px 12px; border:1px solid #dce3ef; border-radius:8px; background:white; max-width:100%; }
h2 { font-size:16px; padding:12px 20px; background:#f3f6fc; margin:0; color:#334c77; }
input { width:min(380px,100%); min-width:0; border:1px solid #dce3ef; border-radius:8px; padding:10px 12px; font:inherit; }
details { border-top:1px solid #edf0f6; }
summary { cursor:pointer; padding:16px 20px; overflow-wrap:anywhere; }
summary:hover, details[open] { background:#f5f8ff; }
summary span { display:inline-block; font-size:13px; margin-left:12px; color:#687993; }
summary .matched { color:#08795f; }
summary .mismatch { color:#9c5b0d; }
dd { white-space:pre-wrap; }
</style>
