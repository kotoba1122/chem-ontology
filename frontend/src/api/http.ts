import axios from 'axios'
import { message } from 'ant-design-vue'

// axios 实例：请求拦截器注入 X-Project-Id（多项目隔离）
const http = axios.create({ baseURL: '/', timeout: 60000 })

http.interceptors.request.use((config) => {
  const pid = localStorage.getItem('current_project') || 'default'
  config.headers['X-Project-Id'] = pid
  const token=sessionStorage.getItem('chem_token')
  if(token) config.headers['X-API-Token']=token
  return config
})

http.interceptors.response.use(
  (resp) => resp,
  (err) => {
    const msg = err.response?.data?.error || err.message || '请求失败'
    message.error(msg)
    return Promise.reject(err)
  },
)

export default http
