import http from './http'

// 分子 CRUD
export const listMolecules = (params: any) => http.get('/api/molecules', { params })
export const getMolecule = (id: number) => http.get(`/api/molecules/${id}`)
export const createMolecule = (data: any) => http.post('/api/molecules', data)
export const updateMolecule = (id: number, data: any) => http.put(`/api/molecules/${id}`, data)
export const deleteMolecule = (id: number) => http.delete(`/api/molecules/${id}`)
export const duplicateMolecule = (id: number) => http.post(`/api/molecules/${id}/duplicate`)
export const listTags = () => http.get('/api/tags')
export const listCategories = () => http.get('/api/categories')
export const getStats = () => http.get('/api/stats')
export const searchAll = (q: string) => http.get('/api/search', { params: { q } })
export const getGraph = (params: any) => http.get('/api/graph', { params })
export const getActivity = (limit = 30) => http.get('/api/activity', { params: { limit } })
