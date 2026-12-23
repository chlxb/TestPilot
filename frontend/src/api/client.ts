import axios from 'axios'

export function createClient(config: { baseUrl: string; timeout: number }) {
  return axios.create({ baseURL: config.baseUrl, timeout: config.timeout })
}
