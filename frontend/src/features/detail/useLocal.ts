import { computed, onScopeDispose, reactive, ref, watch } from 'vue'
import type { Review } from '../review/useReview'
import type { SpatialOp } from './localTypes'
import { localService } from './localService'
import { useRefinement } from './useRefinement'
import { useRegion } from './useRegion'
import { failure } from '@/shared/http/client'

export type LocalTab = 'regions' | 'refine'
interface Workbench {
  session: () => string
  selected: () => number
  select: (n: number) => void
  zoom: (n: number) => void
  overview: () => void
  panel: (show: boolean) => void
}
export function useLocal(review: Review, desk: Workbench) {
  const tab = ref<LocalTab>('regions')
  const child = ref<number>()
  const view = () => review.current
  const active = computed(() => review.visible && !!view() && !review.preview && review.panel === 'local')
  const parent = computed(desk.selected)
  const data = computed(() => review.result?.local)
  const adopted = computed(() => data.value?.layers[parent.value])
  const run = useRefinement(localService, { view, parent: desk.selected, session: desk.session, failure })
  const region = useRegion(localService, { view, failure, preview })
  const study = computed(() => active.value && tab.value === 'refine' ? run.study ?? adopted.value : adopted.value)
  const selected = computed(() => child.value ? study.value?.children[child.value-1] : undefined)
  const picking = computed(() => active.value && tab.value === 'regions' && !!region.hit)
  const draft = computed(() => active.value && tab.value === 'refine' && run.study?.id !== adopted.value?.id
    ? run.study : undefined)
  const sketch = computed(() => active.value && tab.value === 'regions' ? region.drawing : undefined)
  const photo = ref(''), photoError = ref('')
  const pending = ref<LocalTab>()
  const target = computed(() => active.value && tab.value === 'refine' && study.value?.raster_digest ?
    study.value.id : undefined)

  watch([() => view()?.branch_id, target], async ([branch, key], _, cleanup) => {
    photo.value = photoError.value = ''
    if (!branch || !key) return
    const request = new AbortController()
    let url = ''
    cleanup(() => { request.abort(); if (url) URL.revokeObjectURL(url) })
    try {
      const payload = await localService.image(branch, key, request.signal)
      if (!request.signal.aborted) photo.value = url = URL.createObjectURL(payload)
    } catch { if (!request.signal.aborted) photoError.value = '局部原图暂不可用，仍可查看判读依据。' }
  }, { immediate: true })
  watch([parent, () => study.value?.id], () => { child.value = undefined }, { flush: 'sync' })
  watch(() => view()?.branch_id, id => {
    if (id && pending.value && review.visible) open(pending.value)
    if (!id) pending.value = undefined
  }, { flush: 'post' })
  watch(() => review.visible, shown => { if (!shown) pending.value = undefined })
  watch(sketch, (drawing, was) => {
    if (drawing) desk.panel(false)
    else if (was && review.visible) desk.panel(true)
  })
  onScopeDispose(() => run.stop())

  function preview(op: SpatialOp) {
    if (review.editable && !run.running && !review.busy) void review.propose(undefined, op)
  }
  function open(next: LocalTab, id?: number, index?: number) {
    if (review.preview || (run.running && (next !== 'refine' || (id && id !== parent.value)))) return
    if (id) desk.select(id)
    if (!view()) {
      pending.value = next
      void review.open()
    } else {
      pending.value = undefined
      review.visible = true
      review.multiple = false
      review.selectedIds = []
      review.panel = 'local'
      tab.value = next
      if (index) child.value = index
    }
    desk.panel(true)
  }
  function close() {
    if (run.running) return
    region.drawing = undefined
    review.panel = review.editable ? 'edit' : 'versions'
  }
  function mapSelect(id: number, index: number | undefined) {
    if (picking.value && region.toggle(id)) return true
    if (run.running && id !== parent.value) return true
    if (index && !review.multiple && !review.preview) {
      open('refine', id, index)
      return true
    }
    return false
  }
  function focus(id: number) {
    if (run.running && id !== parent.value) return
    desk.select(id)
    desk.zoom(id)
  }

  return reactive({ active, tab, parent, data, run, region, child, study, selected, adopted, photo, photoError,
    picking, draft, sketch, open, close, mapSelect, focus, preview, overview: desk.overview })
}
export type Local = ReturnType<typeof useLocal>
