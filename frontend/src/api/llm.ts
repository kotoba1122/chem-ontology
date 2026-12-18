import http from './http'

// LLM / Agent
export const llmChat = (data: any) => http.post('/api/llm/chat', data)
export const llmConfig = () => http.get('/api/llm/config')
export const llmLogs = (limit = 50) => http.get('/api/llm/logs', { params: { limit } })
export const agentRun = (data: any) => http.post('/api/llm/agent', data)
export const agentRuns = (limit = 20) => http.get('/api/llm/agent/runs', { params: { limit } })
export const understand = (requirement: string) => http.post('/api/llm/understand', { requirement })

// Agent SSE 流式（fetch + ReadableStream，POST 不能用 EventSource）
export function agentStream(
  data: any,
  onEvent: (event: string, payload: any) => void,
): Promise<void> {
  const pid = localStorage.getItem('current_project') || 'default'
  return fetch('/api/llm/agent/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Project-Id': pid, ...(sessionStorage.getItem('chem_token')?{'X-API-Token':sessionStorage.getItem('chem_token')!}:{}) },
    body: JSON.stringify(data),
  }).then(async (resp) => {
    if(!resp.ok) throw new Error((await resp.json()).error || '模型请求失败')
    const reader = resp.body!.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      const chunks = buf.split('\n\n')
      buf = chunks.pop() || ''
      for (const chunk of chunks) {
        const ev = /event: (\w+)/.exec(chunk)?.[1] || 'message'
        const dm = /data: ([\s\S]*)/.exec(chunk)
        if (dm) {
          try { onEvent(ev, JSON.parse(dm[1])) } catch { /* 忽略坏帧 */ }
        }
      }
    }
  })
}
