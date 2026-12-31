import { containingCell, locateFacilities, type Facility, type Snapshot } from '../../components/dashboard/facilities.ts'
import type { Cell } from '../../components/dashboard/inspectionPlan'

interface Draft {
  version: 1 | 2 | 3
  points: number[]
  due: number[]
  start: Cell | null
}

// Compute the whole change before applying it. A v1 cell ID is never a facility ID.
export function previewRegrid(draft: Draft, registry: Facility[], next: Snapshot) {
  const locations = locateFacilities(registry, next)
  const points = draft.version !== 1 ? draft.points.filter(id => {
    const entry = locations.get(id)
    return entry && !entry.cell.missing
  }) : []
  const kept = new Set(points)
  const origin = draft.start && containingCell(next.cells, ...draft.start.center)
  const start = origin && !origin.missing ? origin : null
  return {
    start, points, due: draft.due.filter(id => kept.has(id)),
    lostStart: Boolean(draft.start && !start),
    removed: draft.points.filter(id => !kept.has(id)),
  }
}
