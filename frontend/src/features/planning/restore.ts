import type { Cell, Stop } from '../../components/dashboard/inspectionPlan'
import type { SavedRun } from '../inspection/inspectionRequests'
import type { DraftRun, Plan } from './types'

// Copies of v1 cell stops keep their archived coordinates, never reinterpret grid IDs as F IDs.
export function restoreDraft(record: SavedRun): DraftRun {
  const legacy = record.version === 1
  const convert = (id: number) => legacy ? -id : id
  const points = record.points.map(convert)
  const due = record.due.map(convert)
  const pointInfo = Object.fromEntries(record.points.map(id => {
    const f = legacy ? undefined : record.facilities?.find(p => p.id === id)
    return [convert(id), { ...(record.pointInfo?.[id] ?? { name: f?.name ?? '原格 ' + id, items: f?.items ?? '' }) }]
  }))
  const temporary = legacy ? record.points.map(i => {
    const [lat, lng] = record.snapshot.cells[i-1]!.center
    return { id: -i, lat, lng, issue: null }
  }) : record.version === 3 ? record.temporary!.map(p => ({ ...p })) : []
  return {
    version: 3, snapshot: record.snapshot, name: record.name, classified: record.classified,
    start: record.start, points, pointInfo, due, speed: record.speed, budget: record.budget,
    temporary, facilities: legacy ? [] : record.facilities ?? [],
    planning: record.version === 3 ? record.planning! : {
      mode: due.length ? 'due' : 'all', strategy: record.reviewOrder ?? 'entered',
      objective: 'coverage', dwell: {}, weights: {}, postponed: {}, required: [],
    },
    handoff: record.handoff && { id: record.handoff.id, released: record.handoff.released },
  }
}

export function routeView(plan: Plan | null, start: Cell | null, stopOf: (i: number) => Stop) {
  const selected = plan?.selected
  if (!start || !selected || plan.status !== 'ok') return null
  const { visits, legs, deferred, seconds, metres } = selected
  if (legs.length !== visits.length + 1 || legs.at(-1)?.to !== null ||
      visits.some((i, k) => i !== legs[k]?.to)) return null
  const route = [start.center, ...visits.map(i => stopOf(i).center), start.center]
  return { route, visits, deferred, minutes: seconds/60, distance: metres }
}
