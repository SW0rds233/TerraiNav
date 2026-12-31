import { computed, reactive, ref, type Ref } from 'vue'
import type { Brief } from '../handoff/types'
import type { Position } from '../../components/dashboard/inspectionPlan'
import type { Settings, TemporaryPoint } from './types'

export function useDraft(ids: Ref<number[]>, brief: Ref<Brief | undefined>, locked: boolean,
                         followups: () => number[] = () => []) {
  let serial = 0
  const temporary = ref<TemporaryPoint[]>([])
  const manual = ref<number[]>([])
  const controls = reactive<Omit<Settings, 'required'>>({
    mode: 'all', strategy: 'smart', objective: 'coverage', dwell: {}, weights: {}, postponed: {},
  })
  const pending = computed(() => brief.value?.items.filter(i => i.action === 'pending') ?? [])
  const linked = computed(() => new Map(temporary.value.filter(p => p.issue).map(p => [p.issue!, p.id])))
  const unresolved = computed(() => pending.value.filter(i =>
    i.kind === 'must' && !linked.value.has(i.key) && !controls.postponed[i.key]))
  const inherited = computed(() => {
    const source = brief.value
    const list = source?.must.filter(id => !source.released[id]) ?? []
    for (const item of pending.value) {
      const id = linked.value.get(item.key)
      if (id && item.kind === 'must') list.push(id)
    }
    return [...new Set([...list, ...followups()])]
  })
  const required = computed(() => ids.value.filter(i => inherited.value.includes(i) || manual.value.includes(i)))
  const settings = computed<Settings>(() => ({
    ...controls, required: [...required.value], postponed: { ...controls.postponed },
    dwell: Object.fromEntries(ids.value.map(i => [i, controls.dwell[i] ?? 60])),
    weights: Object.fromEntries(ids.value.map(i => [i, controls.weights[i] ?? 1])),
  }))
  function add([lat, lng]: Position) {
    const p = { id: --serial, lat, lng, issue: null }
    temporary.value.push(p)
    return p
  }
  function toggle(id: number) {
    if (locked || inherited.value.includes(id) || !ids.value.includes(id)) return
    manual.value = manual.value.includes(id) ? manual.value.filter(i => i !== id) : [...manual.value, id]
  }
  function link(id: number, key: string | null) {
    const p = temporary.value.find(t => t.id === id)
    if (!p || locked || (key && (linked.value.has(key) || !pending.value.some(i => i.key === key)))) return
    p.issue = key
    if (key) delete controls.postponed[key]
  }
  function postpone(key: string, note: string | null) {
    if (locked || linked.value.has(key)) return
    if (note === null) delete controls.postponed[key]
    else if (note.trim() && note.trim().length <= 300) controls.postponed[key] = note.trim()
  }
  function forget(removed: number[]) {
    temporary.value = temporary.value.filter(p => !removed.includes(p.id))
    manual.value = manual.value.filter(i => !removed.includes(i))
    for (const id of removed) {
      delete controls.dwell[id]
      delete controls.weights[id]
    }
  }
  function restore(config: Settings, points: TemporaryPoint[]) {
    temporary.value = points.map(p => ({ ...p }))
    serial = Math.min(0, ...points.map(p => p.id))
    manual.value = config.required.filter(i => !inherited.value.includes(i))
    controls.mode = config.mode
    controls.strategy = config.strategy
    controls.objective = config.objective
    controls.dwell = { ...config.dwell }
    controls.weights = { ...config.weights }
    controls.postponed = { ...config.postponed }
  }
  return reactive({ controls, settings, required, inherited, unresolved, pending, linked,
    temporary, toggle, postpone, link, add, forget, restore })
}
