import type { Position } from '../../components/dashboard/inspectionPlan'
import type { Geometry, Shape } from './localTypes'

export function rectangle(a: Position, b: Position): Position[] {
  const n = Math.max(a[0], b[0]), s = Math.min(a[0], b[0])
  const w = Math.min(a[1], b[1]), e = Math.max(a[1], b[1])
  return [[n, w], [n, e], [s, e], [s, w]]
}

export function geometry(shape: Shape, vertices: Position[]): Geometry {
  return { shape, vertices: vertices.map(([lat, lng]) => [lat, lng]), crs: 'EPSG:4326' }
}

export const coverage = (n: number) => n > 0 && n < .001 ? '<0.1%' : Number((100*n).toFixed(1)) + '%'
export const area = (n: number) => n >= 10000 ? (n/10000).toFixed(2) + ' 公顷' : Number(n.toFixed(1)) + ' m²'
export const categories = { clue: '待核实线索', must: '局部必查', note: '意见', defer: '暂缓' }

// Simplify in screen pixels, then store only the resulting geographic vertices.
export function simplify(points: Position[], tolerance: number): Position[] {
  if (points.length < 3) return points
  const keep = new Set([0, points.length - 1])
  const segments: [number, number][] = [[0, points.length - 1]]
  while (segments.length && keep.size < 128) {
    const [i, j] = segments.pop()!
    const [x, y] = points[i]!, [u, v] = points[j]!
    const dx = u-x, dy = v-y
    let max = tolerance**2, best = 0
    for (let k = i+1; k < j; k++) {
      const [a, b] = points[k]!
      const t = Math.max(0, Math.min(1, ((a-x)*dx + (b-y)*dy) / (dx*dx+dy*dy || 1)))
      const d = (a-x-t*dx)**2 + (b-y-t*dy)**2
      if (d > max) { max = d; best = k }
    }
    if (best) {
      keep.add(best)
      segments.push([i,best], [best,j])
    }
  }
  return [...keep].sort((a,b) => a-b).map(i => points[i]!)
}
