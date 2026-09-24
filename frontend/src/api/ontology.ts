import http from './http'

// 本体层：descriptor / actions / functions
export const getOntology = () => http.get('/api/ontology')
export const listActions = () => http.get('/api/actions')
export const executeAction = (aid: string, args: any) => http.post(`/api/actions/${aid}/execute`, args)
export const listFunctions = () => http.get('/api/functions')
export const runFunction = (fid: string, data: any) => http.post(`/api/functions/${fid}`, data)
