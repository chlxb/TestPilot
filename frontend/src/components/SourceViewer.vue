<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import type { RequirementApi } from '../api/requirements'
import type { Citation, Source } from '../types/requirement'
import { pageNumber,sourceMode } from '../utils/materials'
import { latestRequest } from '../utils/requirements'

const props=defineProps<{api:RequirementApi;citation:Citation}>()
const source=ref<Source>()
const body=ref('')
const url=ref('')
const zoom=ref(false)
const error=ref(false)
const loading=ref(false)
const next=latestRequest()
const page=computed(()=>pageNumber(props.citation.location))
const mode=computed(()=>sourceMode(source.value?.kind??''))
function clear(){
  if(url.value)URL.revokeObjectURL(url.value)
  url.value=''
  body.value=''
  zoom.value=false
  source.value=undefined
}
async function load(){
  clear()
  const current=next()
  loading.value=true
  error.value=false
  try {
    const ref=props.citation
    const b=await props.api.batch(ref.batch_id,ref.version)
    if(!current())return
    const s=b.sources.find(v=>v.asset_id===ref.source)
    if(!s)throw Error()
    source.value=s
    const blob=await props.api.original(ref)
    if(!current())return
    if(sourceMode(s.kind)==='text'){
      const text=await blob.text()
      if(!current())return
      body.value=text
    }
    url.value=URL.createObjectURL(blob)
  }catch{
    if(current())error.value=true
  }finally{if(current())loading.value=false}
}
watch(()=>[props.citation.source,props.citation.version,props.citation.batch_id],load,{immediate:true})
onBeforeUnmount(()=>{next();clear()})
</script>
<template>
  <section class="stack preview" aria-label="资料原件">
    <div v-if="loading" role="status">正在核对资料…</div>
    <div v-if="error" role="alert">资料异常或暂时不可用，请检查原件。<button @click="load">重试读取</button></div>
    <template v-if="source && url">
      <h3>{{source.name}}</h3>
      <small>清单 v{{citation.version}} · {{citation.location}} · {{source.note}}</small>
      <blockquote v-if="citation.excerpt">{{citation.excerpt}}</blockquote>
      <p v-if="citation.location==='原件全文' || citation.location.includes('待') || mode==='pdf' && !page" class="hint">位置尚未细化，请核对原件。</p>
      <pre v-if="mode==='text'">{{body}}</pre>
      <template v-if="mode==='image'">
        <button @click="zoom=!zoom">{{zoom?'适应宽度':'放大图片'}}</button>
        <div class="image-scroll"><img :src="url" :alt="source.name" :class="{zoom}" @error="error=true"></div>
      </template>
      <iframe v-if="mode==='pdf'" :key="page??0" title="PDF 原件" :src="url+'#page='+(page??1)"
        referrerpolicy="no-referrer" sandbox="" />
      <p v-if="mode==='download'" class="hint">请下载后对照上述章节查看。</p>
      <a class="download" :href="url" :download="source.name">下载原件</a>
    </template>
  </section>
</template>
