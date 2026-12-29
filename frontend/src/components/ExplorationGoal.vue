<script setup lang="ts">
import { ref } from 'vue'
import { requirementApi } from '../api/requirements'
import { createClient } from '../api/client'
import { config } from '../config'
import type { GoalInput } from '../types/task'
import type { Detail, Requirement } from '../types/requirement'

const props = defineProps<{ project:string, url:string, stored:boolean }>()
const goal = defineModel<GoalInput>({required:true})
const requirements = ref<Requirement[]>([])
const detail = ref<Detail>()
const message = ref('')
const selected = ref('')
const api = requirementApi(createClient(config),props.project)
let ticket = 0

async function load() {
  const request = ++ticket
  message.value = '正在获取需求…'
  try {
    const list = await api.list({})
    if(request !== ticket) return
    requirements.value = list.filter(r=>r.version>0 && r.stage!=='archived')
    message.value = requirements.value.length ? '' : '当前项目暂无可引用的已确认需求'
  } catch { if(request===ticket) message.value='获取需求失败，请重试' }
}
async function pick() {
  const request = ++ticket
  detail.value=undefined
  message.value=''
  if (!selected.value) return
  try {
    const item = await api.detail(selected.value)
    if(request===ticket) detail.value=item
  } catch { if(request===ticket) message.value='无法获取验收标准，请重新选择' }
}
</script>

<template>
  <label>起始 URL<input v-model.trim="goal.url" type="url" required maxlength="2048" /></label>
  <label>本次探索目标<textarea v-model="goal.objective" required rows="4" maxlength="3000"
    placeholder="例如：从工作台进入待办详情，核对待办与订单状态是否一致。可同时写明范围、预期和操作限制。" /></label>
  <p>启动后，本机 Codex 会根据目标和页面反馈决定后续操作。可随时在任务详情取消。</p>
  <details>
    <summary>补充预期和操作限制（选填）</summary>
  <label>预期结果（选填）<textarea v-model="goal.expected" rows="2" maxlength="3000" placeholder="例如：登录成功后进入工作台，刷新后保持登录。" /></label>
  <label>操作约束（选填）<textarea v-model="goal.constraints" rows="2" maxlength="2000" placeholder="例如：仅检查新建弹窗，禁止创建项目。" /></label>
  </details>
  <label v-if="stored" class="toggle"><input v-model="goal.anonymous" type="checkbox" /> 本次从未登录状态开始</label>
  <p v-if="stored">配置已保存登录态。验证登录流程时，可选择本次匿名启动。</p>
  <details @toggle="($event.target as HTMLDetailsElement).open && !requirements.length && load()">
    <summary>关联已确认的验收标准（已选 {{ goal.standards.length }}）</summary>
    <label>需求<select v-model="selected" @change="pick"><option value="">选择需求</option>
      <option v-for="r in requirements" :key="r.id" :value="r.id">{{r.number}} · {{r.title}} · V{{r.version}}</option>
    </select></label>
    <div v-if="detail?.live">
      <label v-for="s in detail.live.criteria" :key="s.id" class="toggle">
        <input v-model="goal.standards" type="checkbox" :value="{rid:detail.id,version:detail.version,criterion:s.id}" />
        {{ s.condition }} → {{ s.expected }}
      </label>
    </div>
    <p v-if="message" role="status">{{message}} <button type="button" class="workflow-link" @click="load">刷新</button></p>
  </details>
  <details :open="!!goal.grant">
    <summary>测试身份与操作授权（选填）</summary>
    <label>本机测试身份别名<input v-model.trim="goal.identity" pattern="[a-zA-Z0-9_-]{0,40}" placeholder="例如 qa01" /></label>
    <label>允许的登录或退出按钮文字<input :value="goal.auth_actions.join(',')" placeholder="例如 登录,退出登录"
      @change="goal.auth_actions=($event.target as HTMLInputElement).value.split(/[,，]/).map(v=>v.trim()).filter(Boolean)" /></label>
    <label class="toggle"><input type="checkbox" :checked="!!goal.grant"
      @change="goal.grant=goal.grant ? null : {label:'',path:'',object:''}" /> 授权一次测试对象范围内的表单提交</label>
    <template v-if="goal.grant">
      <label>按钮文字<input v-model.trim="goal.grant.label" required /></label>
      <label>同源提交路径<input v-model.trim="goal.grant.path" required placeholder="/test/items/demo" /></label>
      <label>测试对象标识<input v-model.trim="goal.grant.object" required placeholder="demo" /></label>
    </template>
  </details>
</template>
<style src="../views/workflow.css" scoped></style>
<style scoped>
textarea{display:block;width:100%;min-width:0;margin-top:7px;padding:12px;border:1px solid #dce3ef;border-radius:8px;font:inherit;line-height:1.6;resize:vertical}
details{border-top:1px solid #e2e8f3;padding:14px 0}
summary{cursor:pointer;font-weight:600}
.toggle{display:flex;gap:8px;align-items:center}
.toggle input{width:auto;margin:0}
p{margin:6px 0;color:#526582;font-size:14px;white-space:pre-line}
</style>
