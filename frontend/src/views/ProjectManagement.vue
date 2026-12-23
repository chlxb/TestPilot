<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Plus, Search } from '@element-plus/icons-vue'
import { projectApi } from '../composables/useProjectApi'
import { projectErrorMessage } from '../api/projects'
import { useProject } from '../stores/project'
import type { Project } from '../types/project'

const store = useProject()
const query = ref('')
const searchResults = ref<Project[] | null>(null)
const searching = ref(false)
const searchError = ref('')
const displayed = computed(() => searchResults.value ?? store.projects)
const formDialog = ref<HTMLDialogElement>()
const detailsDialog = ref<HTMLDialogElement>()
const form = ref({ name: '', code: '', description: '' })
const editing = ref<Project | null>(null)
const retrying = ref(false)
const submitting = ref(false)
const formError = ref('')
const details = ref<Project | null>(null)
const detailError = ref('')
const detailLoading = ref(false)
const message = ref('')
let searchGeneration = 0

onMounted(() => { if (!store.loaded && !store.loading) void store.restore(projectApi) })

async function search() {
  const generation = ++searchGeneration
  searchError.value = ''
  if (!query.value.trim()) {
    searching.value = false
    searchResults.value = null
    await store.load(projectApi)
    return
  }
  searching.value = true
  try {
    const records = await projectApi.list(query.value.trim())
    if (generation === searchGeneration) searchResults.value = records
  } catch (cause) {
    if (generation === searchGeneration) searchError.value = projectErrorMessage(cause, '搜索失败，请重试')
  } finally {
    if (generation === searchGeneration) searching.value = false
  }
}

function resetSearch() {
  ++searchGeneration
  query.value = ''
  searchResults.value = null
  searching.value = false
  searchError.value = ''
}

function openForm(project?: Project, retry = false) {
  editing.value = retry ? null : project ?? null
  retrying.value = retry
  form.value = project ? { name: project.name, code: project.code, description: project.description } :
    { name: '', code: '', description: '' }
  formError.value = ''
  message.value = ''
  formDialog.value?.showModal()
}

function cancelForm(event?: Event) {
  if (submitting.value) event?.preventDefault()
  else formDialog.value?.close()
}

async function save() {
  if (submitting.value) return
  formError.value = ''
  if (!form.value.name.trim()) {
    formError.value = '请输入项目名称'
    return
  }
  if (!/^[a-z][a-z0-9_]*$/.test(form.value.code)) {
    formError.value = '项目标识以小写字母开头，仅支持小写字母、数字和下划线'
    return
  }
  submitting.value = true
  try {
    const data = { ...form.value, name: form.value.name.trim() }
    const item = editing.value ? await projectApi.update(editing.value.id, { name: data.name, description: data.description }) :
      await projectApi.create(data)
    store.record(item)
    if (!editing.value) store.select(item.id)
    message.value = editing.value ? '项目已更新' : '项目创建成功'
    resetSearch()
    formDialog.value?.close()
    await store.load(projectApi)
  } catch (cause) {
    formError.value = projectErrorMessage(cause)
    await store.load(projectApi)
    if (query.value.trim()) await search()
  } finally {
    submitting.value = false
  }
}

async function view(project: Project) {
  details.value = null
  detailError.value = ''
  detailLoading.value = true
  detailsDialog.value?.showModal()
  try {
    details.value = await projectApi.get(project.id)
  } catch (cause) {
    detailError.value = projectErrorMessage(cause, '项目详情查询失败')
  } finally {
    detailLoading.value = false
  }
}

function formatTime(value: string) {
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}
</script>

<template>
  <section class="projects-page">
    <div class="page-heading">
      <div><h1>项目管理</h1><p>创建测试项目，管理共享测试资产。</p></div>
      <button class="primary" @click="openForm()"><el-icon><Plus /></el-icon> 新建项目</button>
    </div>
    <div v-if="message" class="notice" role="status">{{ message }}</div>
    <section class="panel" aria-label="项目列表">
      <div class="toolbar">
        <form class="search" @submit.prevent="search">
          <label class="search-field"><el-icon><Search /></el-icon><input v-model="query" aria-label="搜索项目名称或标识" placeholder="搜索项目名称或标识" /></label>
          <button type="submit" class="secondary" :disabled="searching">搜索</button>
          <button v-if="query || searchResults" type="button" class="text-button" @click="resetSearch(); store.load(projectApi)">清除</button>
        </form>
        <span class="count">{{ displayed.length }} 个项目</span>
      </div>
      <div v-if="searchError || store.error" role="alert" class="error-bar">{{ searchError || store.error }} <button class="text-button" @click="query.trim() ? search() : store.load(projectApi)">重试查询</button></div>
      <div v-if="searching || (store.loading && !store.loaded)" class="placeholder" role="status">正在加载项目…</div>
      <div v-else-if="!displayed.length && !searchError && !store.error" class="placeholder">
        <strong>{{ searchResults ? '没有匹配的项目' : '暂无测试项目' }}</strong>
        <p v-if="!searchResults">创建第一个项目，开始积累测试资产。</p>
        <button v-if="!searchResults" class="primary" @click="openForm()">创建项目</button>
      </div>
      <div v-else-if="displayed.length" class="table-wrap">
        <table>
          <thead><tr><th>项目名称</th><th>标识</th><th>状态</th><th>创建时间</th><th>更新时间</th><th>操作</th></tr></thead>
          <tbody><tr v-for="project in displayed" :key="project.id">
            <td><strong>{{ project.name }}</strong><small v-if="project.description">{{ project.description }}</small></td>
            <td><code>{{ project.code }}</code></td>
            <td><span class="badge" :class="project.state">{{ project.state === 'ready' ? '就绪' : '创建未完成' }}</span></td>
            <td>{{ formatTime(project.created_at) }}</td><td>{{ formatTime(project.updated_at) }}</td>
            <td><div class="actions">
              <button class="text-button" @click="view(project)">详情</button>
              <template v-if="project.state === 'ready'">
                <button class="text-button" @click="openForm(project)">编辑</button>
                <button v-if="store.selectedId !== project.id" class="text-button" @click="store.record(project); store.select(project.id)">选择</button>
                <span v-else class="chosen">当前项目</span>
              </template>
              <button v-else class="text-button" @click="openForm(project, true)">重试创建</button>
            </div></td>
          </tr></tbody>
        </table>
      </div>
    </section>
  </section>

  <dialog ref="formDialog" class="project-dialog" aria-labelledby="form-title" @cancel="cancelForm">
    <form @submit.prevent="save">
      <h2 id="form-title">{{ editing ? '编辑项目' : retrying ? '重试创建项目' : '新建项目' }}</h2>
      <label>项目名称 <span class="required">*</span><input v-model="form.name" required :disabled="retrying || submitting" placeholder="例如 IFEC 平台" /></label>
      <label>项目标识 <span class="required">*</span><input v-model="form.code" required :readonly="!!editing || retrying" :disabled="submitting" placeholder="例如 ifec" /></label>
      <p class="hint">小写字母开头，可包含数字、下划线。创建后固定。</p>
      <label>项目描述<textarea v-model="form.description" :disabled="retrying || submitting" rows="4" placeholder="可选"></textarea></label>
      <p v-if="formError" role="alert" class="form-error">{{ formError }}</p>
      <footer><button type="button" class="secondary" :disabled="submitting" @click="cancelForm()">取消</button><button type="submit" class="primary" :disabled="submitting">{{ submitting ? '处理中…' : editing ? '保存' : '创建' }}</button></footer>
    </form>
  </dialog>
  <dialog ref="detailsDialog" class="project-dialog" aria-labelledby="detail-title">
    <h2 id="detail-title">项目详情</h2>
    <p v-if="detailLoading" role="status">加载中…</p>
    <p v-else-if="detailError" role="alert" class="form-error">{{ detailError }}</p>
    <dl v-else-if="details">
      <dt>项目名称</dt><dd>{{ details.name }}</dd><dt>项目标识</dt><dd>{{ details.code }}</dd>
      <dt>项目 ID</dt><dd class="break">{{ details.id }}</dd><dt>项目描述</dt><dd>{{ details.description || '—' }}</dd>
      <dt>资产相对路径</dt><dd>{{ details.asset_path }}</dd><dt>创建状态</dt><dd>{{ details.state === 'ready' ? '就绪' : '创建未完成' }}</dd>
      <dt>创建时间</dt><dd>{{ formatTime(details.created_at) }}</dd><dt>更新时间</dt><dd>{{ formatTime(details.updated_at) }}</dd>
    </dl>
    <footer><button class="secondary" @click="detailsDialog?.close()">关闭</button></footer>
  </dialog>
</template>

<style scoped>
.page-heading { display: flex; align-items: center; justify-content: space-between; gap: 18px; margin-bottom: 25px; }
.page-heading p { color: #687993; margin: 7px 0 0; }
.primary, .secondary { display: inline-flex; align-items: center; justify-content: center; gap: 7px; border-radius: 8px; padding: 10px 16px; white-space: nowrap; font-weight: 600; }
.primary { background: #2456d7; color: white; border: 1px solid #2456d7; }
.primary:hover:not(:disabled) { background: #1c46b9; }
.secondary { background: #fff; border: 1px solid #dce3ef; color: #405678; }
button:disabled { opacity: .55; cursor: not-allowed; }
.text-button { color: #2456d7; padding: 4px 5px; white-space: nowrap; }
.text-button:hover { text-decoration: underline; }
.panel { border-radius: 14px; background: #fff; border: 1px solid #e2e8f3; overflow: hidden; box-shadow: 0 3px 8px #152e5605; }
.toolbar { display: flex; align-items: center; justify-content: space-between; padding: 18px 20px; gap: 16px; }
.search { display: flex; align-items: center; gap: 10px; flex: 1; }
.search-field { display: flex; padding: 0 11px; align-items: center; gap: 8px; border: 1px solid #dce3ef; border-radius: 8px; width: min(100%, 290px); color: #687993; }
.search-field input { border: none; width: 100%; min-width: 0; padding: 10px 0; background: transparent; font: inherit; }
.count { color: #687993; white-space: nowrap; font-size: 13px; }
.table-wrap { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; text-align: left; font-size: 14px; }
th { background: #f7f9fc; color: #536581; font-weight: 600; white-space: nowrap; }
th, td { padding: 15px 18px; border-top: 1px solid #edf0f6; }
td { color: #40516d; }
td strong { color: #162743; display: block; max-width: 260px; overflow-wrap: anywhere; }
td small { display: block; color: #75839b; margin-top: 4px; max-width: 260px; overflow-wrap: anywhere; }
code { color: #315aab; background: #f0f4fb; padding: 3px 6px; border-radius: 5px; }
.badge { display: inline-block; white-space: nowrap; border-radius: 6px; padding: 4px 8px; font-size: 12px; }
.ready { color: #08795f; background: #e7f7ef; }
.provisioning { color: #9c5b0d; background: #fff2df; }
.actions { display: flex; align-items: center; gap: 4px; white-space: nowrap; }
.chosen { color: #7786a0; font-size: 12px; }
.placeholder { padding: 60px 18px; text-align: center; color: #687993; }
.placeholder strong { font-size: 19px; color: #32466a; }
.placeholder p { margin: 12px 0 20px; }
.notice, .error-bar { padding: 12px 18px; border-radius: 8px; margin-bottom: 12px; background: #e7f7ef; color: #08795f; }
.error-bar { margin: 0 18px 12px; background: #fff2df; color: #9c5b0d; }
.project-dialog { margin: auto; padding: 24px; width: min(520px, calc(100% - 30px)); height: auto; max-height: calc(100dvh - 30px); overflow: auto; border: 1px solid #e0e7f1; border-radius: 14px; color: #162743; }
.project-dialog::backdrop { background: #10264b66; }
.project-dialog h2 { font-size: 21px; margin: 0 0 22px; }
.project-dialog label { display: block; font-weight: 600; margin-top: 15px; }
.required, .form-error { color: #b42318; }
.project-dialog input, .project-dialog textarea { display: block; width: 100%; margin-top: 6px; padding: 11px 12px; border: 1px solid #dce3ef; border-radius: 7px; font: inherit; color: inherit; }
.project-dialog input[readonly] { background: #f5f7fb; color: #65758c; }
.project-dialog textarea { resize: vertical; }
.hint { font-size: 12px; color: #687993; margin: 6px 0; }
.project-dialog footer { display: flex; justify-content: flex-end; gap: 10px; margin-top: 24px; }
dl { display: grid; grid-template-columns: 110px 1fr; gap: 13px 10px; }
dt { color: #687993; } dd { margin: 0; overflow-wrap: anywhere; }
@media(max-width: 700px) { .page-heading, .toolbar { flex-wrap: wrap; } .search { flex-wrap: wrap; } .search-field { width: 100%; } th, td { padding: 12px; } }
</style>
