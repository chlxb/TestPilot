import { createApp } from 'vue'
import { config } from './config'
import { createPinia } from 'pinia'
import { ElIcon } from 'element-plus'
import 'element-plus/es/components/base/style/css'
import 'element-plus/es/components/icon/style/css'
import PlatformLayout from './layouts/PlatformLayout.vue'
import { router } from './router'

document.title = config.title
createApp(PlatformLayout).component('ElIcon', ElIcon).use(createPinia()).use(router).mount('#app')
