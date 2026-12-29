<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { RequirementApi } from '../api/requirements'
import type { Batch, Citation, Detail, Draft } from '../types/requirement'
import { blank, editable, reference, newRule, moveRule, removeRule } from '../utils/requirements'
import { projectErrorMessage } from '../api/projects'
import SourceViewer from './SourceViewer.vue'

const props=defineProps<{api:RequirementApi;batches:Batch[];detail?:Detail;batch?:Batch}>()
const emit=defineEmits<{dirty:[boolean];saved:[string];split:[string]}>()
const doc=ref<Draft>(props.detail?.draft ? editable(props.detail.draft):blank(props.batch!))
const editableNow=computed(()=>!props.detail || !!props.detail.draft)
const working=ref(false)
const message=ref('')
const original=ref(JSON.stringify(doc.value))
const changed=computed(()=>original.value!==JSON.stringify(doc.value))
const focus=ref<Citation>(doc.value.sources[0])
const latest=ref<Detail>()
const available=computed(()=>props.batches.flatMap(b=>b.sources.map(s=>({
  label:(b.title||'资料')+' · v'+b.version+' · '+s.name, citation:reference(b,s.asset_id)
}))))
const selection=ref(0)
const ids=computed(()=>doc.value.sources.map(x=>x.source))
const anchors=computed(()=>[doc.value,...doc.value.criteria,...doc.value.questions])
function describe(s:Citation){
  return available.value.find(a=>a.citation.source===s.source && a.citation.version===s.version)?.label
    || '历史资料 v'+s.version+' · '+s.source.slice(0,8)
}
function cite(target:Citation[],ref:Citation){
  const entry={...ref}
  target.push(entry)
  focus.value=entry
}
function addQuestion(){
  doc.value.questions.push({id:crypto.randomUUID(),text:'',answer:'',affected:[],sources:[{...focus.value}]})
}
function addSource(){
  const ref=available.value[selection.value]?.citation
  if(ref)cite(doc.value.sources,ref)
}
function markChange(){emit('dirty',changed.value)}
watch(doc,markChange,{deep:true,flush:'sync'})
async function save(){
  working.value=true
  message.value=''
  const record=props.detail
  try{
    const data=editable(doc.value)
    const item=record?await props.api.save(record.id,record.edit,data):await props.api.create(data)
    dirtySaved()
    emit('saved',item.id)
  }catch(e){
    message.value=projectErrorMessage(e,'请检查问题、标题、标准和资料引用，保留当前输入供重试。')
    if(record && (e as {response?:{status:number}}).response?.status===409){
      try{ latest.value=await props.api.detail(record.id) }
      catch { message.value+=' 无法读取新版本，请稍后再试。' }
    }
  }finally{working.value=false}
}
function dirtySaved(){original.value=JSON.stringify(doc.value);emit('dirty',false)}
function split(){
  if(props.batch)emit('split',props.batch.id)
}
</script>
<template>
  <div class="columns">
    <aside class="stack">
      <h2>对照资料</h2>
      <div class="actions">
        <button v-for="(s,i) in doc.sources" :key="s.source+i" @click="focus=s"
          :aria-pressed="s.source===focus?.source">{{describe(s)}}</button>
      </div>
      <SourceViewer v-if="focus?.source" :api="api" :citation="focus" />
    </aside>
    <form class="stack" @submit.prevent="save">
      <fieldset class="stack" :disabled="working">
        <h2>需求草稿</h2>
        <label>需求标题<input v-model="doc.title" maxlength="250" placeholder="一项可以独立验收的变更"></label>
        <div class="fields">
          <label>功能模块<input v-model="doc.module" maxlength="100"></label>
          <label>来源编号或链接<input v-model="doc.origin" maxlength="1000"></label>
        </div>
        <label>业务描述<textarea v-model="doc.description" maxlength="16000" /></label>
        <div class="actions">
          <h3>验收标准</h3>
          <button type="button" @click="newRule(doc)">添加标准</button>
        </div>
        <article v-for="(c,i) in doc.criteria" :key="c.id" class="box stack">
          <div class="actions"><strong>标准 {{i+1}}</strong>
            <button type="button" :disabled="!i" @click="moveRule(doc.criteria,i,-1)">上移</button>
            <button type="button" :disabled="i===doc.criteria.length-1" @click="moveRule(doc.criteria,i,1)">下移</button>
            <button type="button" @click="removeRule(doc,c.id)">移除标准</button>
          </div>
          <label>触发条件<input v-model="c.condition" maxlength="3000"></label>
          <label>可观察的预期<textarea v-model="c.expected" maxlength="3000" /></label>
          <div class="actions"><button type="button" v-for="ref of c.sources" :key="ref.source+ref.location" @click="focus=ref">{{ref.location}}</button></div>
        </article>
        <div class="actions"><h3>待确认问题</h3><button type="button" @click="addQuestion">添加问题</button></div>
        <article v-for="(q,i) in doc.questions" :key="q.id" class="box stack">
          <label>问题 {{i+1}}<input v-model="q.text" required maxlength="3000"></label>
          <label>处理结论与依据<textarea v-model="q.answer" maxlength="3000" placeholder="未确认时留空"/></label>
          <div class="actions"><small>影响范围（默认全部）</small>
            <label class="toggle" v-for="(c,n) in doc.criteria" :key="c.id">
              <input v-model="q.affected" type="checkbox" :value="c.id">标准 {{n+1}}
            </label>
          </div>
          <div class="actions"><button type="button" v-for="s in q.sources" :key="s.source" @click="focus=s">{{describe(s)}} · {{s.location}}</button>
            <button type="button" @click="doc.questions.splice(i,1)">移除问题</button>
          </div>
        </article>
        <h3>证据位置</h3>
        <div class="actions">
          <select aria-label="选择补充资料" v-model="selection">
            <option v-for="(s,i) in available" :key="s.citation.source" :value="i">{{s.label}}</option>
          </select>
          <button type="button" @click="addSource">追加到需求</button>
        </div>
        <details class="box" v-for="(part,i) of anchors" :key="'id' in part?part.id:'main'">
          <summary>{{!i?'需求整体':i<=doc.criteria.length?'标准 '+i:'问题 '+(i-doc.criteria.length)}} · {{part.sources.length}} 处引用</summary>
          <div class="stack" v-for="(s,k) in part.sources" :key="s.source+k">
            <button type="button" @click="focus=s">{{describe(s)}}</button>
            <label>段落、页码或区域<input v-model="s.location" required maxlength="500"></label>
            <label>原文摘录<input v-model="s.excerpt" maxlength="2000"></label>
            <button type="button" :disabled="!i && part.sources.length===1" @click="part.sources.splice(k,1)">解除此处引用</button>
          </div>
          <button v-if="i" type="button" @click="cite(part.sources,focus)">引用对照中的原件</button>
        </details>
        <div v-if="message" role="alert">{{message}}</div>
        <div v-if="latest" class="box">
          <h3>服务器当前内容 · 编辑序号 {{latest.edit}}</h3>
          <p>{{(latest.draft||latest.live)?.title}} · {{(latest.draft||latest.live)?.description}}</p>
          <ol><li v-for="entry in (latest.draft||latest.live)?.criteria" :key="entry.id">{{entry.condition}} → {{entry.expected}}</li></ol>
          <small>输入已保留，复制需要的内容后再刷新。</small>
        </div>
        <div class="actions">
          <button type="submit" class="workflow-primary" :disabled="!!detail && !changed">{{working?'保存中…':'保存草稿'}}</button>
          <button v-if="batch" type="button" @click="split">再拆一条</button>
        </div>
      </fieldset>
    </form>
  </div>
</template>
