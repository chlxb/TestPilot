<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { RequirementApi } from '../api/requirements'
import type { Batch, Submission, Requirement, Proposal, Detail, Draft, Citation } from '../types/requirement'
import { latestRequest, editable } from '../utils/requirements'
import { projectErrorMessage } from '../api/projects'

const props=defineProps<{api:RequirementApi;batch:Batch;records:Requirement[]}>()
const emit=defineEmits<{open:[string]; inspect:[Citation]; manual:[]; dirty:[boolean]}>()
const instruction=ref('')
const copied=ref(false)
const history=ref<Submission[]>([])
const error=ref('')
const target=ref('')
const active=ref<Proposal>()
const detail=ref<Detail>()
const working=ref(false)
const next=latestRequest()
const fields=['title','module','description','sources','criteria','questions'] as const
const names={title:'标题',module:'模块',description:'功能描述',sources:'依据',criteria:'验收标准',questions:'问题与答复'}
const result=computed(()=>detail.value?.draft||detail.value?.live)
const chosen=ref<string[]>([])
const batchName=(aid:string)=>props.batch.sources.find(s=>s.asset_id===aid)?.name
const baseline=computed(()=>history.value.flatMap(x=>x.items).find(x=>x.key===active.value?.key && x.id!==active.value?.id && x.state!=='pending')?.document)
function show(doc:Draft|undefined,key:typeof fields[number]){
  if(!doc)return '—'
  const value=doc[key]
  if(typeof value==='string')return value||'（空）'
  if(key==='sources')return doc.sources.map(s=>s.location+' · '+(batchName(s.source)||s.source)).join('；')
  if(key==='criteria')return doc.criteria.map(c=>c.condition+' → '+c.expected).join('\n')||'无'
  return doc.questions.map(q=>q.text+' '+q.answer).join('\n')||'无'
}
async function reload(){
  if(working.value)return
  const current=next()
  error.value=''
  copied.value=false
  try{
    const [a,b]=await Promise.all([props.api.handoff(props.batch),props.api.history(props.batch.id)])
    if(current()){instruction.value=a.instruction;history.value=b}
  }catch(e){if(current())error.value=projectErrorMessage(e,'整理记录读取失败，请重试')}
}
watch(()=>[props.batch.id,props.batch.version],reload,{immediate:true})
async function copy(){
  try{await navigator.clipboard.writeText(instruction.value);copied.value=true}
  catch{error.value='请在下方选中指令，手动复制到当前对话。'}
}
async function compare(item:Proposal,rid:string){
  const current=next()
  target.value=rid
  active.value=item
  chosen.value=[]
  detail.value=undefined
  error.value=''
  if(!rid)return
  try{
    const data=await props.api.detail(rid)
    if(current())detail.value=data
  }catch(e){if(current())error.value=projectErrorMessage(e,'请重新核对目标需求')}
}
async function decide(item:Proposal,action:string){
  const rid=target.value
  if(working.value || action==='accept' && rid && !detail.value)return
  working.value=true
  error.value=''
  try{
    const doc=editable(result.value??item.document)
    for(const key of fields){
      if(chosen.value.includes(key))Object.assign(doc,{[key]:item.document[key]})
    }
    const response=await props.api.decide(props.batch.id,item.id,action==='ignore'?{action}:
         {action,document:doc,target:rid||null,base:detail.value?.edit??0})
    active.value=undefined
    if(response.rid && action==='accept')emit('open',response.rid)
    else { working.value=false;await reload() }
  }catch(e){error.value=projectErrorMessage(e,'处理失败，请重试')}
  finally{working.value=false}
}
</script>
<template>
  <section class="stack">
    <h2>整理成需求</h2>
    <div class="actions">
      <button class="workflow-primary" @click="copy" :disabled="!instruction">复制整理指令</button>
      <button @click="reload" :disabled="working">刷新建议</button>
      <button @click="emit('manual')">手工拆分</button>
    </div>
    <small role="status">{{copied?'已复制。':''}}将指令发给当前对话里的 Codex，回传后刷新建议。</small>
    <details :open="!!error"><summary>查看整理指令</summary>
      <textarea aria-label="整理指令" readonly :value="instruction" @focus="($event.target as HTMLTextAreaElement).select()" />
    </details>
    <div v-if="error" role="alert">{{error}} <button @click="reload">重试</button></div>
    <details v-for="(submission,i) in history" :key="submission.id" :open="i===0" class="box">
      <summary>整理记录 · v{{submission.version}} · {{submission.items.length}} 项 · {{new Date(submission.created).toLocaleString()}}</summary>
      <p v-if="submission.stale">资料已更新，请用最新版本重新整理。</p>
      <small v-for="r in submission.readings" :key="r.source" class="reading">
        {{batchName(r.source)||r.source}} · {{r.status==='read'?'已读':r.status==='partial'?'部分可读':'未读'}} {{r.reason}}
      </small>
      <p v-if="!submission.items.length">没有新增建议，请核对已存在的草稿或补充可读资料。</p>
      <article v-for="item in submission.items" :key="item.id" class="stack box">
        <h3>{{item.document.title}}</h3>
        <p>{{item.document.description}}</p>
        <div v-for="q in item.document.questions" :key="q.id" class="warning">待确认 · {{q.text}}</div>
        <div class="actions"><button v-for="s in item.document.sources" :key="s.source+s.location" @click="emit('inspect',s)">对照 {{s.location}}</button></div>
        <button v-if="item.rid" @click="emit('open',item.rid)">打开需求审核</button>
        <small v-if="item.state==='ignore'">已忽略</small>
        <template v-if="item.state==='pending' && !submission.stale">
          <button @click="compare(item,item.rid??'')">比对整理建议</button>
          <template v-if="active?.id===item.id">
            <label v-if="!item.rid">归入需求<select :value="target" @change="compare(item,($event.target as HTMLSelectElement).value)">
              <option value="">新建独立草稿</option><option v-for="r in records" :key="r.id" :value="r.id">{{r.number}} {{r.title}}</option>
            </select></label>
            <small v-if="target">勾选要替换的栏目。未勾选部分保留人工现值。替换整组时请核对手工删改项。</small>
            <div v-for="field in fields" :key="field" class="merge">
              <label class="toggle"><input v-if="target" v-model="chosen" type="checkbox" :value="field">{{names[field]}}</label>
              <div v-if="target"><small>原建议</small><p>{{show(baseline,field)}}</p><small>人工现值</small><p>{{show(result??undefined,field)}}</p></div>
              <small>本次建议</small><p>{{show(item.document,field)}}</p>
            </div>
            <div class="actions"><button @click="decide(item,'ignore')" :disabled="working">忽略建议</button>
              <button class="workflow-primary" :disabled="working || !!target && (!detail || !chosen.length)"
                @click="decide(item,'accept')">{{target?'采纳勾选项':'创建独立草稿'}}</button></div>
          </template>
        </template>
      </article>
    </details>
  </section>
</template>
