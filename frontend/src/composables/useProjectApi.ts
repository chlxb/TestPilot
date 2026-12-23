import { createClient } from '../api/client'
import { createProjectApi } from '../api/projects'
import { config } from '../config'

export const projectApi = createProjectApi(createClient(config))
