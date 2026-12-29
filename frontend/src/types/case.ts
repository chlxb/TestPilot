export const reviewStates = {
  pending: '待评审', returned: '待修改', rejected: '已驳回', approved: '已通过', linked: '历史版本',
} as const
export type ReviewState = keyof typeof reviewStates
export interface CaseDraft {
  title: string
  module: string
  types: string[]
  steps: string
  expected: string
}
export interface Verification {
  case_id: string
  revision: number
  node: string
  script: string
  sha256: string
  verification_id: string
  outcome: 'passed' | 'failed'
  report: string
}

export interface Review {
  action: 'edit' | 'approve' | 'return' | 'reject' | 'restore' | 'submit' | 'link'
  version: number
  draft?: CaseDraft
  reason?: string
  related_id?: string
  related_version?: number
}

export interface CandidateCase extends CaseDraft {
  id: string
  version: number
  state: ReviewState
  related_id: string | null
  case_id: string | null
  case_version: number | null
  revision: number | null
  official: CaseDraft | null
  available_check: Verification | null
  executable: boolean
  unavailable_reason: string
  binding: Verification | null
  sources: {task_id:string, name:string, created_at:string, original:CaseDraft & {scenario_key?:string,page:number, observed:string}}[]
  title: string
  kind: 'interaction' | 'finding' | 'navigation'
  path: string
  page: number
  steps: string
  expected: string
  observed: string
  outcome: 'matched' | 'mismatch'
  task_id: string
  task_name: string
  created_at: string
  observations: number
}

export interface CaseList {
  items: CandidateCase[]
  invalid_files: number
  warning?: string
}

export interface CaseDetail extends CandidateCase {
  history: (Review & {content:CaseDraft, created_at:string})[]
}
