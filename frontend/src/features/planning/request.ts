import type { DraftRun, PlanInput } from './types'

export function previewPayload(r: PlanInput) {
  const { rows, cols, cells, bounds } = r.snapshot
  return {
    version: r.version, start: r.start, points: [...r.points], due: [...r.due], speed: r.speed, budget: r.budget,
    temporary: r.temporary.map(p => ({ ...p })), planning: r.planning, handoff: r.handoff,
    ...(r.fieldRefs?.length ? { fieldRefs: r.fieldRefs.map(({ id, point, revision }) => ({ id, point, revision })) } : {}),
    snapshot: { rows, cols, bounds, cells: cells.map(({ id, nw, se, center, missing }) => ({ id, nw, se, center, missing })) },
  }
}
export type Preview = ReturnType<typeof previewPayload>

export function freezePayload(r: DraftRun, planKey: string) {
  const { name, facilities, pointInfo, classified, snapshot } = r
  return { ...previewPayload(r), name, facilities, pointInfo, classified, snapshot, planKey }
}
