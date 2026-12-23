import { createRouter, createWebHashHistory } from 'vue-router'
import Home from '../views/Home.vue'
import ModulePage from '../views/ModulePage.vue'
import ProjectManagement from '../views/ProjectManagement.vue'
import { pages } from './navigation'

export const router = createRouter({
  history: createWebHashHistory(),
  scrollBehavior: () => ({ top: 0 }),
  routes: [
    { path: '/', redirect: { name: 'dashboard' } },
    ...pages.map(page => ({
      name: page.name,
      path: page.path,
      component: page.name === 'dashboard' ? Home : page.name === 'projects' ? ProjectManagement : ModulePage,
      props: { page },
    })),
    { path: '/:pathMatch(.*)*', component: ModulePage },
  ],
})
