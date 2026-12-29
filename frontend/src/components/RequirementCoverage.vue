<script setup lang="ts">
import { computed, watch, ref, reactive } from 'vue'
import type { RequirementApi } from '../api/requirements'
import type { Coverage, Detail, Formal, Gap } from '../types/requirement'
import { latestRequest, statuses } from '../utils/requirements'
import { projectErrorMessage } from '../api/projects'

const props=defineProps<{api:RequirementApi;item:Detail;version:number;gap?:string;dirty:boolean}>()
const emit=defineEmits<{updated:[number]}>()
const current=ref<Coverage>()
const gap=ref<Gap|''>('')
const criterion=ref('')
const filters=reactive({q:'',module:'',kind:''})
const results=ref<Formal[]>([])
const loading=ref(false)
const saving=ref(false)
const error=ref('')
const panel=ref<HTMLElement>()
const visible=computed(()=>current.value?.criteria.filter(c=>!gap.value || c.status===gap.value)??[])
const active=computed(()=>current.value?.criteria.find(c=>c.id===criterion.value))
const remaining=computed(()=>results.value.filter(c=>!active.value?.links.some(p=>p.case.case_id===c.case_id)))
const next=latestRequest()
const latestSearch=latestRequest()
async function load(){
  const valid=next()
  error.value=''
  loading.value=true
  try{
    const result=await props.api.coverage(props.item.id,props.version)
    if(valid()){
      current.value=result
      if(result.historical)gap.value=''
      if(result.counts && gap.value && !result.counts[gap.value])gap.value=''
    }
  }catch(e){
    if(valid()){current.value=undefined;error.value=projectErrorMessage(e,'暂时无法核对关联')}
  }finally{if(valid())loading.value=false}
}
async function search(){
  const valid=latestSearch()
  results.value=[]
  error.value=''
  try{
    const items=await props.api.cases({...filters})
    if(valid())results.value=items
  }catch(e){if(valid())error.value=projectErrorMessage(e,'用例搜索失败，请重试')}
}
function choose(id:string){
  criterion.value=id
  void search()
}
function filter(key:Gap|''){
  gap.value=key
  criterion.value=''
  latestSearch()
}
async function change(action:string,cid:string,row:Formal){
  const v=current.value
  if(!v || saving.value || props.dirty || v.historical)return
  if(action==='unlink' && !window.confirm('解除这条标准与所选用例的关联？'))return
  if(action==='review' && !window.confirm('已对照现行标准、步骤和预期，确认该用例继续适用？'))return
  error.value=''
  saving.value=true
  try{
    const result=await props.api.associate(props.item.id,v.version,
       {action,base:v.edit,criterion:cid,case_id:row.case_id,case_version:row.case_version})
    emit('updated',result.edit)
    await load()
    if(criterion.value)await search()
  }catch(e){error.value=projectErrorMessage(e,'关系已变化，请重新读取后再操作')}
  finally{saving.value=false}
}
watch(()=>[props.item.id,props.version,props.gap],()=>{
  filter(props.gap && Object.hasOwn(statuses,props.gap)?props.gap as Gap:'')
  void load()
  if(props.gap)queueMicrotask(()=>panel.value?.scrollIntoView({block:'start'}))
},{immediate:true})
</script>
<template>
  <section ref="panel" class="stack coverage" aria-label="标准覆盖">
    <div class="actions"><h2>标准覆盖 · v{{version}}</h2>
      <button @click="load" :disabled="loading||saving">重新核验</button></div>
    <p v-if="error" role="alert">{{error}} <button @click="load">重试</button></p>
    <p v-if="loading" role="status">正在核对脚本状态…</p>
    <template v-if="current">
      <p v-if="current.historical">只读历史 · 显示当时的关联和用例修订。</p>
      <template v-else-if="current.counts">
        <small>按已确认标准计数，同一标准只统计一次。这里显示检查准备情况。</small>
        <div class="actions">
          <button :aria-pressed="!gap" @click="filter('')">全部 {{current.counts.total}}</button>
          <button v-for="(label,key) in statuses" :key="key" :aria-pressed="gap===key"
            @click="filter(key)">{{label}} {{current.counts[key]}}</button>
        </div>
        <div v-if="current.counts.unknown" class="warning">核验暂未完成，请检查引擎后重试。</div>
      </template>
      <small v-if="dirty">草稿编辑中。请先保存，再维护当前正式版本的关联。</small>
      <article v-for="entry in visible" :key="entry.id" class="stack box">
        <div class="actions"><strong>{{entry.condition}} → {{entry.expected}}</strong>
          <small v-if="entry.status">{{statuses[entry.status]}}</small></div>
        <div v-for="pair of entry.links" :key="pair.case.case_id" class="box">
          <strong>{{pair.case.title}} · 用例修订 {{pair.case.revision}}</strong>
          <p>{{pair.case.steps}} → {{pair.case.expected}}</p>
          <p v-if="pair.review">上次核对 · 标准 r{{pair.basis.criterion_revision}} · 用例 r{{pair.basis.case.revision}} · {{pair.basis.case.expected}}</p>
          <div class="actions" v-if="!current.historical">
            <span :class="{warning:pair.reason}">{{pair.reason || '检查有效'}}</span>
            <button v-if="pair.review" :disabled="saving||dirty" @click="change('review',entry.id,pair.case)">复核适用性</button>
            <button :disabled="saving||dirty" @click="change('unlink',entry.id,pair.case)">解除关联</button>
          </div>
        </div>
        <template v-if="!current.historical">
          <button :disabled="dirty||saving" @click="choose(entry.id)">关联正式用例</button>
          <form v-if="criterion===entry.id" @submit.prevent="search" class="stack">
            <div class="actions">
              <input v-model="filters.q" aria-label="用例名称或编号" placeholder="用例名称或正式 ID">
              <input v-model="filters.module" aria-label="用例模块" placeholder="功能模块">
              <input v-model="filters.kind" aria-label="用例类型" placeholder="类型">
              <button>搜索用例</button>
              <button type="button" @click="criterion=''">收起</button>
            </div>
            <small v-if="!remaining.length">没有匹配的可添加正式用例</small>
            <div v-for="candidate in remaining" :key="candidate.case_id">
              <strong>{{candidate.title}}</strong><small> {{candidate.module}} · {{candidate.types.join('、')}} · {{candidate.case_id}}</small>
              <p>{{candidate.steps}} → {{candidate.expected}}</p>
              <button type="button" :disabled="saving||dirty" @click="change('link',entry.id,candidate)">关联此用例</button>
            </div>
          </form>
        </template>
      </article>
      <details><summary>关联历史 · {{current.history.length}}</summary>
        <p v-for="(h,i) in current.history" :key="i">{{new Date(h.recorded).toLocaleString()}} ·
          {{({link:'关联',unlink:'解除',review:'复核',inherit:'沿用'} as Record<string,string>)[h.action]}}
          {{h.basis.case.title}} · r{{h.basis.case.revision}} · {{h.basis.case.expected}}</p>
      </details>
    </template>
  </section>
</template>
