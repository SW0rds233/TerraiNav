import axios from 'axios'
import { isReportPath } from './useReportMedia'

export const service = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000'
export function accountHeaders() {
  return { Authorization: 'Bearer ' + (localStorage.getItem('terrainav_token') || '') }
}

export function failure(e: unknown): string {
  if (axios.isAxiosError(e)) return e.response?.data?.error || e.message
  return e instanceof Error ? e.message : '请求失败，请稍后再试。'
}

export async function readReportFile(path: string, signal: AbortSignal): Promise<Blob> {
  if (!isReportPath(path)) throw new Error('无效的报告图片地址')
  const { data } = await axios.get<Blob>(service + path, {
    responseType: 'blob', signal, timeout: 30000,
    headers: { ...accountHeaders(), 'X-Session-Token': localStorage.getItem('terrainav_session_token') || '' },
  })
  if (data.type !== 'image/png') throw new Error('未取得判读图片')
  return data
}
