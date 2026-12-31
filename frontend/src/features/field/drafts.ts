import type { Check, TimeInput } from './types'

export function newDraft({ revision, status, verdict, note, reviewDate }: Check): Check {
  return { revision, status, verdict, note, reviewDate }
}

export function changed(draft: Check, saved: Check) {
  return draft.status !== saved.status || draft.note !== saved.note ||
    draft.verdict !== saved.verdict || draft.reviewDate !== saved.reviewDate
}

export function reviewConflict(draft: Check, current: Check, keep: boolean): Check {
  return keep ? { ...draft, revision: current.revision } : newDraft(current)
}

export function timeDraft(points: number[], saved: TimeInput | null): TimeInput {
  if (!saved) return { revision:0, departed:'', returned:'', visits:points.map(point => ({ point, arrival:'', finished:'' })) }
  const { revision, departed, returned, visits } = saved
  return { revision, departed, returned, visits: visits.map(({ point, arrival, finished }) => ({ point, arrival, finished })) }
}
