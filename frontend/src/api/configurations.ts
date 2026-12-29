import { isAxiosError } from 'axios'
import type { AxiosInstance } from 'axios'
import type { AuthStatus, ConfigurationFields, TestConfiguration } from '../types/configuration.ts'
import { projectErrorMessage } from './projects.ts'

const path = (project: string) => `/projects/${encodeURIComponent(project)}/test-configurations`
const detail = (project: string, id: string) => `${path(project)}/${encodeURIComponent(id)}`

export function createConfigurationApi(client: AxiosInstance) {
  return {
    async list(project: string): Promise<TestConfiguration[]> {
      return (await client.get<TestConfiguration[]>(path(project))).data
    },
    async get(project: string, id: string): Promise<TestConfiguration> {
      return (await client.get<TestConfiguration>(detail(project, id))).data
    },
    async create(project: string, data: ConfigurationFields): Promise<TestConfiguration> {
      return (await client.post<TestConfiguration>(path(project), data)).data
    },
    async update(project: string, id: string, data: Partial<ConfigurationFields>): Promise<TestConfiguration> {
      return (await client.patch<TestConfiguration>(detail(project, id), data)).data
    },
    async authStatus(project: string, id: string): Promise<AuthStatus> {
      return (await client.get<AuthStatus>(`${detail(project, id)}/auth-status`)).data
    },
  }
}

export type ConfigurationApi = ReturnType<typeof createConfigurationApi>

export function configurationErrorMessage(error: unknown, fallback = '测试配置操作失败，请重试'): string {
  if (isAxiosError(error) && error.response?.status === 422) {
    return '请检查配置名称、目标 URL、浏览器和认证方式'
  }
  return projectErrorMessage(error, fallback)
}
