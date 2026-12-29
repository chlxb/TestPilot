<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useProject } from '../stores/project'
import { taskApi } from '../composables/useTaskApi'
import { configurationApi } from '../composables/useConfigurationApi'
import { useTaskFeed } from '../composables/useTaskFeed'
import { stateLabels, resultLabels, isActive, type TestTask, type RerunPreview } from '../types/task'
import type { TestConfiguration } from '../types/configuration'
import { taskError } from '../api/tasks'

import GoalProgress from '../components/GoalProgress.vue'
const projects = useProject()
const route = useRoute()
const router = useRouter()
const project = computed(() => projects.current?.id ?? null)
const selected = computed(() => typeof route.query.task === 'string' ? route.query.task : null)
const feed = useTaskFeed(project, selected, taskApi.list, taskApi.get, items => items.some(isActive))
const { records, current, loading, error, detailError, refresh } = feed
const actionError = ref('')
const busy = ref(false)
const dialog = ref<HTMLDialogElement>()
const rerunTask = ref<TestTask | null>(null)
const config = ref<Pick<TestConfiguration,'name'|'url'|'auth_mode'|'browser_channel'> | null>(null)
const preview = ref<RerunPreview | null>(null)
let previewToken = 0
let generation = 0
let request: { task: string; id: string } | null = null

watch(project, (now, previous) => {
  if (previous && now !== previous) void router.replace({ name: "tasks" })
  generation++
  previewToken++
  preview.value = null
  busy.value = false
  actionError.value = ''
  dialog.value?.close()
  request = null
}, { flush: 'sync' })

function show(id: string) { return router.push({ name: 'tasks', query: { task: id } }) }
function time(value: string | null) { return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '—' }
function duration(task: TestTask) {
  if (!task.started_at) return '—'
  const seconds = Math.max(0, Math.round(((task.finished_at ? Date.parse(task.finished_at) : Date.now()) - Date.parse(task.started_at)) / 1000))
  return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`
}

async function cancel(task: TestTask) {
  if (!project.value || busy.value) return
  const scope = generation
  busy.value = true
  actionError.value = ''
  try {
    await taskApi.cancel(task.project_id, task.id)
    if (scope === generation) await refresh()
  } catch (cause) {
    if (scope === generation) actionError.value = taskError(cause, '取消任务失败')
  } finally { if (scope === generation) busy.value = false }
}

async function openRerun(task: TestTask) {
  const ticket = ++previewToken
  actionError.value = ''
  try {
    const snapshot = task.mode !== 'explore' ? await taskApi.preview(task.project_id, task.id) : null
    const value = snapshot?.configuration ?? await configurationApi.get(task.project_id, task.configuration_id)
    if (ticket !== previewToken) return
    if (request?.task !== task.id || snapshot?.confirmation !== preview.value?.confirmation)
      request = {task:task.id, id:crypto.randomUUID()}
    preview.value = snapshot
    rerunTask.value = task
    config.value = value
    dialog.value?.showModal()
  } catch (cause) { if (ticket === previewToken) actionError.value = taskError(cause, '当前配置或用例不可用') }
}
async function rerun() {
  if (!rerunTask.value || !request || busy.value) return
  const scope = generation
  busy.value = true
  actionError.value = ''
  try {
    const task = await taskApi.rerun(rerunTask.value.project_id, rerunTask.value.id, request.id, preview.value?.confirmation)
    if (scope !== generation) return
    request = null
    dialog.value?.close()
    await show(task.id)
    await refresh()
  } catch (cause) {
    if (scope === generation) actionError.value = taskError(cause, '重新执行失败')
  } finally { if (scope === generation) busy.value = false }
}
</script>
<template>
  <section>
    <div class="workflow-heading"><div><h1>任务管理</h1><p>查看当前项目真实测试任务及执行结果。</p></div>
      <RouterLink class="workflow-primary" to="/execution/explore">新建探索任务</RouterLink></div>
    <div v-if="!project" class="workflow-panel workflow-empty"><strong>请先选择测试项目</strong><p>在顶栏选择项目。</p><RouterLink class="workflow-primary" to="/projects">项目管理</RouterLink></div>
    <template v-else>
      <div v-if="actionError" class="workflow-error" role="alert">{{ actionError }}</div>
      <section class="workflow-panel" aria-label="任务列表">
        <div class="workflow-toolbar"><span>{{ records.length }} 个任务</span><button class="workflow-secondary" @click="refresh">刷新</button></div>
        <div v-if="error" class="workflow-error" role="alert">{{ error }} <button @click="refresh">重试查询</button></div>
        <div v-if="loading && !records.length" class="workflow-empty" role="status">正在加载任务…</div>
        <div v-else-if="!records.length && !error" class="workflow-empty"><strong>暂无测试任务</strong><p>创建首次探索测试。</p><RouterLink class="workflow-primary" to="/execution/explore">创建任务</RouterLink></div>
        <div v-else class="workflow-table"><table><thead><tr><th>任务名称</th><th>配置</th><th>状态</th><th>测试结果</th><th>提交时间</th><th>操作</th></tr></thead><tbody>
          <tr v-for="item in records" :key="item.id" :class="{selected: selected===item.id}">
            <td>{{ item.name }} <span class="state">{{ item.mode === "regression" ? "回归" : item.goal ? "按目标探索" : "快速巡检" }}</span></td><td>{{ item.configuration_name }}</td><td><span class="state" :class="item.state">{{ stateLabels[item.state] }}</span></td>
            <td>{{ item.result ? resultLabels[item.result] : '—' }}</td><td>{{ time(item.created_at) }}</td>
            <td><button class="workflow-link" @click="show(item.id)">详情</button><button v-if="item.state==='awaiting_claim'||item.state==='running'||item.state==='queued'||item.state==='cancelling'" class="workflow-link" :disabled="busy" @click="cancel(item)">取消</button></td>
          </tr>
        </tbody></table></div>
      </section>
      <div v-if="detailError" role="alert" class="workflow-error">{{ detailError }} <button @click="refresh">重试详情</button></div>
      <section v-if="current" class="workflow-panel" aria-label="任务详情">
        <div class="workflow-toolbar"><h2>{{ current.name }}</h2><div class="workflow-actions">
          <span class="state" :class="current.state">{{ stateLabels[current.state] }}</span>
          <button v-if="!isActive(current) || current.state==='awaiting_claim'" class="workflow-secondary" :disabled="busy" @click="openRerun(current)">{{ current.state==='awaiting_claim' ? '确认并启动' : '重新执行' }}</button>
        </div></div>
        <div class="workflow-content">
          <GoalProgress v-if="current.goal" :key="current.id" :task="current" />
          <dl><dt>任务 ID</dt><dd>{{ current.id }}</dd><dt>测试类型</dt><dd>{{ current.mode === 'regression' ? '回归测试' : current.goal ? '按目标探索' : '快速巡检' }}</dd><dt>配置快照</dt><dd>{{ current.configuration_name }}</dd>
            <dt>配置 ID</dt><dd>{{ current.configuration_id }}</dd><dt>目标 URL</dt><dd>{{ current.url }}</dd>
            <dt>浏览器显示方式</dt><dd>{{ current.headed ? '打开桌面浏览器' : '无界面运行' }}</dd><dt>浏览器</dt><dd>{{ current.actual_browser_channel ?? current.browser_channel }}</dd>
            <dt>认证方式</dt><dd>{{ current.auth_mode==='anonymous'?'匿名访问':'使用登录态' }}</dd><template v-if="current.mode==='regression'">
              <dt>提交清单</dt><dd><ol><li v-for="c in current.cases" :key="c.case_id">{{ c.title }} · 修订 {{ c.revision }} · {{ c.binding.node }}</li></ol></dd>
              <dt v-if="current.counts">回归统计</dt><dd v-if="current.counts">通过 {{ current.counts.passed }} · 失败 {{ current.counts.failed }} · 跳过 {{ current.counts.skipped }} · 阻塞 {{ current.counts.blocked }} · 未执行 {{ current.counts.not_run }}</dd>
            </template><template v-else-if="current.mode==='explore'"><dt>探索页数</dt><dd>{{ current.page_limit }}</dd></template>
            <dt>提交时间</dt><dd>{{ time(current.created_at) }}</dd><dt>开始时间</dt><dd>{{ time(current.started_at) }}</dd><dt>结束时间</dt><dd>{{ time(current.finished_at) }}</dd><dt>执行时长</dt><dd>{{ duration(current) }}</dd>
            <dt>测试结果</dt><dd>{{ current.result ? resultLabels[current.result] : '等待执行结果' }}</dd>
            <template v-if="!current.goal"><dt>探测页面</dt><dd>{{ current.pages ?? '—' }}</dd><dt>待核实异常</dt><dd>{{ current.issue_count ?? '—' }}</dd></template>
            <dt v-if="current.rerun_of">原任务</dt><dd v-if="current.rerun_of"><button class="workflow-link" @click="show(current.rerun_of!)">{{ current.rerun_of }}</button></dd>
            <dt>报告</dt><dd><RouterLink v-if="current.report_path" class="workflow-link" :to="{ name:'reports',query:{task:current.id}}">查看{{ current.report_completeness==='partial'?'部分':'' }}测试报告</RouterLink><span v-else>暂无报告</span></dd></dl>
          <p v-if="current.diagnostic_message" class="workflow-error" role="status">{{ current.diagnostic_message }}</p>
        </div>
      </section>
    </template>
    <dialog ref="dialog" class="workflow-dialog" aria-label="重新执行">
      <h2>重新执行任务</h2><p v-if="preview?.goal">核对目标、入口及本次权限。确认后将创建新任务并自动排队。</p>
      <p v-else-if="preview">按原清单重跑 {{ preview.cases.length }} 条，包含未执行项。确认当前配置和修订后提交。</p>
      <p v-else>使用当前配置及原探索参数创建新任务。</p>
      <dl v-if="config&&rerunTask"><dt>配置</dt><dd>{{ config.name }}</dd><dt>目标 URL</dt><dd>{{ config.url }}</dd><dt>浏览器显示方式</dt><dd>{{ rerunTask.headed ? '打开桌面浏览器' : '无界面运行' }}</dd>
        <template v-if="preview?.goal">
          <dt>探索目标</dt><dd>{{preview.goal.objective}}</dd>
          <dt>原入口</dt><dd>{{rerunTask.url}}</dd><dt>本次入口</dt><dd>{{preview.goal.url}}</dd>
          <dt>身份与浏览器</dt><dd>{{preview.goal.auth_mode}} · {{config.browser_channel}} · {{preview.goal.identity || '未指定身份'}}</dd>
          <dt>操作范围</dt><dd>{{preview.goal.constraints || '只读'}} · {{preview.goal.auth_actions.join('、')}} {{preview.goal.grant?.label}} {{preview.goal.grant?.path}}</dd>
          <dt>原身份与浏览器</dt><dd>{{rerunTask.auth_mode}} · {{rerunTask.browser_channel}}</dd>
          <dt>原关联标准</dt><dd>{{rerunTask.goal?.standards.map(s=>'V'+s.version+' '+s.expected).join('、') || '无'}}</dd>
          <dt>关联标准</dt><dd>{{preview.goal.standards.map(s=>'V'+s.version+' '+s.expected).join('、') || '无'}}</dd>
        </template>
        <template v-else-if="preview">
          <dt>原目标</dt><dd>{{ rerunTask.url }}</dd><dt>当前环境</dt><dd>{{config.browser_channel}} · {{config.auth_mode}}</dd>
          <dt>用例清单</dt><dd><ol><li v-for="(c,index) in preview.cases" :key="c.case_id">
            {{ c.title }} · 修订 {{ c.revision }}
            <b v-if="rerunTask.cases?.[index]?.case_version !== c.case_version">关联或版本已更新</b>
            <p>{{ c.expected }}</p>
          </li></ol></dd></template><template v-else><dt>探索页数</dt><dd>{{ rerunTask.page_limit }}</dd></template></dl>
      <p v-if="actionError" class="workflow-error" role="alert">{{ actionError }}</p>
      <footer><button class="workflow-secondary" :disabled="busy" @click="dialog?.close()">关闭</button><button class="workflow-primary" :disabled="busy" @click="rerun">确认重新执行</button></footer>
    </dialog>
  </section>
</template>
<style src="./workflow.css" scoped></style>
