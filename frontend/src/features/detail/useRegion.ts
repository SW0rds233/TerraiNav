import { computed, onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import type { ReviewView } from '../review/reviewTypes'
import type { localService } from './localService'
import type { AreaKind, Mask, Match, Note, RegionSource, Shape, SpatialOp } from './localTypes'

export interface LocalContext {
  view: () => ReviewView | undefined
  failure: (e: unknown) => string
  preview: (op: SpatialOp) => void
}
export function useRegion(api: Pick<typeof localService, 'match' | 'sources'>, ctx: LocalContext) {
  const form = reactive({ category: 'clue' as AreaKind, reason: '', origin: '', start: '', end: '' })
  const drawing = ref<Shape>(), loading = ref(false), error = ref('')
  const hit = shallowRef<Match>(), sources = shallowRef<RegionSource[]>([])
  const excluded = ref<number[]>([])
  const kept = computed(() => (hit.value?.matches ?? []).filter(m => !excluded.value.includes(m.cell_id)))
  const keptArea = computed(() => kept.value.reduce((sum, m) => sum + m.area_m2, 0))
  let request = new AbortController()
  function reset() {
    request.abort()
    request = new AbortController()
    drawing.value = undefined
    hit.value = undefined
    loading.value = false
    error.value = ''
    excluded.value = []
  }
  watch([() => ctx.view()?.branch_id, () => ctx.view()?.revision], () => {
    reset()
    sources.value = []
    Object.assign(form, { category: 'clue', reason: '', origin: '', start: '', end: '' })
  }, { flush: 'sync' })
  onScopeDispose(() => request.abort())

  function draw(shape: Shape) {
    reset()
    drawing.value = shape
  }

  async function match(mask?: Mask) {
    const view = ctx.view()
    if (!view) return
    reset()
    const signal = request.signal
    loading.value = true
    try {
      if (!mask) {
        const rows = await api.sources(view.branch_id, signal)
        if (!signal.aborted) {
          sources.value = rows
          if (!rows.length) error.value = '其他复核副本中暂无可沿用的标注。'
        }
        return
      }
      const data = await api.match(view.branch_id, view.revision, mask, signal)
      if (signal.aborted) return
      const { rows, cols, snapshot_id } = view.result
      if (data.snapshot_id !== snapshot_id || data.grid[0] !== rows || data.grid[1] !== cols ||
          data.matches.some(h => !Number.isInteger(h.cell_id) || h.cell_id < 1 || h.cell_id > rows*cols ||
            !(h.fraction > 0 && h.fraction <= 1 && h.area_m2 > 0))) {
        throw new Error('交叠范围与当前网格不符。')
      }
      hit.value = data
    } catch (e) { if (!signal.aborted) error.value = ctx.failure(e) }
    finally { if (!signal.aborted) loading.value = false }
  }
  function toggle(id: number) {
    if (!hit.value?.matches.some(h => h.cell_id === id)) return false
    excluded.value = excluded.value.includes(id) ? excluded.value.filter(n => n !== id) : [...excluded.value, id]
    return true
  }
  function submit(note: Note) {
    const m = hit.value
    if (!m || !kept.value.length) return
    const base = { kind: 'region' as const, excluded: [...excluded.value].sort((a,b) => a-b) }
    ctx.preview(m.reference ? { ...base, reference: m.reference } : { ...base, geometry: m.geometry, ...note })
  }
  return reactive({ form, hit, drawing, error, loading, sources, excluded, kept, keptArea, draw, match, toggle, submit, reset })
}
export type RegionState = ReturnType<typeof useRegion>
