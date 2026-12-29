import RequirementManagement from '../views/RequirementManagement.vue'
import RegressionTask from '../views/RegressionTask.vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import Home from '../views/Home.vue'
import CaseManagement from '../views/CaseManagement.vue'
import ModulePage from '../views/ModulePage.vue'
import ProjectManagement from '../views/ProjectManagement.vue'
import ExploreTask from "../views/ExploreTask.vue"
import TaskManagement from "../views/TaskManagement.vue"
import TestReports from "../views/TestReports.vue"
import TestConfigurations from '../views/TestConfigurations.vue'
import { pages } from './navigation'

export const router = createRouter({
  history: createWebHashHistory(),
  scrollBehavior: () => ({ top: 0 }),
  routes: [
    { path: '/', redirect: { name: 'dashboard' } },
    ...pages.map(page => ({
      name: page.name,
      path: page.path,
      component: page.name === 'requirements' ? RequirementManagement : page.name === 'regression' ? RegressionTask : page.name === 'dashboard' ? Home : page.name === 'projects' ? ProjectManagement : page.name === 'test-configurations' ? TestConfigurations : page.name === 'explore' ? ExploreTask : page.name === 'tasks' ? TaskManagement : page.name === 'reports' ? TestReports : page.name === 'cases' ? CaseManagement : ModulePage,
      props: { page },
    })),
    { path: '/:pathMatch(.*)*', component: ModulePage },
  ],
})
