import type { publicConfig } from './env'

declare const __APP_CONFIG__: Readonly<ReturnType<typeof publicConfig>>
export const config = __APP_CONFIG__
