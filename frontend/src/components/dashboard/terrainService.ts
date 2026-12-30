import axios from 'axios'
import type { AnalyzedCell, Profile, TerrainResult, Viewport } from './terrainGrid'
import { verifyRegistration, verifyEvidence } from './terrainGrid'

export const service = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000'
export function accountHeaders() {
  return { Authorization: 'Bearer ' + (localStorage.getItem('terrainav_token') || '') }
}

export function failure(e: unknown): string {
  if (axios.isAxiosError(e)) return e.response?.data?.error || e.message
  return e instanceof Error ? e.message : '请求失败，请稍后再试。'
}
export interface RegionRequest extends Viewport {
  profile: Profile
  rows: number
  cols: number
  start_point: string
  tile_source: string
}

export async function analyze(region: RegionRequest, session: string, signal: AbortSignal,
                              progress: (text: string, percent: number) => void) {
  const headers = { ...accountHeaders(), 'X-Session-Token': session }
  const { data: task } = await axios.post(service + '/api/analyze_map_region', region, {
    headers, signal, timeout: 480000,
  })
  if (!task.success || !task.task_id) throw new Error(task.error || '启动任务失败')
  const deadline = Date.now() + 480000
  while (!signal.aborted && Date.now() < deadline) {
    const { data } = await axios.get(service + '/api/task_status/' + task.task_id, { headers, signal, timeout: 30000 })
    if (!data.success || data.status === 'failed') throw new Error(data.error || '分析失败')
    progress(data.progress, data.progress_percent ?? 0)
    if (data.status === 'completed') {
      const result: TerrainResult = data.result
      verifyRegistration(result, region, task.task_id)
      verifyEvidence(result, region.profile, 1)
      return result
    }
    await new Promise(resolve => setTimeout(resolve, 2000))
  }
  throw new Error('等待结果超时，请检查服务状态。')
}

export async function saveAnalysis(result: TerrainResult, name: string) {
  const { data } = await axios.post(service + '/api/analyze_map_region/' + result.snapshot_id + '/archive', {
    revision: result.revision, name: name.trim() || '地形核查',
  }, { headers: accountHeaders(), timeout: 20000 })
  if (!data.success) throw new Error(data.error || '历史记录保存失败')
}

export async function retryCell(previous: TerrainResult, cell: AnalyzedCell, region: RegionRequest,
                                session: string, signal: AbortSignal) {
  const { data } = await axios.post(service + '/api/analyze_map_region/' + previous.snapshot_id + '/retry', {
    cell_id: cell.id, action: cell.retry, revision: previous.revision,
  }, { headers: { ...accountHeaders(), 'X-Session-Token': session }, signal, timeout: 480000 })
  if (!data.success) throw new Error(data.error || '单格补查失败')
  const updated: TerrainResult = data.result
  verifyRegistration(updated, region, previous.snapshot_id)
  verifyEvidence(updated, region.profile, previous.revision + 1)
  if (updated.cells.some((c, i) => c.observation_revision !== (c.id === cell.id
    ? updated.revision : previous.cells[i]!.observation_revision))) {
    throw new Error('补查结果与所选格号不一致，已保留原版本。')
  }
  return updated
}

export async function readReport(id: string, signal: AbortSignal) {
  if (!/^\d+$/.test(id)) throw new Error('历史记录编号无效。')
  const { data } = await axios.get(service + '/api/history/' + id + '/terrain', {
    headers: accountHeaders(), signal, timeout: 30000,
  })
  if (!data.success) throw new Error(data.error || '未获取到判读记录')
  const result: TerrainResult = data.result
  const profile = result.evidence.profile
  const region: RegionRequest = { ...result.bounds, profile, rows: result.rows, cols: result.cols,
    start_point: result.start_point.join(','), zoom: result.evidence.zoom,
    tile_source: profile === 'relief' ? 'demcontour' : 'esri' }
  verifyRegistration(result, region, result.snapshot_id)
  verifyEvidence(result, profile, result.revision)
  return { result, region, name: String(data.name) }
}

export async function loadContour(bounds: Viewport, signal: AbortSignal) {
  const { data } = await axios.post(service + '/api/map_overlay', bounds, { signal, timeout: 90000 })
  if (!data.success) throw new Error(data.error || '等高线获取失败')
  return { url: service + data.image_url, bounds: data.bounds }
}

export type RecentAnalysis = { id: number; name: string; time: string }

export async function recentAnalyses(userId: number, signal: AbortSignal): Promise<RecentAnalysis[]> {
  const { data } = await axios.get(service + '/api/history/recent', {
    headers: accountHeaders(), params: { user_id: userId, limit: 3 }, signal, timeout: 12000,
  })
  return data.success ? data.histories : []
}
