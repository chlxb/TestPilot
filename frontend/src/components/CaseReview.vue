<script setup lang="ts">
import { computed, ref } from 'vue'
import { createClient } from '../api/client'
import { createCaseApi } from '../api/cases'
import { projectErrorMessage } from '../api/projects'
import { config } from '../config'
import type { CandidateCase, CaseDetail, Review } from '../types/case'

const props = defineProps<{ project: string, item: CandidateCase, cases: CandidateCase[] }>()
const emit = defineEmits<{ saved: [] }>()
const api = createCaseApi(createClient(config))
const item = props.item
const draft = ref({ title:item.title, module:item.module, steps:item.steps, expected:item.expected })
const labels = ref(item.types.join('、'))
const reason = ref('')
const related = ref(item.related_id ?? '')
const busy = ref(false)
const error = ref('')
const detail = ref<CaseDetail>()
const editable = computed(() => ['pending','approved','returned'].includes(item.state))
const targets = computed(() => props.cases.filter(c => c.state === 'approved' && c.id !== item.id))
const actions: Record<Review['action'], string> = {
  edit:'保存修改', approve:'通过评审', return:'退回修改', reject:'驳回', restore:'恢复评审', submit:'重新提交', link:'确认关联修订',
}

async function history() {
  try {
    detail.value = await api.detail(props.project, item.id)
  } catch (cause) {
    error.value = projectErrorMessage(cause, '无法读取评审历史')
  }
}

async function save(action: Review['action'] | 'bind') {
  if (busy.value) return
  error.value = ''
  if (['return','reject'].includes(action) && !reason.value.trim()) {
    error.value = '请填写评审理由'
    return
  }
  busy.value = true
  try {
    if (action === 'bind') {
      if (!item.available_check || !item.case_version) return
      await api.bind(props.project, item.id, item.case_version, item.available_check.verification_id)
    } else {
      const data: Review = { version:item.version, action, reason:reason.value.trim() }
      if (['edit','approve','submit'].includes(action)) {
        data.draft = { ...draft.value, types:labels.value.split(/[,，、]/).map(t => t.trim()).filter(Boolean) }
      }
      if (action === 'link') {
        const target = targets.value.find(c => c.id === related.value)
        if (!target) return
        data.related_id = target.id
        data.related_version = target.version
      }
      await api.review(props.project, item.id, data)
    }
    emit('saved')
  } catch (cause) {
    error.value = projectErrorMessage(cause, '操作失败，请刷新核对版本')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="workflow-form review">
    <fieldset :disabled="busy">
      <div v-if="editable" class="fields">
        <label>标题<input v-model="draft.title" maxlength="500" /></label>
        <label>功能模块<input v-model="draft.module" maxlength="80" /></label>
        <label>测试类型（顿号分隔）<input v-model="labels" /></label>
        <label>操作步骤<textarea v-model="draft.steps" rows="3" /></label>
        <label>预期结果<textarea v-model="draft.expected" rows="2" /></label>
      </div>
      <p v-if="item.related_id">关联修订 · {{ cases.find(c => c.id === item.related_id)?.title ?? item.related_id }}</p>
      <div v-if="item.state === 'pending' && !item.case_id && targets.length" class="workflow-actions">
        <select v-model="related" aria-label="关联已有正式用例">
          <option value="">关联已有正式用例</option>
          <option v-for="target in targets" :key="target.id" :value="target.id">{{ target.title }} · {{ target.case_id }}</option>
        </select>
        <button class="workflow-secondary" :disabled="!related" @click="save('link')">{{ actions.link }}</button>
      </div>
      <label v-if="item.state !== 'linked'">评审意见<input v-model="reason" maxlength="1000" placeholder="退回或驳回时必填" /></label>
      <div class="workflow-actions">
        <button v-if="editable" class="workflow-secondary" @click="save('edit')">{{ item.state === 'approved' ? '提交修订' : '保存修改' }}</button>
        <template v-if="item.state === 'pending'">
          <button class="workflow-primary" @click="save('approve')">{{ actions.approve }}</button>
          <button class="workflow-secondary" @click="save('return')">{{ actions.return }}</button>
          <button class="workflow-secondary" @click="save('reject')">{{ actions.reject }}</button>
        </template>
        <button v-if="item.state === 'returned'" class="workflow-primary" @click="save('submit')">{{ actions.submit }}</button>
        <button v-if="item.state === 'rejected'" class="workflow-primary" @click="save('restore')">{{ actions.restore }}</button>
        <button class="workflow-link" @click="history">评审历史</button>
      </div>
      <section v-if="item.case_id" aria-label="检查关联">
        <h3>正式用例 · 修订 {{ item.revision }}</h3>
        <p>{{ item.case_id }}</p>
        <p>{{ item.executable ? '可执行' : item.unavailable_reason }}</p>
        <p v-if="item.binding">已关联 {{ item.binding.node }}</p>
        <template v-if="item.available_check">
          <p>{{ item.available_check.node }} · {{ item.available_check.outcome === 'passed' ? '验证通过' : '断言失败，请核对证据' }}</p>
          <p>验证报告 {{ item.available_check.report }}</p>
          <button v-if="!item.executable && item.state === 'approved'" class="workflow-primary" @click="save('bind')">确认关联已验证检查</button>
        </template>
      </section>
    </fieldset>
    <div v-if="error" role="alert" class="workflow-error">{{ error }}</div>
    <section v-if="detail">
      <p v-if="!detail.history.length">暂无评审记录</p>
      <article v-for="log in detail.history" :key="log.version">
        <b>{{ actions[log.action] }} · {{ log.created_at }}</b>
        <p>{{ log.reason }} {{ log.content.steps }} → {{ log.content.expected }}</p>
      </article>
    </section>
    <h3>探索来源</h3>
    <article v-for="(source,index) in item.sources" :key="index">
      <RouterLink class="workflow-link" :to="{name:'reports',query:{task:source.task_id}}">{{ source.name }} · {{ source.original.scenario_key?.startsWith('goal.') ? '目标场景 '+source.original.scenario_key.slice(5) : '第 '+source.original.page+' 页' }}</RouterLink>
      <p>{{ source.original.steps }} → {{ source.original.expected }} · {{ source.original.observed }}</p>
    </article>
  </div>
</template>

<style src="../views/workflow.css" scoped></style>
<style scoped>
.review { margin:16px 0; overflow-wrap:anywhere; }
fieldset { min-width:0; border:0; padding:0; }
textarea, select { width:100%; padding:10px; font:inherit; border:1px solid #dce3ef; border-radius:8px; margin-top:6px; }
h3 { margin:18px 0 8px; }
article,p { margin:8px 0; line-height:1.6; white-space:pre-wrap; }
</style>
