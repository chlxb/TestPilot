import type { AuthMode, BrowserChannel } from './configuration.ts'

export type TaskState = 'awaiting_claim' | 'queued' | 'running' | 'cancelling' | 'completed' | 'failed' | 'cancelled' | 'interrupted'
export type TaskResult = 'no_findings' | 'findings' | 'passed' | 'failed' | 'incomplete' | 'no_execution' | 'unavailable'
export interface RegressionCase {
  case_id:string
  case_version:number
  revision:number
  title:string
  steps:string
  expected:string
  module:string
  types:string[]
  binding:{ node:string, sha256:string, verification_id:string }
}

export interface GoalInput {
  url:string
  objective:string
  expected:string
  constraints:string
  standards:{rid:string, version:number, criterion:string}[]
  anonymous:boolean
  identity:string
  auth_actions:string[]
  grant?: {label:string,path:string,object:string} | null
}
export type ScenarioResult = 'matched'|'mismatch'|'pending'|'blocked'|'uncovered'
export interface Scenario {
  title:string
  id:string
  target:number
  source?:string
  expected?:string
  reason?:string
  observed?:string
  steps?:string
  precondition?:string
  evidence?:number[]
  outcome?:ScenarioResult
  missing?:number[]
  change?:string
}
export interface Step {
  seq:number
  action:{op:string,ref?:string}
  observation:{path?:string,text?:string,dialogs?:string[],blocked?:string,issues?:string[],controls?:{ref:string,label:string}[]}
  used:number
  elapsed:number
}
export interface GoalSnapshot extends Omit<GoalInput,'standards'> {
  version:string
  standards:(GoalInput['standards'][number] & {condition:string,expected:string})[]
  plan:Scenario[]
  configuration_url:string
  original_auth:AuthMode
  auth_mode:AuthMode
  progress:number
  live?:Step
  stop?:string
  used?:number
  elapsed?:number
}
export interface RerunPreview {
  goal?:GoalSnapshot
  configuration: { name:string, url:string, browser_channel:BrowserChannel, auth_mode:AuthMode }
  cases:RegressionCase[]
  confirmation:string
}

export type TaskCreate = {
  request_id:string
  configuration_id:string
  name:string
  headed:boolean
} & ({ mode:'goal_explore', goal:GoalInput } | { mode:'explore', page_limit:number } | {mode:'regression', case_ids:string[], versions:Record<string,number>})
export interface TestTask {
  id: string
  project_id: string
  configuration_id: string
  rerun_of: string | null
  name: string
  mode: 'explore' | 'regression' | 'goal_explore'
  goal?:GoalSnapshot|null
  cases?: RegressionCase[]
  counts?: Record<string, number> | null
  page_limit: number | null
  headed: boolean
  project_code: string
  project_name: string
  configuration_name: string
  url: string
  browser_channel: BrowserChannel
  actual_browser_channel: string | null
  auth_mode: AuthMode
  state: TaskState
  result: TaskResult | null
  diagnostic_code: string | null
  diagnostic_message: string | null
  exit_code: number | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  updated_at: string
  report_path: string | null
  report_completeness: 'complete' | 'partial' | null
  pages: number | null
  issue_count: number | null
}
export interface ReportArtifact { id: string; name: string; kind: 'image' | 'download' }
export interface ReportPage { path: string; title: string; issues: string[]; image_id: string | null; image_missing?: boolean }
export interface CaseResult {
  case_id:string
  outcome:'passed'|'failed'|'skipped'|'blocked'|'not_run'
  duration_ms:number
  reason:string
  observations:{label:string,actual:string,expected:string,matched:boolean}[]
  images:string[]
  missing:boolean
}
export const outcomeLabels = { passed:'通过', failed:'失败', skipped:'跳过', blocked:'阻塞', not_run:'未执行' }

export interface TestReport {
  goal?: {steps:Step[],scenarios:Scenario[],counts?:Record<ScenarioResult,number>,verified:boolean,all_matched:boolean}
  results?:CaseResult[] | null
  executed?:number
  pass_rate?:number
  task: TestTask
  file_status: 'available' | 'partial' | 'unavailable'
  artifacts: ReportArtifact[]
  pages: ReportPage[] | null
  issue_count: number | null
}
export const stateLabels: Record<TaskState, string> = {
  awaiting_claim: '待重新确认', queued: '等待执行', running: '执行中', cancelling: '取消中', completed: '已完成',
  failed: '执行失败', cancelled: '已取消', interrupted: '已中断',
}
export const resultLabels: Record<TaskResult, string> = {
  passed:'全部通过', failed:'回归失败', incomplete:'未全部执行', no_execution:'无有效执行',
  no_findings: '未发现异常', findings: '存在待核实异常', unavailable: '未获得完整结果',
}
export const isActive = (task: TestTask) => ['awaiting_claim', 'queued', 'running', 'cancelling'].includes(task.state)
