<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import type { RequirementApi } from '../api/requirements'
import type { Batch, Limits } from '../types/requirement'
import { incoming, plain, upload, validate, type Incoming } from '../utils/materials'
import { projectErrorMessage } from '../api/projects'

const props=defineProps<{api:RequirementApi;limits:Limits;batch?:Batch}>()
const emit=defineEmits<{ dirty:[boolean]; saved:[Batch] }>()
const title=ref(props.batch?.title??'')
const origin=ref(props.batch?.origin??'')
const chat=ref('')
const rows=ref<Incoming[]>([])
const busy=ref(false)
const error=ref('')
let key=''
const validation=computed(()=>validate(rows.value,props.limits))
watch([title,origin,chat,()=>rows.value.map(x=>[x.file,x.note,x.replaces])],()=>{
  key=''
  emit('dirty',true)
},{flush:'sync'})
function add(files:FileList|null) {
  if(files && !busy.value)rows.value.push(...Array.from(files,incomingFile=>incoming(incomingFile)))
}
function paste(e:ClipboardEvent) {
  if(e.clipboardData?.files.length){
    e.preventDefault()
    add(e.clipboardData.files)
  }
}
function addText(){
  if(!chat.value.trim())return
  rows.value.push(plain(chat.value))
  chat.value=''
}
async function save(){
  if(busy.value)return
  addText()
  error.value=validation.value.problem
  if(error.value)return
  busy.value=true
  key ||= crypto.randomUUID()
  try {
    const result=await upload(props.api,rows.value,key,title.value,origin.value,props.batch)
    emit('dirty',false)
    emit('saved',result)
  }catch(e){
    error.value=projectErrorMessage(e,'保存中断，保留了已选资料，请重试')
  }finally{busy.value=false}
}
</script>
<template>
  <form class="stack" @submit.prevent="save" @paste="paste" @dragover.prevent @drop.prevent="add($event.dataTransfer?.files??null)">
    <fieldset class="stack" :disabled="busy">
      <h2>{{batch?'补充资料':'录入原始资料'}}</h2>
      <div class="fields">
        <label>批次标题（可选）<input v-model="title" maxlength="250" placeholder="例如 订单导出调整"></label>
        <label>来源编号或链接（可选）<input v-model="origin" maxlength="1000" placeholder="聊天日期、工单号或文档链接"></label>
      </div>
      <label>聊天记录或补充说明<textarea v-model="chat" placeholder="直接粘贴文字或截图，也可把文件拖到这里。"/></label>
      <div class="actions">
        <button type="button" :disabled="!chat.trim()" @click="addText">添加这段文字</button>
        <label class="upload">选择文档或截图<input type="file" multiple accept=".md,.txt,.pdf,.docx,.png,.jpg,.jpeg"
          @change="add(($event.target as HTMLInputElement).files);($event.target as HTMLInputElement).value=''"></label>
      </div>
      <small>支持 {{ limits.formats.filter(x=>x!=='text').join('、') }}。每次最多 {{limits.count}} 项，每项 {{limits.size/1048576}} MiB，共 {{limits.total/1048576}} MiB。</small>
      <article v-for="(x,i) in rows" :key="i" class="box stack">
        <div class="actions"><strong>{{i+1}}. {{x.file.name}}</strong><small>{{x.file.size}} 字节 · {{x.status}}</small>
          <button type="button" @click="rows.splice(i,1)">移除</button></div>
        <div v-if="validation.errors[i]" role="alert">{{validation.errors[i]}}</div>
        <div class="fields">
          <label>资料说明<input v-model="x.note" maxlength="1000"></label>
          <label v-if="batch">资料用途<select v-model="x.replaces">
            <option :value="undefined">追加资料</option>
            <option v-for="(s,n) in batch.sources" :key="s.id" :value="s.id">更正第 {{n+1}} 项 · {{s.name}}</option>
          </select></label>
        </div>
      </article>
      <p v-if="error" role="alert">{{error}}</p>
      <div class="actions"><button class="workflow-primary" type="submit">{{busy?'保存中…':error?'重试保存':'保存资料'}}</button>
      <small>保存后可继续补传，或复制整理指令。</small></div>
    </fieldset>
  </form>
</template>
