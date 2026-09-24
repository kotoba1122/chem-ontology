import { defineStore } from 'pinia'
import { listProjects } from '@/api/importer'

// 当前项目：持久化到 localStorage，http 拦截器读取并注入 X-Project-Id
export const useProjectStore = defineStore('project', {
  state: () => ({
    current: localStorage.getItem('current_project') || 'default',
    currentName: localStorage.getItem('current_project_name') || '默认项目',
    projects: [] as any[],
  }),
  actions: {
    async fetchProjects() {
      const { data } = await listProjects()
      this.projects = data.data || []
    },
    switchTo(id: string, name?: string) {
      this.current = id
      this.currentName = name || id
      localStorage.setItem('current_project', id)
      localStorage.setItem('current_project_name', this.currentName)
    },
  },
})
