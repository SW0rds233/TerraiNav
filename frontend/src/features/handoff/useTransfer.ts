import { computed, shallowRef } from 'vue'
import { runs } from '../../components/dashboard/inspectionHistory'
import type { Facility } from '../../components/dashboard/facilities'
import { handoffService } from './handoffService'
import { checkRemoval, lockIds, prepareDraft } from './transfer'
import type { Brief } from './types'

export function useTransfer(locked: boolean) {
  const brief = shallowRef<Brief>()
  const required = computed(() => lockIds(brief.value))
  async function loadTransfer(id: string, signal: AbortSignal) {
    const [data, registry] = await Promise.all([
      handoffService.get(id, signal), runs.get<Facility[]>('facilities', { signal }),
    ])
    return { ...prepareDraft(data, registry.data, id), facilities: registry.data }
  }
  function release(id: number, note: string) {
    if (locked || !brief.value || !required.value.includes(id)) return
    if (!note.trim() || note.trim().length > 300) throw new Error('请填写 1 至 300 字的解除理由。')
    brief.value = { ...brief.value, released: { ...brief.value.released, [id]: note.trim() } }
  }
  function relock(id: number) {
    if (locked || !brief.value?.released[id]) return
    const released = { ...brief.value.released }
    delete released[id]
    brief.value = { ...brief.value, released }
  }
  const reference = computed(() => brief.value ? { id: brief.value.id, released: brief.value.released } : undefined)
  const removalError = (ids: number[]) => checkRemoval(required.value, ids)
  return { brief, required, loadTransfer, release, relock, reference, removalError }
}
