<script setup lang="ts">
import { computed, watch, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useProject } from '../stores/project'
import { taskApi } from '../composables/useTaskApi'
import { useTaskFeed } from '../composables/useTaskFeed'
import { resultLabels, stateLabels, outcomeLabels, type TestReport } from '../types/task'

import GoalReport from '../components/GoalReport.vue'
const route = useRoute()
const router = useRouter()
const projects = useProject()
const project = computed(() => projects.current?.id ?? null)
const selected = computed(() => typeof route.query.task === 'string' ? route.query.task : null)
const { records, current, loading, error, detailError, refresh } = useTaskFeed(project, selected, taskApi.reports, taskApi.report, () => false)
watch(project, (now, previous) => { if (previous && now !== previous) void router.replace({ name: "reports" }) })
function show(id:string) { return router.push({ name:'reports', query:{task:id} }) }
function artifact(id: string) { return current.value ? taskApi.artifactUrl(current.value.task.project_id, current.value.task.id, id) : '' }
const source = ref<TestReport | null>(null)
const comparisonError = ref('')
let generation = 0
watch([project,selected,current], async () => {
  const ticket = ++generation
  source.value = null
  comparisonError.value = ''
  const task = current.value?.task
  if (!task?.rerun_of || task.mode !== 'regression' || task.project_id !== project.value) return
  try {
    const report = await taskApi.report(task.project_id,task.rerun_of)
    if (ticket === generation) source.value = report
  } catch {
    if (ticket === generation) comparisonError.value = '来源报告不可用，可从任务查看原清单'
  }
})
const comparison = computed(() => new Map(source.value?.task.cases?.map(c => [c.case_id, {
  ...c, outcome:source.value?.results?.find(item => item.case_id === c.case_id)?.outcome,
}])))
const rows = computed(() => current.value?.task.cases?.map(item => ({
  ...item, check:current.value?.results?.find(r => r.case_id === item.case_id), prior:comparison.value.get(item.case_id),
})))
</script>
<template>
  <section>
    <div class="workflow-heading"><div><h1>测试报告</h1><p>查看实际探索报告、异常与测试证据。</p></div><RouterLink class="workflow-secondary" to="/tasks">任务管理</RouterLink></div>
    <div v-if="!project" class="workflow-panel workflow-empty"><strong>请先选择测试项目</strong><p>在顶栏选择项目。</p><RouterLink class="workflow-primary" to="/projects">项目管理</RouterLink></div>
    <template v-else>
      <section class="workflow-panel" aria-label="报告列表">
        <div class="workflow-toolbar"><span>{{ records.length }} 份报告</span><button class="workflow-secondary" @click="refresh">刷新</button></div>
        <div v-if="error" class="workflow-error" role="alert">{{ error }} <button @click="refresh">重试</button></div>
        <div v-if="loading&&!records.length" class="workflow-empty" role="status">正在加载报告…</div>
        <div v-else-if="!records.length&&!error" class="workflow-empty"><strong>暂无测试报告</strong><p>执行探索任务后查看报告。</p></div>
        <div v-else class="workflow-table"><table><thead><tr><th>任务名称</th><th>配置</th><th>任务状态</th><th>结果</th><th>完整度</th><th>操作</th></tr></thead><tbody>
          <tr v-for="task in records" :key="task.id" :class="{selected:selected===task.id}"><td>{{ task.name }} · {{ task.mode === 'regression' ? '回归' : task.goal ? '按目标探索' : '快速巡检' }}</td><td>{{ task.configuration_name }}</td>
            <td><span class="state" :class="task.state">{{ stateLabels[task.state] }}</span></td><td>{{ task.result?resultLabels[task.result]:'—' }}</td>
            <td>{{ task.report_completeness==='complete'?'完整报告':'部分产物' }}</td><td><button class="workflow-link" @click="show(task.id)">查看报告</button></td></tr>
        </tbody></table></div>
      </section>
      <div v-if="detailError" class="workflow-error" role="alert">{{ detailError }} <button @click="refresh">重试详情</button></div>
      <section v-if="current" class="workflow-panel" aria-label="报告详情">
        <div class="workflow-toolbar"><h2>{{ current.task.name }}</h2><div class="workflow-actions"><RouterLink class="workflow-secondary" to="/assets/cases">用例管理</RouterLink>
          <RouterLink class="workflow-secondary" :to="{name:'tasks',query:{task:current.task.id}}">查看原任务</RouterLink></div></div>
        <div class="workflow-content">
          <dl><dt>测试配置</dt><dd>{{ current.task.configuration_name }}</dd><dt>目标 URL</dt><dd>{{ current.task.url }}</dd>
            <dt>浏览器显示方式</dt><dd>{{ current.task.headed ? '打开桌面浏览器' : '无界面运行' }}</dd><dt>执行状态</dt><dd>{{ stateLabels[current.task.state] }}</dd><dt>执行时间</dt><dd>{{ current.task.started_at ? new Date(current.task.started_at).toLocaleString('zh-CN') : '—' }}</dd>
            <dt>{{current.task.mode==='regression'?'回归结果':'探索结果'}}</dt><dd>{{ current.task.result?resultLabels[current.task.result]:'—' }}</dd><dt>实际报告目录</dt><dd>{{ current.task.report_path }}</dd>
            <template v-if="current.task.mode==='explore'"><dt>观察页面</dt><dd>{{ current.pages?.length ?? '—' }}</dd><dt>待核实异常</dt><dd>{{ current.issue_count ?? '—' }}</dd></template></dl>
          <p v-if="current.file_status==='unavailable'" role="alert" class="workflow-error">报告文件暂不可访问，请检查引擎工作空间后刷新。</p>
          <p v-else-if="current.file_status==='partial'" class="workflow-error">部分报告产物缺失或采集未完成。</p>
          <section v-if="current.task.mode==='regression'" aria-label="回归明细">
            <h3>回归清单 · {{ rows?.length }} 条</h3>
            <p v-if="current.task.counts">通过 {{ current.task.counts.passed }} · 失败 {{ current.task.counts.failed }} · 跳过 {{ current.task.counts.skipped }} · 阻塞 {{ current.task.counts.blocked }} · 未执行 {{ current.task.counts.not_run }}</p>
            <p v-if="current.executed != null">有效执行 {{current.executed}} 条
              <strong v-if="current.pass_rate != null"> · 清单通过率 {{current.pass_rate}}%</strong>
            </p>
            <p v-if="!current.results">逐条结果缺失或校验失败，请核对执行记录。</p>
            <p v-if="comparisonError">{{ comparisonError }}</p>
            <div v-if="source">
              <button class="workflow-link" @click="show(source.task.id)">查看来源报告 · {{ source.task.name }}</button>
              <p>原配置 {{ source.task.configuration_name }} · {{ source.task.url }} · {{ source.task.browser_channel }} · {{ source.task.auth_mode }}</p>
              <p>本次配置 {{ current.task.configuration_name }} · {{ current.task.browser_channel }} · {{ current.task.auth_mode }}</p>
            </div>
            <article v-for="row in rows" :key="row.case_id" class="report-page">
              <h4>{{ row.title }} · 修订 {{ row.revision }} · {{ row.check ? outcomeLabels[row.check.outcome] : '结果不可读' }}</h4>
              <p>{{ row.module }} · {{ row.case_id }} · {{ row.binding.node }}</p>
              <p>操作步骤 {{ row.steps }}</p><p>预期结果 {{ row.expected }}</p>
              <p v-if="row.prior">上次 {{ row.prior.title }} · 修订 {{ row.prior.revision }} · {{ row.prior.outcome ? outcomeLabels[row.prior.outcome] : '无明细' }} · 预期 {{ row.prior.expected }}</p>
              <template v-if="row.check">
                <p>实际结果 {{ outcomeLabels[row.check.outcome] }} · {{ row.check.duration_ms }} ms · {{ row.check.reason }}</p>
                <ul><li v-for="(obs,i) in row.check.observations" :key="i" :class="{'workflow-error':!obs.matched}">
                  {{ obs.label }} · 预期 {{ obs.expected }} · 实际 {{ obs.actual }} · {{ obs.matched ? '符合' : '不符合' }}
                </li></ul>
                <img v-for="image in row.check.images" :key="image" :src="artifact(image)" alt="失败时现场证据" loading="lazy"/>
                <p v-if="row.check.missing" class="workflow-error">本条截图缺失或不可访问</p>
              </template>
            </article>
          </section>
          <GoalReport v-else-if="current.task.goal" :report="current" />
          <template v-else>
          <h3>探索页面</h3>
          <div v-if="!current.pages?.length" class="workflow-empty">无可读取的页面观察记录</div>
          <article v-for="(page,index) in current.pages" :key="index" class="report-page">
            <strong>{{ page.title || page.path }}</strong><p>{{ page.path }}</p>
            <ul v-if="page.issues.length"><li v-for="(issue,i) in page.issues" :key="i">{{ issue }}</li></ul><p v-else>此页面未记录异常</p>
            <img v-if="page.image_id" :src="artifact(page.image_id)" :alt="'探索页面截图 '+(index+1)" loading="lazy" />
            <p v-else-if="page.image_missing" class="workflow-error">本页截图缺失或不可访问</p>
          </article>
          </template>
          <template v-if="!current.task.goal">
          <h3>报告与证据</h3>
          <div v-if="!current.artifacts.length">暂无可用产物</div>
          <div class="workflow-actions"><a v-for="item in current.artifacts" :key="item.id" class="workflow-secondary" :href="artifact(item.id)" :download="item.name.split('/').at(-1)" :target="item.kind==='image'?'_blank':undefined" rel="noopener">{{ item.name==='report.html'?'下载 HTML 报告':item.name }}</a></div>
          </template>
        </div>
      </section>
    </template>
  </section>
</template>
<style src="./workflow.css" scoped></style>
