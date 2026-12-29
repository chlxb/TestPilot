import test from 'node:test'
import assert from 'node:assert/strict'
import type { CandidateCase } from '../src/types/case.ts'
import { groupCases, selectCases, regressionInput } from '../src/composables/regression.ts'

function item(case_id:string,module:string,types:string[],executable=true) {
  return {case_id,case_version:2,executable,official:{title:case_id,steps:'操作',module,types}} as CandidateCase
}

test('类型取并集、模块取交集，勾选跨筛选保留且排除不可执行项', () => {
  const a = item('a','探索',['边界','校验'])
  const b = item('b','探索',['校验'])
  const c = item('c','任务',['流程'])
  const d = item('d','任务',['边界'],false)
  const selected = groupCases([a,b,c,d], '', ['边界','校验'], '').flatMap(g => g.rows)
  assert.deepEqual(selected,[a,b,d])
  assert.deepEqual(groupCases([a,b,c,d], '任务', ['边界','校验'],''),[{name:'任务',rows:[d]}])
  let ids = selectCases(new Map(), selected, true)
  ids = selectCases(ids, [b], false)
  ids = selectCases(ids, [a,c], true)
  const input = regressionInput(' 批选 ','cfg',true,ids)
  assert.deepEqual(input,{configuration_id:'cfg',name:'批选',mode:'regression',headed:true,
    case_ids:['a','c'],versions:{a:2,c:2}})
  assert.equal(selectCases(ids,[a,c],false).size,0)
})

import { createClient } from '../src/api/client.ts'
import { createTaskApi } from '../src/api/tasks.ts'

test('回归重跑从原任务预览，原样提交确认值', async () => {
  const client = createClient({ baseUrl:'/api', timeout:500 })
  const api = createTaskApi(client)
  client.defaults.adapter = async config => {
    if (config.method==='get') assert.ok(config.url?.endsWith('/tasks-ref/rerun-preview'))
    else assert.deepEqual(JSON.parse(config.data),{request_id:'k',confirmation:'fresh'})
    return {data:{confirmation:'fresh'},status:200,config,headers:{},statusText:''}
  }
  const preview = await api.preview('p','tasks-ref')
  await api.rerun('p','tasks-ref','k',preview.confirmation)
})
