import { createClient } from '../api/client'
import { createTaskApi } from '../api/tasks'
import { config } from '../config'
export const taskApi = createTaskApi(createClient(config))
