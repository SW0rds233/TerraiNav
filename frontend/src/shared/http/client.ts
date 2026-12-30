import axios from 'axios'

export const service = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000'
export function accountHeaders() {
  return { Authorization: 'Bearer ' + (localStorage.getItem('terrainav_token') || '') }
}

export function failure(e: unknown): string {
  if (axios.isAxiosError(e)) return e.response?.data?.error || e.message
  return e instanceof Error ? e.message : '请求失败，请稍后再试。'
}
