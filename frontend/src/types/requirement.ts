export interface Source {
  id: string
  asset_id: string
  kind: string
  name: string
  note: string
  size: number
  digest: string
}
export interface Batch {
  id:string
  title:string
  origin:string
  version:number
  sources: Source[]
}
export interface Limits { count:number; size:number; total:number; formats:string[] }
export interface Citation { batch_id:string; version:number; source:string; location:string; excerpt:string }
export interface Criterion { id:string; condition:string; expected:string; sources:Citation[]; revision?:number }
export interface Question { id:string; text:string; answer:string; affected:string[]; sources:Citation[] }
export interface Draft {
  title:string
  module:string
  description:string
  origin:string
  sources:Citation[]
  criteria:Criterion[]
  questions:Question[]
  confirmed?:string[]
}
export type Status = 'draft'|'pending'|'approved'|'archived'
export type Gap = 'ready'|'review'|'uncovered'|'waiting'|'unknown'
export type Counts = Record<Gap|'total',number>
export interface Requirement {
  id:string
  edit:number
  number:string
  stage:Status
  version:number
  updated:string
  title:string
  module:string
  open_questions:number
  coverage?:Counts|null
}
export interface Detail extends Requirement {
  draft:Draft|null
  live:Draft|null
  versions:{version:number;created:string;document:Draft}[]
  events:{edit:number;action:string;recorded:string;reason:string;criterion?:string}[]
}
export interface Proposal {id:string; key:string; rid:string|null; state:string; document:Draft}
export interface Submission {
  id:string; version:number; stale:boolean; created:string
  readings:{source:string;status:string;reason:string}[]
  items:Proposal[]
}
export interface Formal {
  case_id:string; revision:number; case_version:number; title:string; module:string; types:string[]
  steps:string; expected:string
}
export interface Pair {
  case:Formal; basis:{case:Formal;criterion_revision:number}; review?:boolean
  reason?:string; verified?:boolean; changed:string
}
export interface Coverage {
  version:number; edit:number; counts?:Counts; historical:boolean
  history:{action:string;recorded:string;case_id:string;basis:{case:Formal}}[]
  criteria:(Criterion & {links:Pair[];status?:Gap})[]
}
