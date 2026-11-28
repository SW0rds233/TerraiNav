import axios from 'axios'

export const runs = axios.create({
  baseURL: (import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000') + '/api/inspection_runs',
})
runs.interceptors.request.use(config => {
  config.headers.Authorization = 'Bearer ' + (localStorage.getItem('terrainav_token') || '')
  return config
})

export function requestError(err: unknown) {
  return axios.isAxiosError(err) ? err.response?.data?.error || err.message : '无法访问巡查历史'
}
