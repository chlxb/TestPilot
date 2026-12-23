import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig, loadEnv } from 'vite'
import { devServer, publicConfig } from './src/config/env'

const root = fileURLToPath(new URL('.', import.meta.url))

export default defineConfig(({ mode, command, isPreview }) => {
  const env = loadEnv(mode, root)
  const config = publicConfig(env)
  return {
    root,
    plugins: [vue()],
    define: { __APP_CONFIG__: JSON.stringify(config) },
    server: command === 'serve' && !isPreview ? devServer(env, config.baseUrl) : undefined,
  }
})
