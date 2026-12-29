import test from 'node:test'
import assert from 'node:assert/strict'
import { createClient } from '../src/api/client.ts'
import { createCaseApi } from '../src/api/cases.ts'
import { createTaskApi, taskError } from '../src/api/tasks.ts'
import { effectScope, ref } from 'vue'
import { useTaskFeed } from '../src/composables/useTaskFeed.ts'
import type { TestTask } from '../src/types/task.ts'

test('任务与报告客户端使用项目范围 HTTP 接口', async () => {
  const client = createClient({ baseUrl:'/api', timeout:500 })
  const api = createTaskApi(client)
  const calls:string[] = []
  client.defaults.adapter = async config => {
    if (config.url?.endsWith('/test-tasks') && config.method === 'post') assert.equal(JSON.parse(config.data).headed, true)
    calls.push(`${config.method} ${client.getUri(config)}`)
    return {data:{},status:200,config,headers:{},statusText:''}
  }
  await api.list('p'); await api.get('p','t')
  await api.create('p',{request_id:'r',configuration_id:'c',name:'explore',mode:'explore',page_limit:1,headed:true})
  await api.cancel('p','t'); await api.rerun('p','t','r2')
  await api.reports('p'); await api.report('p','t')
  await createCaseApi(client).list('p')
  assert.deepEqual(calls,[
    'get /api/projects/p/test-tasks','get /api/projects/p/test-tasks/t','post /api/projects/p/test-tasks',
    'post /api/projects/p/test-tasks/t/cancel','post /api/projects/p/test-tasks/t/rerun',
    'get /api/projects/p/test-reports','get /api/projects/p/test-reports/t',
    'get /api/projects/p/test-cases',
  ])
  assert.equal(api.artifactUrl('p','t','a'),'/api/projects/p/test-reports/t/artifacts/a')
  assert.match(taskError({isAxiosError:true,response:{status:422}}),/探索页数/)
})

test('项目切换时迟到任务响应不能覆盖当前项目', async () => {
  const project=ref<string|null>('one'), selected=ref<string|null>(null)
  let resolve!: (items:TestTask[]) => void
  const first={id:'one',project_id:'one'} as TestTask
  const second={id:'two',project_id:'two'} as TestTask
  const scope=effectScope()
  const feed=scope.run(()=>useTaskFeed(project,selected,
    (pid)=>pid==='one'?new Promise(r=>resolve=r):Promise.resolve([second]),
    async()=>second,()=>false))!
  project.value='two'
  await Promise.resolve(); await Promise.resolve()
  resolve([first])
  await Promise.resolve(); await Promise.resolve()
  assert.deepEqual(feed.records.value,[second])
  scope.stop()
})


test('评审版本与关联引用限定在选择的项目内', async () => {
  const client = createClient({ baseUrl:'/api', timeout:500 })
  const calls:string[] = []
  client.defaults.adapter = async config => {
    calls.push(client.getUri(config))
    if (config.method === 'put') assert.deepEqual(JSON.parse(config.data), {case_version:2, verification_id:'key'})
    if (config.method === 'post') assert.equal(JSON.parse(config.data).version, 3)
    return {data:{},status:200,config,headers:{},statusText:''}
  }
  const api = createCaseApi(client)
  await api.detail('p','c')
  await api.review('p','c',{action:'restore', version:3})
  await api.bind('p','c',2,'key')
  const base='/api/projects/p/test-cases/c'
  assert.deepEqual(calls, [base,base+'/reviews',base+'/binding'])
})

test('目标任务只发送本模式参数，提交后直接排队',async()=>{
  const client=createClient({baseUrl:'/api',timeout:500})
  const api=createTaskApi(client)
  const data = {request_id:'r',configuration_id:'cfg',headed:false,name:'登录',mode:'goal_explore' as const,
    goal:{url:'http://localhost/#/login',objective:'检查提示',expected:'',constraints:'',standards:[],
      identity:'',anonymous:true,auth_actions:[]}}
  client.defaults.adapter=async config=>{
    assert.deepEqual(JSON.parse(config.data),data)
    return {data:{id:'t'},status:201,config,headers:{},statusText:''}
  }
  assert.equal((await api.create('p',data)).id,'t')
})


test('目标任务的显示方式、目标原文与取消重跑使用同一项目上下文',async()=>{
  const client=createClient({baseUrl:'/api',timeout:500})
  const api=createTaskApi(client)
  const calls:string[]=[]
  const objective='检查工作台待办\n根据状态核对关联订单'
  client.defaults.adapter=async config=>{
    calls.push(config.url || '')
    const body = JSON.parse(config.data || '{}')
    if (body.mode==='goal_explore') {
      assert.equal(body.goal.objective,objective)
      assert.equal(body.headed,true)
      assert.deepEqual(Object.keys(body.goal).sort(),['anonymous','auth_actions','constraints','expected','identity','objective','standards','url'])
    }
    return {data:{id:'new',state:'queued'},status:201,config,headers:{},statusText:''}
  }
  const item=await api.create('p',{request_id:'a',configuration_id:'cfg',headed:true,name:'目标探索',mode:'goal_explore',
    goal:{url:'http://localhost/',objective,expected:'',constraints:'',standards:[],
      identity:'',anonymous:true,auth_actions:[]}})
  assert.equal(item.state,'queued')
  await api.cancel('p',item.id)
  await api.preview('p',item.id)
  await api.rerun('p',item.id,'b','approval')
  assert.deepEqual(calls.map(path=>path.split('/').pop()),['test-tasks','cancel','rerun-preview','rerun'])
})
