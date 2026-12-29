<script setup lang="ts">
function uniqueKey(){return crypto.randomUUID()}
import { computed, onBeforeUnmount, watch, reactive, ref } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { useProject } from '../stores/project'
import { createClient } from '../api/client'
import { reference } from '../utils/requirements'
import RequirementHandoff from './RequirementHandoff.vue'
import SourceViewer from './SourceViewer.vue'
import RequirementReview from './RequirementReview.vue'
import RequirementEditor from './RequirementEditor.vue'
import MaterialForm from './MaterialForm.vue'
import { config } from '../config'
import { requirementApi } from '../api/requirements'
import type { Batch, Citation, Detail, Limits, Requirement, Gap } from '../types/requirement'
import { latestRequest, stages, statuses, matches } from '../utils/requirements'
import { projectErrorMessage } from '../api/projects'

const props=defineProps<{pid:string}>()
const project=useProject()
const route=useRoute()
const router=useRouter()
const api=requirementApi(createClient(config),props.pid)
const batches=ref<Batch[]>([])
const records=ref<Requirement[]>([])
const limits=ref<Limits>()
const selected=ref<Detail>()
const sourceIndex=ref(0)
const focusSource=ref<Citation>()
const previous=ref<Batch>()
function openSaved(id:string){
  dirty.value=false
  if(rid.value===id)void refresh()
  else void go({requirement:id})
}
function saved(b:Batch){
  dirty.value=false
  void go({batch:b.id})
}
const error=ref('')
const busy=ref(false)
const dirty=ref(false)
const filters=reactive({q:'',module:'',stage:'',gap:'' as Gap|''})
const modules=computed(()=>[...new Set(records.value.map(r=>r.module).filter(Boolean))])
const rows=computed(()=>records.value.filter(x=>matches(x,filters.q,filters.module,filters.stage)
  && (!filters.gap || x.coverage?.[filters.gap])))
const bid=computed(()=>String(route.query.batch??''))
const rid=computed(()=>String(route.query.requirement??''))
const batch=computed(()=>previous.value??batches.value.find(b=>b.id===bid.value))
const next=latestRequest()
function allowLeave(){
  if(!dirty.value) return true
  if(!window.confirm('有未保存的内容。确认放弃并离开？如需保存，请取消后先保存。'))return false
  dirty.value=false
  return true
}
onBeforeRouteLeave(allowLeave)
onBeforeRouteUpdate(allowLeave)
const unsubscribe=project.guardSelection(allowLeave)
onBeforeUnmount(()=>{ unsubscribe();next() })
async function refresh(){
  if (!allowLeave()) return
  const current=next()
  sourceIndex.value=0
  focusSource.value=undefined
  previous.value=undefined
  selected.value=undefined
  busy.value=true
  error.value=''
  try {
    const [data,items,detail,history]=await Promise.all([api.batches(),api.list({stage:filters.stage}),
      rid.value ? api.detail(rid.value) : undefined,
      bid.value && route.query.version ? api.batch(bid.value,Number(route.query.version)) : undefined])
    if(current())previous.value=history
    if(current()) selected.value=detail
    if(!current())return
    batches.value=data.items
    limits.value=data.limits
    records.value=items
  }catch(e){if(current()) error.value=projectErrorMessage(e,'需求加载失败，请重试')}
  finally{if(current())busy.value=false}
}
function go(query:Record<string,string>={}){
  return router.push({name:'requirements',query:{project:props.pid,...query}})
}
watch(()=>[route.fullPath,filters.stage],refresh,{immediate:true})
</script>
<template>
  <header class="workflow-heading"><h1>需求管理</h1>
    <div class="actions"><button @click="refresh" :disabled="busy">刷新</button>
    <button class="workflow-primary" @click="go({new:'1'})">新建需求</button></div>
  </header>
  <div v-if="error" role="alert">{{ error }} <button @click="refresh">重试</button></div>
  <p v-if="busy" role="status">正在读取项目资料…</p>
  <div v-if="route.query.new || bid || rid" class="workflow-panel workflow-content">
    <button @click="go()">返回列表</button>
    <p v-if="route.query.project && route.query.project!==pid">链接属于其他项目，请核对当前项目。</p>
    <MaterialForm v-else-if="route.query.new && limits" :key="bid+'new'" :api="api" :limits="limits" :batch="batch"
       @dirty="dirty=$event" @saved="saved" />
    <RequirementEditor v-else-if="batch && route.query.manual" :key="String(route.fullPath)"
      :api="api" :batches="batches" :batch="batch" @dirty="dirty=$event" @saved="openSaved"
      @split="go({manual:uniqueKey(),batch:$event})" />
    <div v-else-if="batch" class="stack"><h2>{{batch.title || '未命名资料'}}</h2>
      <small>{{batch.origin}} · 清单 v{{batch.version}}</small>
      <div class="actions">
        <button v-if="!previous" @click="go({batch:batch.id,new:'1'})">补充资料</button>
        <button v-if="batch.version>1 || previous" @click="go({batch:batch.id,version:String(Math.max(batch.version-1,1))})">上个版本</button>
        <button v-if="previous" @click="go({batch:batch.id})">回到当前</button>
      </div>
      <div class="columns">
        <div>
          <div class="actions"><button v-for="(src,i) in batch.sources" :key="src.asset_id"
            :aria-pressed="i===sourceIndex" @click="sourceIndex=i;focusSource=undefined">{{i+1}} · {{src.name}}</button></div>
          <SourceViewer v-if="batch.sources[sourceIndex]" :api="api"
            :citation="focusSource??reference(batch,batch.sources[sourceIndex].asset_id)" />
        </div>
        <RequirementHandoff v-if="!previous" :key="batch.id+batch.version" :api="api" :batch="batch" :records="records"
          @inspect="focusSource=$event" @manual="go({manual:'1',batch:batch.id})"
          @open="go({requirement:$event})" />
      </div>
    </div>
    <template v-if="selected && !route.query.new && !bid && (!route.query.project || route.query.project===pid)">
      <h2>{{selected.number}} · {{selected.title}}</h2>
      <p>{{selected.module}} · {{stages[selected.stage]}} · {{selected.open_questions}} 个待确认问题</p>
      <RequirementEditor v-if="selected.draft" :key="selected.id+'-'+selected.edit"
        :api="api" :detail="selected" :batches="batches" @dirty="dirty=$event" @saved="openSaved" />
      <RequirementReview :key="selected.id+':'+selected.edit" :api="api" :item="selected" :dirty="dirty" :gap="String(route.query.gap||'')" @updated="refresh" />
    </template>
  </div>
  <template v-else>
    <section v-if="batches.length" class="workflow-panel">
      <div class="workflow-toolbar"><h2>原始资料</h2></div>
      <div class="batch-strip">
        <button v-for="b in batches" :key="b.id" @click="go({batch:b.id})">
          <strong>{{ b.title || b.sources[0]?.name }}</strong>
          <span>第 {{ b.version }} 版 · {{ b.sources.length }} 份资料</span>
        </button>
      </div>
    </section>
    <section class="workflow-panel workflow-content">
      <div class="actions">
        <input v-model="filters.q" type="search" aria-label="搜索需求" placeholder="搜索标题或编号">
        <select v-model="filters.module" aria-label="按模块筛选"><option value="">全部模块</option><option v-for="s in modules" :key="s">{{s}}</option></select>
        <select v-model="filters.stage" aria-label="按状态筛选"><option value="">活跃需求</option>
          <option v-for="(label,key) in stages" :key="key" :value="key">{{label}}</option></select>
        <select v-model="filters.gap" aria-label="检查缺口"><option value="">全部准备状态</option>
          <option v-for="(label,key) in statuses" :key="key" :value="key">{{label}}</option></select>
      </div>
      <p v-if="!busy && !error && !rows.length">{{ records.length ? '没有符合条件的需求' : '暂无需求，可先粘贴聊天或上传资料。' }}</p>
      <div v-for="r of rows" :key="r.id" class="req-row">
        <div><small>{{ r.number }} · {{r.module || '待分类'}}</small>
          <h3><button class="plain" @click="go({requirement:r.id})">{{ r.title || '未命名需求' }}</button></h3>
          <small>{{new Date(r.updated).toLocaleString()}}</small></div>
        <div>{{stages[r.stage]}} · {{r.version ? '已确认 v'+r.version:'首版待确认'}}<br>{{r.open_questions}} 个未解决问题</div>
        <div v-if="r.coverage" class="actions">
          <button v-for="(label,key) in statuses" :key="key" v-show="r.coverage[key]"
            @click="go({requirement:r.id,gap:key})">{{label}} {{r.coverage[key]}} / {{r.coverage.total}}</button>
        </div>
        <small v-else>{{r.stage==='archived'?'历史只读':'待确认'}}</small>
      </div>
    </section>
  </template>
</template>
