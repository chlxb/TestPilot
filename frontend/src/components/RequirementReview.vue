<script setup lang="ts">
import { ref, computed } from 'vue'
import type { RequirementApi } from '../api/requirements'
import type { Citation, Detail } from '../types/requirement'
import { blockers,compareVersions } from '../utils/requirements'
import { projectErrorMessage } from '../api/projects'
import RequirementCoverage from './RequirementCoverage.vue'
import SourceViewer from './SourceViewer.vue'

const props=defineProps<{api:RequirementApi;item:Detail;dirty:boolean;gap?:string}>()
const emit=defineEmits<{updated:[]}>()
const reason=ref('')
const message=ref('')
const associationEdit=ref(props.item.edit)
const busy=ref(false)
const selected=ref(0)
const focus=ref<Citation>()
const version=computed(()=>props.item.versions.find(v=>v.version===selected.value))
const doc=computed(()=>version.value?.document||props.item.draft||props.item.live)
const compareTo=computed(()=>props.item.versions.find(v=>v.version===(selected.value||props.item.version+1)-1)?.document)
const changes=computed(()=>doc.value?compareVersions(doc.value,compareTo.value):[])
const errors=computed(()=>doc.value?blockers(doc.value):[])
const labels:Record<string,string>={create:'新建',edit:'编辑',accept:'采纳建议',submit:'送审',return:'退回',approve:'批准',confirm:'确认标准',revise:'修订',archive:'归档'}
async function act(action:string,key?:string) {
  if(props.dirty || busy.value)return
  if(action==='archive' && !window.confirm('归档后该需求只保留只读历史。确认归档？'))return
  busy.value=true
  message.value=''
  try{
    await props.api.review(props.item.id,associationEdit.value,action,key,reason.value)
    emit('updated')
  }catch(e){message.value=projectErrorMessage(e,'操作失败，请核对编辑版本和来源')}
  finally{busy.value=false}
}
</script>
<template>
  <section v-if="doc" class="stack">
    <div class="actions">
      <h2>审核与版本</h2>
      <select aria-label="查看修订版本" v-model="selected" @change="focus=undefined">
        <option :value="0">{{item.draft?'当前工作稿':'当前版本 v'+item.version}}</option>
        <option v-for="v of item.versions" :key="v.version" :value="v.version">v{{v.version}} · {{new Date(v.created).toLocaleString()}}</option>
      </select>
    </div>
    <p v-if="dirty" role="status">下方显示已保存内容，请先保存编辑后再审核。</p>
    <div class="columns">
      <div class="stack">
        <h3>{{doc.title}} · {{doc.module}}</h3>
        <p>{{doc.description}}</p>
        <small v-if="doc.origin">{{doc.origin}}</small>
        <div class="actions">
          <button v-for="(s,i) of doc.sources" :key="s.source+i" @click="focus=s">依据 {{i+1}} · {{s.location}}</button>
        </div>
        <details v-if="compareTo"><summary>与 v{{selected?selected-1:item.version}} 比对</summary>
          <p>原标题与模块 · {{compareTo.title}} · {{compareTo.module}}</p><p>{{compareTo.description}}</p>
          <article v-for="change in changes" :key="change.row.id" class="box">
            <strong>{{change.action}}</strong>
            <p v-if="change.before && change.action==='已调整'">原值 · {{change.before.condition}} → {{change.before.expected}}</p>
            <p>{{change.row.condition}} → {{change.row.expected}}</p>
          </article>
          <p v-for="q in compareTo.questions" :key="q.id">原问题 · {{q.text}} · {{q.answer||'未答复'}}</p>
        </details>
        <article v-for="q of doc.questions" :key="q.id" :class="q.answer?'box':'warning'">
          <strong>{{q.text}}</strong><p>{{q.answer || '尚未处理，请补充结论与依据'}}</p>
          <button v-for="s of q.sources" :key="s.source" @click="focus=s">{{s.location}} · 查看来源</button>
        </article>
        <article v-for="(c,i) of doc.criteria" :key="c.id" class="stack box">
          <strong>标准 {{i+1}} · {{doc.confirmed?.includes(c.id)?'已核对':'待核对'}}</strong>
          <span>{{c.condition}} → {{c.expected}}</span>
          <div class="actions"><button v-for="(s,n) of c.sources" :key="s.source+n" @click="focus=s">{{s.location}} · 原件 {{n+1}}</button>
            <button v-if="!selected && item.stage==='pending' && !doc.confirmed?.includes(c.id)"
              :disabled="dirty||busy" @click="act('confirm',c.id)">确认标准 {{i+1}}</button>
          </div>
        </article>
        <div v-if="!selected && item.stage!=='archived'" class="stack">
          <p v-if="message" role="alert">{{message}}</p>
          <label v-if="item.stage==='pending'">审核意见（退回时必填）<input v-model="reason" maxlength="1000"></label>
          <p v-if="item.stage==='pending' && errors.length" class="warning">{{errors.join('。')}}</p>
          <fieldset class="actions" :disabled="dirty||busy">
            <button v-if="item.stage==='draft'" class="workflow-primary" @click="act('submit')">提交审核</button>
            <template v-if="item.stage==='pending'">
              <button :disabled="!reason.trim()" @click="act('return')">退回修改</button>
              <button class="workflow-primary" :disabled="!!errors.length" @click="act('approve')">批准版本</button>
            </template>
            <template v-if="item.stage==='approved'">
              <button @click="act('revise')">新建修订</button>
              <button @click="act('archive')">归档</button>
            </template>
          </fieldset>
        </div>
        <p v-else>历史只读</p>
        <details><summary>审核记录 · {{item.events.length}}</summary>
          <p v-for="e of item.events" :key="e.edit">{{new Date(e.recorded).toLocaleString()}} · {{labels[e.action]||e.action}} {{e.reason}} {{e.criterion?.slice(0,8)}}</p>
        </details>
      </div>
      <SourceViewer v-if="focus||doc.sources[0]" :api="api" :citation="focus||doc.sources[0]" />
    </div>
    <RequirementCoverage v-if="item.version" :api="api" :item="item" :version="selected||item.version"
      :gap="gap" :dirty="dirty" @updated="associationEdit=$event" />
  </section>
</template>
