import { Compass, DataAnalysis, Document, Files, Finished, FolderOpened, Grid, List, Refresh, Setting } from '@element-plus/icons-vue'
import type { Component } from 'vue'

export interface Page {
  name: string
  path: string
  title: string
  icon: Component
  description: string
  group?: '测试资产' | '测试执行'
}

export const pages: Page[] = [
  { name: 'dashboard', path: '/dashboard', title: '工作台', icon: Grid, description: '' },
  { name: 'projects', path: '/projects', title: '项目管理', icon: FolderOpened, description: '创建和维护测试项目。' },
  { name: 'requirements', path: '/assets/requirements', title: '需求管理', icon: Document, group: '测试资产',
    description: '整理需求文档，明确验收范围。' },
  { name: 'cases', path: '/assets/cases', title: '用例管理', icon: Files, group: '测试资产',
    description: '维护测试步骤与预期结果。' },
  { name: 'acceptance', path: '/execution/acceptance', title: '需求验收', icon: Finished, group: '测试执行',
    description: '根据需求逐条验证功能是否符合预期。' },
  { name: 'explore', path: '/execution/explore', title: '探索测试', icon: Compass, group: '测试执行',
    description: '探索页面交互，发现异常场景。' },
  { name: 'regression', path: '/execution/regression', title: '回归测试', icon: Refresh, group: '测试执行',
    description: '复跑已有用例，检查变更影响。' },
  { name: 'tasks', path: '/tasks', title: '任务管理', icon: List, description: '跟踪任务进度与执行记录。' },
  { name: 'reports', path: '/reports', title: '测试报告', icon: DataAnalysis, description: '查看测试结果与执行证据。' },
  { name: 'settings', path: '/settings', title: '系统设置', icon: Setting, description: '管理测试环境与运行参数。' },
]

export const shortcuts = pages.filter(page => page.group === '测试执行')
export const resources = pages.filter(page => page.group === '测试资产' || ['projects', 'tasks', 'reports'].includes(page.name))
