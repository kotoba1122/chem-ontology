import http from './http'

// 实验记录 CRUD
export const listExperiments = (mid: number) => http.get(`/api/molecules/${mid}/experiments`)
export const createExperiment = (mid: number, data: any) => http.post(`/api/molecules/${mid}/experiments`, data)
export const updateExperiment = (eid: number, data: any) => http.put(`/api/experiments/${eid}`, data)
export const deleteExperiment = (eid: number) => http.delete(`/api/experiments/${eid}`)
