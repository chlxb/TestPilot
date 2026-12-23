type Env = Record<string, string | undefined>

function positive(value: string, key: string, max = Number.MAX_SAFE_INTEGER) {
  const number = Number(value)
  if (!/^\d+$/.test(value) || number < 1 || number > max) {
    throw new Error(key + ' 必须为有效范围内的正整数')
  }
  return number
}

export function publicConfig(env: Env) {
  const title = env.VITE_APP_TITLE?.trim()
  const baseUrl = env.VITE_API_BASE_URL ?? ''
  if (!title) throw new Error('VITE_APP_TITLE 不能为空')
  if (!/^\/[\w-]+(?:\/[\w-]+)*$/.test(baseUrl)) {
    throw new Error('VITE_API_BASE_URL 必须为 /api 形式的路径')
  }
  return { title, baseUrl, timeout: positive(env.VITE_API_TIMEOUT ?? '30000', 'VITE_API_TIMEOUT') }
}

export function devServer(env: Env, baseUrl: string) {
  const target = env.VITE_PROXY_TARGET
  if (!target || !URL.canParse(target) || !/^https?:\/\//.test(target)) {
    throw new Error('VITE_PROXY_TARGET 需要 HTTP 或 HTTPS 地址')
  }
  return {
    host: '127.0.0.1',
    port: positive(env.VITE_DEV_PORT ?? '5173', 'VITE_DEV_PORT', 65535),
    strictPort: true,
    proxy: { [baseUrl]: { target, changeOrigin: true } },
  }
}
