import { createClient } from '../api/client'
import { createConfigurationApi } from '../api/configurations'
import { config } from '../config'

export const configurationApi = createConfigurationApi(createClient(config))
