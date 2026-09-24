import http from './http'

// 分子关系（links）
export const createRelation = (data: any) => http.post('/api/relations', data)
export const deleteRelation = (rid: number) => http.delete(`/api/relations/${rid}`)
