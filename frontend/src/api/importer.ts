import http from './http'

// 多格式导入（Task 5）
export const importPreview = (data: any) => http.post('/api/import/preview', data)
export const importCommit = (data: any) => http.post('/api/import/commit', data)

// 项目管理（Task 1）
export const listProjects = () => http.get('/api/projects')
export const createProject = (data: any) => http.post('/api/projects', data)
export const deleteProject = (id: string) => http.delete(`/api/projects/${id}`)
export const cloneProject = (id: string, data: any) => http.post(`/api/projects/${id}/clone`, data)

// 催化剂专区（Task 12）
export const listCatalysts = (params: any) => http.get('/api/catalysts', { params })
export const catalystPerformance = (id: number) => http.get(`/api/catalysts/${id}/performance`)

// 方案 B：反应级数据导入（val.csv）
export const importReactionsPreview = (data: any) => http.post('/api/import/reactions/preview', data)
export const importReactionsCommit = (data: any) => http.post('/api/import/reactions/commit', data)
// 大批量：任务化导入 + 状态轮询
export const importReactionsCommitAsync = (data: any) => http.post('/api/import/reactions/commit_async', data)
export const getTask = (id: string) => http.get(`/api/tasks/${id}`)
export const cancelTask = (id: string) => http.post(`/api/tasks/${id}/cancel`)

// 化学实体统一搜索 / 别名管理
export const searchChemicals = (params: any) => http.get('/api/chemicals/search', { params })
export const updateChemicalNames = (id: number, data: any) => http.put(`/api/chemicals/${id}/names`, data)
