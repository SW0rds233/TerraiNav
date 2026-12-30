import { sample, type Scores } from '../../components/dashboard/terrainGrid.ts'
import type { Study } from './localTypes'

// Map through the actual integer crop edges, including a final odd pixel.
function axis(layer: Study, t: number, horizontal: boolean) {
  const k = horizontal ? 0 : 1
  const px = Math.min(1, Math.max(0, t)) * layer.image_size[k]
  for (let i = 0; i < layer.size; i++) {
    const edge = layer.children[horizontal ? i : i * layer.size]!.pixel_window
    const end = edge[horizontal ? 2 : 3]
    if (px < end - 1e-9 || i === layer.size-1) {
      return i + Math.min(1 - 1e-12, Math.max(0, (px - edge[k]) / (end - edge[k])))
    }
  }
  return 0
}

export function childAt(layer: Study, y: number, x: number) {
  return layer.children[Math.floor(axis(layer, y, false))*layer.size + Math.floor(axis(layer, x, true))]!
}

const blend = (t: number) => t <= 0 ? 0 : t*t*(3-2*t)
export function adaptiveSampler(values: Scores, layers: Record<string, Study>) {
  const cols = values[0]!.length
  const patches = new Map<number, { layer: Study; scores: Scores }>()
  const nearby = new Set<number>()
  for (const [key, layer] of Object.entries(layers)) {
    const id = Number(key)
    const n = layer.size
    const scores = Array.from({ length: n }, (_, r) => layer.children.slice(r*n, (r+1)*n).map(c => c.score ?? null))
    patches.set(id, { layer, scores })
    for (let r = -1; r <= 1; r++) for (let c = -1; c <= 1; c++) nearby.add(id + r*cols + c)
  }

  type Patch = { layer: Study; scores: Scores }
  function at(row: number, col: number, y: number, x: number, raw = false) {
    if (values[row]?.[col] === undefined) return null
    const p = patches.get(row*cols+col+1)
    return p ? sample(p.scores, axis(p.layer, y-row, false), axis(p.layer, x-col, true), raw) : values[row]![col]!
  }
  function edge(p: Patch | undefined, t: number, horizontal: boolean) {
    const v = p ? axis(p.layer, t, horizontal) : t
    return blend(.5 - Math.min(v, (p?.layer.size ?? 1) - v))
  }
  // Blend each row across its own x knots first. The vertical interpolation
  // width also transitions across that seam, even when the two grids differ.
  return (y: number, x: number, raw = false): number | null => {
    const r = Math.floor(y), c = Math.floor(x), id = r*cols+c+1
    if (!nearby.has(id)) return sample(values, y, x, raw)
    const value = at(r, c, y, x, raw)
    if (raw || value == null) return value
    const rr = y-r < .5 ? r-1 : r+1, cc = x-c < .5 ? c-1 : c+1
    const p = patches.get(id), fx = edge(p, x-c, true)
    const side = fx ? at(r, cc, y, x) : null
    const row = side == null ? value : value*(1-fx) + side*fx
    let fy = edge(p, y-r, false)
    if (side != null) fy = fy*(1-fx) + fx*edge(patches.get(r*cols+cc+1), y-r, false)
    if (!fy || !values[rr]) return row
    const xWeight = edge(patches.get(rr*cols+c+1), x-c, true)
    const next = at(rr, c, y, x)
    const diagonal = xWeight && (side != null || next != null) ? at(rr, cc, y, x) : null
    if (next == null && diagonal == null) return row
    if (next == null) {
      const w = fy*xWeight
      return (row*(1-fy) + diagonal!*w)/(1-fy+w)
    }
    return row*(1-fy) + (diagonal == null ? next : next*(1-xWeight) + diagonal*xWeight)*fy
  }
}
