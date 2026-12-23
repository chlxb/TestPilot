export type ProjectState = 'provisioning' | 'ready'

export interface Project {
  id: string
  code: string
  name: string
  description: string
  created_at: string
  updated_at: string
  asset_path: string
  state: ProjectState
}

export interface ProjectCreate {
  name: string
  code: string
  description: string
}

export type ProjectUpdate = Pick<ProjectCreate, 'name' | 'description'>
