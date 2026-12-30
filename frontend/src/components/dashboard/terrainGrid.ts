import type { LocalData } from '../../features/detail/localTypes'
import type { Bounds } from './facilities'
import type { Cell, Position } from './inspectionPlan'

export type Viewport = Bounds & { zoom: number }
export type TerrainCell = Cell & { score: number | null }
export type Scores = (number | null)[][]
export type Profile = 'surface' | 'shore' | 'relief'
export type Decision = 'success' | 'abstained' | 'failed' | 'not_requested'
export type Retry = 'image' | 'dem' | 'model'

export const qualityTypes = {
  complete: { label: '资料齐备', color: '#2abad0' },
  partial: { label: '辅助项缺失', color: '#8b9cf9' },
  insufficient: { label: '证据不足', color: '#ffbf55' },
  failed: { label: '处理失败', color: '#ec7089' },
  missing: { label: '缺图', color: '#8796ab' },
} as const
export type Quality = keyof typeof qualityTypes
export interface Fact {
  key: 'cover' | 'boundary' | 'features' | 'elevation' | 'slope'
  label: string
  source: string
  status: Decision
  required: boolean
  value: number | string | null
  secondary?: string
  locked?: boolean
  disputed?: boolean
  review?: { actor: number; revision: number; origin: string; reason: string; observed_at?: string | null; scale_m?: number }
  evidence: string
  reason: string
  maximum?: number
  points?: number
  samples_m?: { west: number; east: number; north: number; south: number }
}
export type AnalyzedCell = TerrainCell & {
  status: Decision
  model_status: Decision
  quality: Quality
  retry: Retry | null
  retry_actions?: Retry[]
  recommendation: string
  facts: Fact[]
  pixel_window: [number, number, number, number]
  captured_at: string
  image_digest: string | null
  observation_revision: number
  slope_deg: number | null
}
export interface Evidence {
  version: string
  profile: Profile
  label: string
  threshold: number
  counts: Record<Decision, number>
  model_counts: Record<Decision, number>
  source: string
  zoom: number
  captured_at: string
  imagery_date: string | null
  dem_source: string
  dem_sample_m: number
  model: string | null
  prompt_version: string | null
}
export interface TerrainResult {
  local?: LocalData
  snapshot_id: string
  revision: number
  evidence: Evidence
  bounds: Bounds
  rows: number
  cols: number
  start_point: [number, number]
  cells: AnalyzedCell[]
  image_size: [number, number]
  threat_matrix: Scores
  patrol_points: { cell_id: number; threat_reason: string; rank: number; path?: string; child_id?: number; threat_score?: number }[]
  path_coords: [number, number][] | null
  best_path_length: number
  path_description: string
  heatmap_url: string
  pathmap_url: string | null
  upload_url: string
}

// Match the server's equally spaced Web Mercator pixels, not equal latitude steps.
export function regionCells(bounds: Bounds, rows: number, cols: number): TerrainCell[] {
  if (![rows, cols].every(n => Number.isInteger(n) && n >= 1 && n <= 24)) return []
  const rad = Math.PI / 180
  const project = (lat: number) => Math.asinh(Math.tan(lat * rad))
  const top = project(bounds.north)
  const dy = (project(bounds.south) - top) / rows
  const dx = (bounds.east - bounds.west) / cols
  const at = (row: number, col: number): Position => [
    Math.atan(Math.sinh(top + dy * row)) / rad, bounds.west + dx * col,
  ]
  return Array.from({ length: rows * cols }, (_, i) => {
    const row = Math.floor(i / cols), col = i % cols
    return { id: i + 1, row, col, nw: at(row, col), se: at(row + 1, col + 1),
      center: at(row + 0.5, col + 0.5), cover: null, score: null, elevation_m: null, missing: null }
  })
}

// Positions are expressed in cells from the north-west corner. Interpolation
// applies to display pixels only. Never colour a missing cell or change its peers.
const smooth = (t: number) => t * t * (3 - 2 * t)
export function sample(values: Scores, y: number, x: number, raw = false): number | null {
  const cy = Math.floor(y), cx = Math.floor(x)
  const cell = values[cy]?.[cx]
  if (cell == null || raw) return cell ?? null
  const row = Math.floor(y - 0.5), col = Math.floor(x - 0.5)
  const fy = smooth(y - 0.5 - row), fx = smooth(x - 0.5 - col)
  let value = 0, weight = 0
  for (let r = 0; r < 2; r++) {
    for (let c = 0; c < 2; c++) {
      const v = values[row + r]?.[col + c]
      if (v == null) continue
      // Two holes sharing a corner must not connect otherwise isolated values.
      if (values[cy]?.[col + c] == null && values[row + r]?.[cx] == null) continue
      const w = (r ? fy : 1 - fy) * (c ? fx : 1 - fx)
      value += v * w
      weight += w
    }
  }
  return weight > 0 ? value / weight : cell
}

export function routeCells(result: TerrainResult) {
  if (result.local?.route) return result.local.route.map(p => ({ ...result.cells[p.cell_id - 1]!, center: p.center }))
  return (result.path_coords ?? []).map(([row, col]) => result.cells[row * result.cols + col]!)
}

// Do not re-anchor a response to a new viewport or guess a transposed shape.
export function verifyRegistration(result: TerrainResult, request: Bounds & {
  rows: number; cols: number; start_point: string
}, id: string) {
  const { rows, cols } = request
  const expected = regionCells(request, rows, cols)
  const close = (a: number, b: number) => Math.abs(a - b) < 1e-8
  const same = (a: Position, b: Position) => close(a[0], b[0]) && close(a[1], b[1])
  if (result?.snapshot_id !== id || result.rows !== rows || result.cols !== cols ||
      !(['west', 'north', 'east', 'south'] as const).every(k => close(result.bounds[k], request[k])) ||
      result.start_point.join(',') !== request.start_point || result.cells.length !== rows * cols ||
      result.threat_matrix.length !== rows || result.threat_matrix.some(row => row.length !== cols) ||
      !expected.every((cell, i) => {
        const p = result.cells[i]!
        return p.id === cell.id && p.row === cell.row && p.col === cell.col &&
          same(p.center, cell.center) && same(p.nw, cell.nw) && same(p.se, cell.se) &&
          p.score === result.threat_matrix[p.row]![p.col] &&
          (p.missing ? p.score == null : Number.isFinite(p.score))
      }) || result.path_coords?.some(([r, c]) => !Number.isInteger(r) || !Number.isInteger(c) ||
        (result.threat_matrix[r]?.[c] == null && !result.local?.layers[r * cols + c + 1]))) {
    throw new Error('返回的选区、网格或路径与请求不符，已停止加载该图层。')
  }
}

// Check the provenance and null mask before replacing a usable result.
// A score of zero is valid and must remain distinguishable from no decision.
export function verifyEvidence(result: TerrainResult, profile: Profile, revision: number) {
  const meta = result.evidence
  if (!meta || meta.version !== 'evidence-v1' || meta.profile !== profile ||
      !['surface', 'shore', 'relief'].includes(profile) || !Number.isFinite(meta.threshold) ||
      result.revision !== revision || !Number.isInteger(revision) || revision < 1) {
    throw new Error('快照版本或初查类型不匹配，未加载判读结果。')
  }
  const counts = { success: 0, abstained: 0, failed: 0, not_requested: 0 }
  const models = { ...counts }
  const expected: Record<Decision, Quality[]> = {
    success: ['complete', 'partial'], failed: ['failed'],
    abstained: ['insufficient'], not_requested: ['missing'],
  }
  const image = result.image_size
  const keys = ['cover', 'boundary', 'features', 'elevation', 'slope']
  const required = profile === 'relief' ? ['slope'] : ['cover', 'boundary', 'features']
  for (const c of result.cells) {
    const scored = c.status === 'success'
    const w = image[0] / result.cols, h = image[1] / result.rows
    const window = [c.col*w, c.row*h, (c.col+1)*w, (c.row+1)*h]
    if (!expected[c.status]?.includes(c.quality) || !Object.hasOwn(models, c.model_status) ||
        !Array.isArray(c.facts) || c.facts.length !== keys.length ||
        !Number.isInteger(c.observation_revision) || c.observation_revision < 1 || c.observation_revision > revision ||
        c.facts.some((f, i) => f.key !== keys[i] || !Object.hasOwn(counts, f.status) ||
          f.required !== required.includes(f.key) || (f.status === 'success') !== (f.value != null) ||
          (f.status === 'success' ? !f.evidence : !f.reason) ||
          (f.points != null && (!scored || !f.required || !Number.isFinite(f.points)))) ||
        !window.every((v, i) => c.pixel_window?.[i] === v) ||
        scored !== (c.score != null) || (scored && (
          !Number.isFinite(c.score) || c.score! < 0 || c.score! > 100 || c.facts.some(f => f.required && f.status !== 'success') ||
          Math.abs(c.facts.reduce((sum, f) => sum + (f.points ?? 0), 0) - c.score!) > 0.001))) {
      throw new Error('格 ' + c.id + ' 的依据、分值或位置不一致。')
    }
    counts[c.status]++
    models[c.model_status]++
  }
  for (const key of Object.keys(counts) as Decision[]) {
    if (counts[key] !== meta.counts[key] || models[key] !== meta.model_counts[key]) {
      throw new Error('判读计数与分块明细不一致。')
    }
  }
  if (result.patrol_points.some(p => {
    const layer = result.local?.layers[p.cell_id]
    const score = layer ? layer.children[(p.child_id ?? 0)-1]?.score : result.cells[p.cell_id - 1]?.score
    return (score ?? -1) < meta.threshold
  })) {
    throw new Error('候选中存在不满足初查条件的格子。')
  }
}

// Older evidence-v1 reports only contain the primary action.
export function retryActions(cell: Pick<AnalyzedCell, 'retry' | 'retry_actions'>): Retry[] {
  return cell.retry_actions ?? (cell.retry ? [cell.retry] : [])
}

export function reviewQueue(result: TerrainResult) {
  return result.cells.filter(c => c.quality !== 'complete')
    .sort((a, b) => Number(a.quality === 'partial') - Number(b.quality === 'partial') || a.id - b.id)
}
