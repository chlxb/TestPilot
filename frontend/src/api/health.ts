import type { AxiosInstance } from 'axios'

export async function checkHealth(client: AxiosInstance): Promise<boolean> {
  try {
    const response = await client.get<{ status?: unknown }>('/health')
    return response.status === 200 && response.data?.status === 'ok'
  } catch {
    return false
  }
}
