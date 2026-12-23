import { isAxiosError } from 'axios'
import type { AxiosInstance } from 'axios'
import type { Project, ProjectCreate, ProjectUpdate } from '../types/project.ts'

export function createProjectApi(client: AxiosInstance) {
  return {
    async list(q = ''): Promise<Project[]> {
      return (await client.get<Project[]>('/projects', { params: q ? { q } : {} })).data
    },
    async get(id: string): Promise<Project> {
      return (await client.get<Project>(`/projects/${encodeURIComponent(id)}`)).data
    },
    async create(data: ProjectCreate): Promise<Project> {
      return (await client.post<Project>('/projects', data)).data
    },
    async update(id: string, data: ProjectUpdate): Promise<Project> {
      return (await client.patch<Project>(`/projects/${encodeURIComponent(id)}`, data)).data
    },
  }
}

export type ProjectApi = ReturnType<typeof createProjectApi>

export function projectErrorMessage(error: unknown, fallback = '项目操作失败，请重试'): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail
    if (detail && typeof detail.message === 'string') return detail.message
    if (error.response?.status === 422) return '请检查项目名称、标识及描述格式'
    if (!error.response) return '无法连接后端，请检查服务后重试'
  }
  return fallback
}
