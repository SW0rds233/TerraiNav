import type { TerrainResult } from '../../components/dashboard/terrainGrid'
import type { Position } from '../../components/dashboard/inspectionPlan'
import type { Study } from './localTypes'

const rad = Math.PI / 180
const y = (lat: number) => Math.asinh(Math.tan(rad*lat))
const near = (a: Position, b: Position) => Math.abs(a[0]-b[0]) < 1e-8 && Math.abs(a[1]-b[1]) < 1e-8
function invalid(): never { throw new Error('精查影像、子格范围或证据与来源不符，已保留原图层。') }

export function verifyStudy(study: Study, result: TerrainResult) {
  const n = study.size, parent = result.cells[study.parent_id-1]
  const [w,h] = study.image_size
  if (!parent || parent.id !== study.parent_id || (n !== 2 && n !== 4) || study.snapshot_id !== result.snapshot_id ||
      study.parent_digest !== parent.image_digest || study.parent_window.join() !== parent.pixel_window.join() ||
      study.profile !== result.evidence.profile || study.rule_version !== result.evidence.version ||
      !Number.isInteger(w) || !Number.isInteger(h) || w < n || h < n || study.children.length !== n*n) invalid()
  const top = y(parent.nw[0]), left = parent.nw[1]
  const at = (x: number, v: number): Position => [
    Math.atan(Math.sinh(top + (y(parent.se[0])-top)*v/h))/rad, left + (parent.se[1]-left)*x/w,
  ]
  let known = 0
  for (const [i, cell] of study.children.entries()) {
    const row = Math.floor(i/n), col = i%n
    const x = Math.floor(col*w/n), xx = Math.floor((col+1)*w/n)
    const v = Math.floor(row*h/n), vv = Math.floor((row+1)*h/n)
    const path = [String(parent.id).padStart(2,'0'), n, row+1, col+1].join('/')
    if (cell.id !== i+1 || cell.path !== path || cell.parent_id !== parent.id || cell.row !== row || cell.col !== col ||
        cell.pixel_window.join() !== [x,v,xx,vv].join() || !near(cell.nw,at(x,v)) || !near(cell.se,at(xx,vv)) ||
        !near(cell.center,at((x+xx)/2,(v+vv)/2))) invalid()
    if (!cell.facts) {
      if (study.status === 'complete' || cell.score != null) invalid()
      continue
    }
    if (cell.facts.length !== 5 || cell.facts.some(f => f.locked || f.review) ||
        (cell.status === 'success') !== (cell.score != null)) invalid()
    if (cell.score != null) {
      if (!Number.isFinite(cell.score) || cell.score < 0 || cell.score > 100 ||
          cell.facts.some(f => f.required && f.status !== 'success') ||
          Math.abs(cell.facts.reduce((s,f) => s + (f.points ?? 0), 0)-cell.score) > .001) invalid()
      known++
    }
  }
  if (study.status === 'complete' && !known) invalid()
}

export function verifyLocal(data: TerrainResult) {
  const local = data.local
  if (!local) return
  let leaves = data.cells.length
  for (const [key, layer] of Object.entries(local.layers)) {
    if (String(layer.parent_id) !== key || layer.status !== 'complete') invalid()
    verifyStudy(layer, data)
    leaves += layer.children.length-1
  }
  for (const region of local.regions) {
    if (region.snapshot_id !== data.snapshot_id || region.grid.join() !== [data.rows,data.cols].join() ||
        region.geometry.crs !== 'EPSG:4326' || !region.matches.length ||
        region.matches.some(m => !data.cells[m.cell_id-1] || region.excluded.includes(m.cell_id) ||
          !(m.fraction > 0 && m.fraction <= 1))) invalid()
  }
  if (!Object.keys(local.layers).length) return
  if (local.stats?.leaves !== leaves || local.route?.length !== (data.path_coords?.length ?? 0) ||
      new Set(data.patrol_points.map(p => p.cell_id)).size !== data.patrol_points.length) invalid()
  for (const [i, point] of local.route.entries()) {
    const cell = data.cells[point.cell_id-1]
    const actual = point.child_id ? local.layers[point.cell_id]?.children[point.child_id-1] : cell
    if (!cell || !actual || !near(actual.center,point.center) ||
        [cell.row,cell.col].join() !== data.path_coords?.[i]?.join()) invalid()
  }
}
