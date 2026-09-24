import http from './http'

// 本体管理后台（Task 9）
export const adminList = (resource: string) => http.get(`/api/admin/${resource}`)
export const adminCreate = (resource: string, data: any) => http.post(`/api/admin/${resource}`, data)
export const adminUpdate = (resource: string, id: string, data: any) =>
  http.put(`/api/admin/${resource}/${id}`, data)
export const adminDelete = (resource: string, id: string) => http.delete(`/api/admin/${resource}/${id}`)
export const ontologyFull = () => http.get('/api/admin/ontology/full')
export const ontologyValidate = (data: any) => http.post('/api/admin/ontology/validate', data)
export const actionPreview = (data: any) => http.post('/api/admin/action-types/preview', data)
