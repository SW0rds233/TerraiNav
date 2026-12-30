import axios from 'axios'
import { accountHeaders, failure, service } from '@/shared/http/client'

export const runs = axios.create({
  baseURL: service + '/api/inspection_runs',
})
runs.interceptors.request.use(config => {
  config.headers.Authorization = accountHeaders().Authorization
  return config
})

export function requestError(err: unknown) {
  return failure(err)
}
