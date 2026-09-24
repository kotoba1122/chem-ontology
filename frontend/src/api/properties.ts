import http from './http'

// 属性 CRUD / 字典 / 历史
export const listProperties = (mid: number) => http.get(`/api/molecules/${mid}/properties`)
export const createProperty = (mid: number, data: any) => http.post(`/api/molecules/${mid}/properties`, data)
export const bulkCreateProperties = (mid: number, data: any) =>
  http.post(`/api/molecules/${mid}/properties/bulk`, data)
export const updateProperty = (pid: number, data: any) => http.put(`/api/properties/${pid}`, data)
export const deleteProperty = (pid: number) => http.delete(`/api/properties/${pid}`)
export const getPropertyHistory = (pid: number) => http.get(`/api/properties/${pid}/history`)
export const listPropertyDefs = () => http.get('/api/property-defs')
export const createPropertyDef = (data: any) => http.post('/api/property-defs', data)
export const deletePropertyDef = (pid: number) => http.delete(`/api/property-defs/${pid}`)
export const listPropertyKeys = () => http.get('/api/property-keys')
