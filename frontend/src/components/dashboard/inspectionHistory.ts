import { ref } from 'vue'
import axios from 'axios'
import { accountHeaders, failure, service } from '@/shared/http/client'

export const runs = axios.create({
  baseURL: service + '/api/inspection_runs',
})
runs.interceptors.request.use(config => {
  config.headers.Authorization = accountHeaders().Authorization
  return config
})

export const expired = ref(false)
export function requestError(err: unknown) {
  if (axios.isAxiosError(err)) {
    if (err.response?.status === 401) {
      if (err.config?.headers.Authorization === accountHeaders().Authorization) expired.value = true
      return '登录已过期，请重新登录后再访问记录。'
    }
    if (!err.response) return '暂时无法连接本地服务，无法读取或确认保存结果。请检查后端后重试。'
  }
  return failure(err)
}
