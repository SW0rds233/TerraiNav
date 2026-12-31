import { shallowRef } from 'vue'
import { runs } from '../../components/dashboard/inspectionHistory'
import type { Facility } from '../../components/dashboard/facilities'
import type { SavedRun } from '../inspection/inspectionRequests'
import { todayDraft } from './work'
import type { FieldRef, Followup, Queue } from './types'

export function useToday() {
  const fieldRefs = shallowRef<FieldRef[]>([])
  const frozen = shallowRef<Followup[]>([])
  const batch = shallowRef<ReturnType<typeof todayDraft>>()
  async function load(id: string, today: string, signal: AbortSignal) {
    const [{ data: r }, { data: registry }, { data: queue }] = await Promise.all([
      runs.get<SavedRun>(id, { signal }),
      runs.get<Facility[]>('facilities', { signal }),
      runs.get<Queue>('field/queue', { signal }),
    ])
    if (!r.snapshot?.image || !r.snapshot.cells[r.start - 1]) throw new Error('原选区不完整，请另选一份快照。')
    const draft = todayDraft(queue.items, registry, r.snapshot, today)
    batch.value = draft
    fieldRefs.value = draft.refs
    return { r, registry, draft }
  }
  return { batch, fieldRefs, frozen, load }
}
