export type BrowserChannel = 'default' | 'chromium' | 'chrome' | 'msedge'
export type AuthMode = 'anonymous' | 'storage_state'
export type AuthState = 'anonymous' | 'available' | 'missing' | 'invalid' | 'unavailable'

export interface ConfigurationFields {
  name: string
  url: string
  browser_channel: BrowserChannel
  auth_mode: AuthMode
  description: string
}

export interface TestConfiguration extends ConfigurationFields {
  id: string
  project_id: string
  created_at: string
  updated_at: string
}

export interface AuthStatus {
  configuration_id: string
  auth_mode: AuthMode
  auth_state: AuthState
  asset_path: string | null
}
