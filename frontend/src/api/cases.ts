import type { AxiosInstance } from 'axios'
import type { CaseList, CaseDetail, Review } from '../types/case.ts'

export function createCaseApi(client: AxiosInstance) {
  const path = (project: string, id: string) =>
    `/projects/${encodeURIComponent(project)}/test-cases/${encodeURIComponent(id)}`
  return {
    async detail(project: string, id: string) {
      return (await client.get<CaseDetail>(path(project, id))).data
    },
    async review(project: string, id: string, data: Review) {
      return (await client.post(path(project, id) + '/reviews', data)).data
    },
    async bind(project: string, id: string, case_version: number, verification_id: string) {
      return (await client.put(path(project, id) + '/binding', {case_version, verification_id})).data
    },
    async list(projectId: string) {
      return (await client.get<CaseList>(`/projects/${encodeURIComponent(projectId)}/test-cases`)).data
    },
  }
}
