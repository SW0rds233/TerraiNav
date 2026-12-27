import type { Bounds } from './facilities'
import type { Cell, Position } from './inspectionPlan'

export type Viewport = Bounds & { zoom: number }
export type TerrainCell = Cell & { score: number | null }
export type Scores = (number | null)[][]
export interface TerrainResult {
  snapshot_id: string
  bounds: Bounds
  rows: number
  cols: number
  start_point: [number, number]
  cells: TerrainCell[]
  image_size: [number, number]
  threat_matrix: Scores
  patrol_points: { cell_id: number; threat_reason: string; rank: number }[]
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
        result.threat_matrix[r]?.[c] == null)) {
    throw new Error('返回的选区、网格或路径与请求不符，已停止加载该图层。')
  }
}
