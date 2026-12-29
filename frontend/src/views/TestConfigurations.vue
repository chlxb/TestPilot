<script setup lang="ts">
import { ref, watch } from 'vue'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { configurationApi } from '../composables/useConfigurationApi'
import { configurationErrorMessage } from '../api/configurations'
import { useProject } from '../stores/project'
import { useConfiguration } from '../stores/configuration'
import type { ConfigurationFields, TestConfiguration, AuthState } from '../types/configuration'

const projects = useProject()
const store = useConfiguration()
const dialog = ref<HTMLDialogElement>()
const initialForm = (): ConfigurationFields => ({
  name: '', url: '', browser_channel: 'default', auth_mode: 'anonymous', description: '',
})
const form = ref(initialForm())
const editingId = ref<string | undefined>()
const formError = ref('')
const submitting = ref(false)
const message = ref('')
let formScope = 0

const browserLabels = { default: '引擎默认', chromium: 'Chromium', chrome: 'Chrome', msedge: 'Edge' }
const authLabels = { anonymous: '匿名访问', storage_state: '使用登录态' }
const statusLabels: Record<AuthState, string> = {
  anonymous: '匿名访问', available: '文件可用', missing: '文件缺失', invalid: '文件无效', unavailable: '暂不可查询',
}

watch(() => projects.current?.id ?? null, project => {
  formScope++
  dialog.value?.close()
  submitting.value = false
  form.value = initialForm()
  editingId.value = undefined
  formError.value = ''
  message.value = ''
  void store.switchProject(configurationApi, project)
}, { immediate: true, flush: 'sync' })

function openForm(item?: TestConfiguration) {
  if (!projects.current) return
  editingId.value = item?.id
  form.value = item ? { name: item.name, url: item.url, browser_channel: item.browser_channel,
    auth_mode: item.auth_mode, description: item.description } : initialForm()
  formError.value = ''
  message.value = ''
  dialog.value?.showModal()
}

function closeForm(event?: Event) {
  if (submitting.value) event?.preventDefault()
  else dialog.value?.close()
}

async function save() {
  if (!projects.current || submitting.value) return
  const scope = formScope
  const editing = editingId.value
  formError.value = ''
  const data = { ...form.value, name: form.value.name.trim(), url: form.value.url.trim() }
  if (!data.name) {
    formError.value = '请输入配置名称'
    return
  }
  try {
    const url = new URL(data.url)
    if (!['http:', 'https:'].includes(url.protocol) || !url.hostname || url.username || url.password) throw new Error()
  } catch {
    formError.value = '请输入有效的 HTTP 或 HTTPS URL，不含账号密码'
    return
  }
  submitting.value = true
  try {
    const saved = await store.save(configurationApi, data, editing)
    if (scope !== formScope || !saved) return
    message.value = editing ? '测试配置已更新' : '测试配置已创建'
    dialog.value?.close()
  } catch (cause) {
    if (scope === formScope) formError.value = configurationErrorMessage(cause)
  } finally {
    if (scope === formScope) submitting.value = false
  }
}

function formatTime(value: string) {
  return new Date(value).toLocaleString('zh-CN', { hour12: false })
}
</script>

<template>
  <section>
    <div class="page-heading">
      <div>
        <h1>测试配置</h1>
        <p v-if="projects.current">{{ projects.current.name }} · {{ projects.current.code }}</p>
        <p v-else>管理项目的测试入口、浏览器与认证方式。</p>
      </div>
      <button v-if="projects.current" class="primary" @click="openForm()"><el-icon><Plus /></el-icon> 新建配置</button>
    </div>

    <section v-if="!projects.current" class="panel placeholder">
      <strong>请先选择测试项目</strong>
      <p>在顶栏选择已创建的项目，或进入项目管理。</p>
      <RouterLink class="primary" to="/projects">项目管理</RouterLink>
    </section>

    <template v-else>
      <div v-if="message" role="status" class="notice">{{ message }}</div>
      <section class="panel" aria-label="测试配置列表">
        <div class="toolbar">
          <span>{{ store.records.length }} 个配置</span>
          <button class="secondary" :disabled="store.loading" @click="store.load(configurationApi)"><el-icon><Refresh /></el-icon> 刷新</button>
        </div>
        <div v-if="store.error" role="alert" class="error-bar">{{ store.error }}
          <button class="text-button" @click="store.load(configurationApi)">重试查询</button>
        </div>
        <div v-if="store.loading && !store.records.length" class="placeholder" role="status">正在加载配置…</div>
        <div v-else-if="!store.records.length && !store.error" class="placeholder">
          <strong>暂无测试配置</strong>
          <p>为当前项目创建第一条测试配置。</p>
          <button class="primary" @click="openForm()">创建配置</button>
        </div>
        <div v-else-if="store.records.length" class="table-wrap">
          <table>
            <thead><tr><th>配置名称</th><th>目标 URL</th><th>浏览器</th><th>认证方式</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="item in store.records" :key="item.id" :class="{ selected: store.selectedId === item.id }">
                <td><strong>{{ item.name }}</strong><span v-if="store.selectedId === item.id" class="chosen">当前配置</span></td>
                <td class="url">{{ item.url }}</td><td>{{ browserLabels[item.browser_channel] }}</td>
                <td>{{ authLabels[item.auth_mode] }}</td>
                <td><div class="actions">
                  <button class="text-button" :aria-label="'选择 ' + item.name" @click="store.select(configurationApi, item.id)">选择</button>
                  <button class="text-button" :aria-label="'编辑 ' + item.name" @click="openForm(item)">编辑</button>
                </div></td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section v-if="store.current" class="panel detail" aria-label="配置详情">
        <div class="toolbar">
          <h2>{{ store.current.name }}</h2>
          <button class="secondary" @click="openForm(store.current)">编辑配置</button>
        </div>
        <div v-if="store.detailError" role="alert" class="error-bar">{{ store.detailError }}
          <button class="text-button" @click="store.select(configurationApi, store.current.id)">重试详情</button>
        </div>
        <div v-if="store.detailLoading" role="status" class="detail-loading">正在加载配置详情…</div>
        <dl>
          <dt>配置 ID</dt><dd><code>{{ store.current.id }}</code></dd>
          <dt>目标 URL</dt><dd>{{ store.current.url }}</dd>
          <dt>浏览器</dt><dd>{{ browserLabels[store.current.browser_channel] }}</dd>
          <dt>认证方式</dt><dd>{{ authLabels[store.current.auth_mode] }}</dd>
          <dt>描述</dt><dd>{{ store.current.description || '—' }}</dd>
          <dt>创建时间</dt><dd>{{ formatTime(store.current.created_at) }}</dd>
          <dt>更新时间</dt><dd>{{ formatTime(store.current.updated_at) }}</dd>
        </dl>
        <div class="auth-panel">
          <div class="auth-heading">
            <h3>登录态</h3>
            <button class="secondary" :disabled="store.authLoading" @click="store.refreshAuth(configurationApi)">刷新状态</button>
          </div>
          <p v-if="store.authLoading" role="status">正在查询登录态…</p>
          <p v-else-if="store.authError" role="alert" class="form-error">{{ store.authError }}</p>
          <template v-else-if="store.authStatus">
            <span class="status" :class="store.authStatus.auth_state">{{ statusLabels[store.authStatus.auth_state] }}</span>
            <p v-if="store.authStatus.asset_path" class="reference"><code>{{ store.authStatus.asset_path }}</code></p>
            <p v-if="store.authStatus.auth_state === 'anonymous'">无需登录态文件。</p>
            <p v-else-if="store.authStatus.auth_state === 'unavailable'">引擎状态暂不可查询，请稍后刷新。</p>
            <p v-else>相对于引擎有效本机认证目录。文件可用仅表示结构可读，尚未验证站点登录有效性。</p>
          </template>
        </div>
      </section>
    </template>

    <dialog ref="dialog" class="configuration-dialog" aria-labelledby="configuration-form-title" @cancel="closeForm">
      <form @submit.prevent="save">
        <h2 id="configuration-form-title">{{ editingId ? '编辑测试配置' : '新建测试配置' }}</h2>
        <label>配置名称<input v-model="form.name" required placeholder="例如 开发环境" /></label>
        <label>目标 URL<input v-model="form.url" required type="url" placeholder="https://example.test" /></label>
        <label>浏览器通道<select v-model="form.browser_channel">
          <option v-for="(label, value) in browserLabels" :key="value" :value="value">{{ label }}</option>
        </select></label>
        <label>认证方式<select v-model="form.auth_mode">
          <option v-for="(label, value) in authLabels" :key="value" :value="value">{{ label }}</option>
        </select></label>
        <label>描述<textarea v-model="form.description" rows="3" placeholder="可选" /></label>
        <p v-if="formError" role="alert" class="form-error">{{ formError }}</p>
        <footer><button type="button" class="secondary" :disabled="submitting" @click="closeForm()">取消</button>
          <button class="primary" type="submit" :disabled="submitting">{{ submitting ? '保存中…' : '保存' }}</button></footer>
      </form>
    </dialog>
  </section>
</template>

<style scoped>
.page-heading { display: flex; align-items: center; justify-content: space-between; gap: 18px; margin-bottom: 25px; }
.page-heading p { color: #687993; margin: 7px 0 0; }
.primary, .secondary { display: inline-flex; align-items: center; justify-content: center; gap: 7px; border-radius: 8px; padding: 10px 16px; white-space: nowrap; font-weight: 600; }
.primary { background: #2456d7; color: white; border: 1px solid #2456d7; }
.primary:hover:not(:disabled) { background: #1c46b9; }
.secondary { background: white; border: 1px solid #dce3ef; color: #405678; }
button:disabled { opacity: .55; cursor: not-allowed; }
.text-button { color: #2456d7; padding: 4px 6px; white-space: nowrap; }
.text-button:hover { text-decoration: underline; }
.panel { border-radius: 14px; background: white; border: 1px solid #e2e8f3; overflow: hidden; box-shadow: 0 3px 8px #152e5605; }
.toolbar { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 18px 20px; color: #687993; }
.toolbar h2 { font-size: 20px; color: #162743; margin: 0; overflow-wrap: anywhere; }
.table-wrap { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; text-align: left; font-size: 14px; }
th { background: #f7f9fc; color: #536581; font-weight: 600; white-space: nowrap; }
th, td { padding: 15px 18px; border-top: 1px solid #edf0f6; }
td { color: #40516d; }
td strong { color: #162743; display: block; overflow-wrap: anywhere; min-width: 100px; }
td.url { max-width: 350px; overflow-wrap: anywhere; }
.selected { background: #f4f8ff; }
.chosen { font-size: 12px; color: #2456d7; }
.actions { display: flex; gap: 4px; }
.placeholder { padding: 60px 18px; text-align: center; color: #687993; }
.placeholder strong { font-size: 19px; color: #32466a; }
.placeholder p { margin: 12px 0 20px; }
.notice, .error-bar { padding: 12px 18px; border-radius: 8px; margin-bottom: 12px; background: #e7f7ef; color: #08795f; }
.error-bar { margin: 0 18px 12px; background: #fff2df; color: #9c5b0d; }
.detail { margin-top: 20px; }
.detail-loading { color: #687993; padding: 0 20px; }
dl { display: grid; grid-template-columns: 110px 1fr; gap: 12px; margin: 0 20px 20px; }
dt { color: #687993; } dd { margin: 0; overflow-wrap: anywhere; }
.auth-panel { padding: 20px; border-top: 1px solid #edf0f6; }
.auth-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; gap: 12px; }
.auth-heading h3 { margin: 0; font-size: 16px; }
.auth-panel p { color: #687993; margin: 8px 0 0; overflow-wrap: anywhere; }
code { color: #315aab; background: #f0f4fb; padding: 3px 6px; border-radius: 5px; overflow-wrap: anywhere; }
.status { display: inline-block; border-radius: 6px; padding: 4px 8px; font-size: 13px; color: #536581; background: #edf0f6; }
.status.available { color: #08795f; background: #e7f7ef; }
.status.missing, .status.invalid, .status.unavailable { color: #9c5b0d; background: #fff2df; }
.configuration-dialog { margin: auto; padding: 24px; width: min(520px, calc(100% - 30px)); height: auto; max-height: calc(100dvh - 30px); overflow: auto; border: 1px solid #e0e7f1; border-radius: 14px; }
.configuration-dialog h2 { font-size: 21px; margin: 0 0 22px; }
.configuration-dialog label { display: block; font-weight: 600; margin-top: 15px; }
.configuration-dialog input, .configuration-dialog textarea, .configuration-dialog select { display: block; width: 100%; margin-top: 6px; padding: 11px 12px; border: 1px solid #dce3ef; border-radius: 7px; font: inherit; color: inherit; background: white; }
.configuration-dialog textarea { resize: vertical; }
.configuration-dialog footer { display: flex; justify-content: flex-end; gap: 10px; margin-top: 24px; }
.form-error { color: #b42318 !important; }
@media(max-width: 700px) { .page-heading, .toolbar { flex-wrap: wrap; } th, td { padding: 12px; } dl { grid-template-columns: 84px minmax(0,1fr); } }
</style>
