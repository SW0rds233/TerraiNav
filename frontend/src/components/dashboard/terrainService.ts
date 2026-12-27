import axios from 'axios'
import type { TerrainResult, Viewport } from './terrainGrid'
import { verifyRegistration } from './terrainGrid'

export const service = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000'
export function failure(e: unknown): string {
  if (axios.isAxiosError(e)) return e.response?.data?.error || e.message
  return e instanceof Error ? e.message : '请求失败，请稍后再试。'
}
export interface RegionRequest extends Viewport {
  rows: number
  cols: number
  start_point: string
  tile_source: string
}

export async function analyze(region: RegionRequest, session: string, signal: AbortSignal,
                              progress: (text: string, percent: number) => void) {
  const { data: task } = await axios.post(service + '/api/analyze_map_region', region, {
    headers: { 'X-Session-Token': session }, signal, timeout: 480000,
  })
  if (!task.success || !task.task_id) throw new Error(task.error || '启动任务失败')
  const deadline = Date.now() + 480000
  while (!signal.aborted && Date.now() < deadline) {
    const { data } = await axios.get(service + '/api/task_status/' + task.task_id, { signal, timeout: 30000 })
    if (!data.success || data.status === 'failed') throw new Error(data.error || '分析失败')
    progress(data.progress, data.progress_percent ?? 0)
    if (data.status === 'completed') {
      const result: TerrainResult = data.result
      verifyRegistration(result, region, task.task_id)
      return result
    }
    await new Promise(resolve => setTimeout(resolve, 2000))
  }
  throw new Error('等待结果超时，请检查服务状态。')
}

export async function saveAnalysis(result: TerrainResult, userId: number, name: string) {
  const { data } = await axios.post(service + '/api/history', {
    user_id: userId, task_name: name || '地图分析 ' + new Date().toLocaleDateString(),
    description: result.path_description || '地形分析',
    input_image_url: result.upload_url, heatmap_url: result.heatmap_url,
    route_url: result.pathmap_url || '', report_url: '',
    task_status: 'completed', task_time: new Date().toISOString(),
  }, { timeout: 20000 })
  if (!data.success) throw new Error(data.error || '历史记录保存失败')
}
