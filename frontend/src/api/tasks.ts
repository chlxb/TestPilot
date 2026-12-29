import { isAxiosError } from 'axios'
import type { AxiosInstance } from 'axios'
import type { RerunPreview, TaskCreate, TestTask, TestReport } from '../types/task.ts'
import { projectErrorMessage } from './projects.ts'

const projectPath = (project: string) => `/projects/${encodeURIComponent(project)}`
const tasks = (project: string) => `${projectPath(project)}/test-tasks`
const reports = (project: string) => `${projectPath(project)}/test-reports`
const task = (project: string, id: string) => `${tasks(project)}/${encodeURIComponent(id)}`
const report = (project: string, id: string) => `${reports(project)}/${encodeURIComponent(id)}`

export function createTaskApi(client: AxiosInstance) {
  return {
    async list(project: string) {
      return (await client.get<TestTask[]>(tasks(project))).data
    },
    async get(project: string, id: string) {
      return (await client.get<TestTask>(task(project, id))).data
    },
    async create(project: string, data: TaskCreate) {
      return (await client.post<TestTask>(tasks(project), data)).data
    },
    async cancel(project: string, id: string) {
      return (await client.post<TestTask>(`${task(project, id)}/cancel`)).data
    },
    async preview(project: string, id: string) {
      return (await client.get<RerunPreview>(`${task(project,id)}/rerun-preview`)).data
    },
    async rerun(project: string, id: string, request_id: string, confirmation?: string) {
      return (await client.post<TestTask>(`${task(project, id)}/rerun`, { request_id, confirmation })).data
    },
    async reports(project: string) {
      return (await client.get<TestTask[]>(reports(project))).data
    },
    async report(project: string, id: string) {
      return (await client.get<TestReport>(report(project, id))).data
    },
    artifactUrl(project: string, id: string, artifact: string) {
      return client.getUri({ url: `${report(project, id)}/artifacts/${encodeURIComponent(artifact)}` })
    },
  }
}

export function taskError(error: unknown, fallback = '任务操作失败，请重试') {
  if (isAxiosError(error) && error.response?.status === 422) return '请检查任务名称、配置、探索页数或目标及同源入口'
  return projectErrorMessage(error, fallback)
}
