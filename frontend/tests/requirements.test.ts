import test from 'node:test'
import assert from 'node:assert/strict'
import type {AxiosInstance} from 'axios'
import { requirementApi } from '../src/api/requirements.ts'
import { latestRequest,matches } from '../src/utils/requirements.ts'
import type { Requirement } from '../src/types/requirement.ts'
import {pages,resources} from '../src/router/navigation.ts'

test('需求管理复用导航和项目范围的 HTTP', async()=>{
  const page=pages.find(p=>p.name==='requirements')!
  assert.ok(resources.includes(page))
  assert.equal(page.path,'/assets/requirements')
  const calls:string[]=[]
  const client={get:async (url:string)=>{calls.push(url);return {data:[]}}} as unknown as AxiosInstance
  const api=requirementApi(client,'p')
  await api.list({});await api.batches();await api.detail('r')
  assert.deepEqual(calls,['/projects/p/requirements','/projects/p/requirement-batches','/projects/p/requirements/r'])
})

test('查询保留模块和状态，旧项目响应失效',()=>{
  const start=latestRequest()
  const first=start(),second=start()
  assert.ok(!first() && second())
  const row={stage:'pending',title:'导出订单',module:'订单',number:'REQ-0001'} as Requirement
  assert.ok(matches(row,'req-','订单','pending'))
  assert.ok(!matches(row,'导出','订单','draft'))
  assert.ok(!matches(row,'导出','账户','pending'))
  assert.ok(!matches({...row,stage:'archived'},'','',''))
})


test('需求入口指向独立页面，详情和筛选可刷新，项目切换可取消',async()=>{
  const {readFileSync}=await import('node:fs')
  const view=(s:string)=>readFileSync(new URL('../src/'+s,import.meta.url),'utf8')
  assert.match(view('router/index.ts'),/page.name === 'requirements' \? RequirementManagement/)
  assert.match(view('views/RequirementManagement.vue'),/v-if="!projects.current"/)
  const src=view('components/RequirementWorkspace.vue')
  assert.match(src,/api.detail\(rid.value\)/)
  assert.match(src,/route.fullPath/)
  assert.match(src,/guardSelection\(allowLeave\)/)
  assert.match(src,/role="alert"/)
  assert.match(src,/暂无需求/)
  assert.match(src,/current\(\)/)
})


import {incoming, plain, upload, validate} from '../src/utils/materials.ts'
import type {RequirementApi} from '../src/api/requirements.ts'

test('混合上传逐项保留、重试采用原标识且发布次序固定',async()=>{
  const limits={count:3,size:6,total:8,formats:['text','png']}
  const rows=[plain('好'),incoming(new File(['12'],'a.png')),incoming(new File(['x'],'x.xls'))]
  assert.equal(validate(rows,limits).errors[2],'格式不支持')
  rows.pop()
  assert.equal(validate(rows,limits).problem,'')
  assert.ok(validate([...rows,plain('1234')],limits).problem)
  assert.ok(validate([plain('1234567')],limits).errors[0])
  let fail=true
  const keys:string[]=[]
  const api={
    prepare:async({request_id,items}:{request_id:string;items:{digest:string}[]})=>{
      keys.push(request_id);assert.equal(items[0].digest.length,64);return {uploads:[{asset_id:'a'},{asset_id:'b'}]}
    },
    send:async(_k:string,id:string)=>{if(fail&&id==='b')throw Error('offline')},
    publish:async()=>({id:'saved'}),
  } as unknown as RequirementApi
  await assert.rejects(upload(api,rows,'same','',''))
  assert.deepEqual(rows.map(x=>x.status),['已上传','待重试'])
  fail=false
  assert.equal((await upload(api,rows,'same','','')).id,'saved')
  assert.deepEqual(keys,['same','same'])
})


import { pageNumber, sourceMode } from '../src/utils/materials.ts'
import { reference } from '../src/utils/requirements.ts'
import type { Batch } from '../src/types/requirement.ts'
test('引用保持版本和位置，原件经 HTTP 定向读取',async()=>{
  assert.equal(pageNumber('第 12 页，右上角'),12)
  assert.equal(pageNumber('仅有章节'),null)
  assert.equal(sourceMode('docx'),'download')
  assert.equal(sourceMode('md'),'text')
  assert.equal(sourceMode('png'),'image')
  const calls:string[]=[]
  const client={get:async(url:string)=>{calls.push(url);return {data:new Blob(['<script>'])}}} as unknown as AxiosInstance
  const ref=reference({id:'b',version:1} as Batch,'a','章节 A')
  assert.equal(await (await requirementApi(client,'p').original(ref)).text(),'<script>')
  assert.deepEqual(calls,['/projects/p/requirement-batches/b/versions/1/sources/a'])
})


test('对话交接只复制指令并读取版本化清单，支持重试及建议取舍',async()=>{
  const calls:string[]=[]
  const client={get:async(url:string)=>{calls.push(url);return {data:{}}},post:async(url:string)=>{calls.push(url);return {data:{}}}} as unknown as AxiosInstance
  const api=requirementApi(client,'p')
  await api.handoff({id:'b',version:3} as Batch)
  await api.history('b')
  assert.equal(calls.length,2)
  assert.ok(calls[0].endsWith('drafting/3'))
  await api.decide('b','s',{action:'ignore'})
  assert.ok(calls[2].endsWith('/suggestions/s'))
})


import {editable, blank, moveRule, newRule, removeRule} from '../src/utils/requirements.ts'
test('人工拆分、删除与排序不会写回同源稿，过期版本冲突保留输入',async()=>{
  const b={id:'b',version:1,origin:'',sources:[{asset_id:'a'}]} as Batch
  const a=blank(b),other=blank(b)
  newRule(a);newRule(a)
  const keys=a.criteria.map(x=>x.id)
  moveRule(a.criteria,1,-1)
  assert.deepEqual(a.criteria.map(x=>x.id),keys.slice().reverse())
  a.questions.push({id:'x',text:'？',answer:'',affected:keys,sources:[]})
  removeRule(a,keys[0])
  assert.equal(a.questions[0].affected.length,1)
  assert.deepEqual(other.criteria,[])
  const draft=editable(a)
  draft.title='人工编辑'
  const api=requirementApi({put:async()=>{throw Error('409')}} as unknown as AxiosInstance,'p')
  await assert.rejects(api.save('r',1,draft))
  assert.equal(draft.title,'人工编辑')
  assert.ok(!a.title)
})


import {compareVersions,blockers} from '../src/utils/requirements.ts'
test('审核准确呈现新增、变化、移除与问题阻塞',()=>{
  const batch={id:'b',version:1,origin:'',sources:[{asset_id:'a'}]} as Batch
  const one=blank(batch)
  one.title='导出';one.module='订单';one.description='导出订单'
  newRule(one);newRule(one)
  one.criteria[1].expected='30'
  const next=editable(one)
  next.criteria.shift()
  next.criteria[0].expected='50'
  newRule(next)
  assert.deepEqual(compareVersions(next,one).map(x=>x.action),['已调整','新增','已移除'])
  assert.ok(blockers(next).length)
  next.confirmed=next.criteria.map(x=>x.id)
  next.questions.push({id:'q',text:'范围?',answer:'',sources:[],affected:[]})
  assert.ok(blockers(next).length)
  next.questions[0].answer='全部'
  assert.equal(blockers(next).length,0)
})


test('版本覆盖查询、复核和解除以标准和最新编辑序号提交',async()=>{
  const sent:{url:string;payload:unknown}[]=[]
  const api=requirementApi({get:async(url:string)=>({data:{version:2,edit:7,historical:false,criteria:[],history:[]}}),
    post:async(url:string,payload:unknown)=>{sent.push({url,payload});return {data:{edit:sent.length+7}}}} as unknown as AxiosInstance,'p')
  let version=(await api.coverage('r',2)).edit
  for(const action of ['link','review','unlink']){
    const response=await api.associate('r',2,{base:version,action,case_id:'x',criterion:'criterion',case_version:2})
    version=response.edit
  }
  assert.ok(sent.every(x=>x.url==='/projects/p/requirements/r/versions/2/coverage'))
  assert.deepEqual(sent.map(x=>(x.payload as {base:number}).base),[7,8,9])
})
