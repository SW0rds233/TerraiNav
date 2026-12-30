import { onScopeDispose, reactive, ref, watch } from 'vue'
import type { TerrainResult, Viewport } from '@/components/dashboard/terrainGrid'
import type { Palette, Surface } from '@/components/dashboard/terrainSurface'
import type { Bounds } from '@/components/dashboard/facilities'

type Overlay = { url: string; bounds: Bounds }
type LoadContour = (bounds: Viewport, signal: AbortSignal) => Promise<Overlay>

// View options belong to a map instance. Replacing one evidence revision should
// keep the operator's layer choices, including a manually hidden route.
export function useTerrainLayers(result: () => TerrainResult | null, loadContour: LoadContour) {
  const layers = reactive({
    grid: true, heat: true, path: true, compare: false,
    mode: 'continuous' as Surface, palette: 'field' as Palette,
    opacity: 64, pathOpacity: 95, contourOpacity: 70,
    contour: null as Overlay | null,
  })
  const contourBusy = ref(false)
  let pending: AbortController | undefined

  function clearContour() {
    pending?.abort()
    pending = undefined
    layers.contour = null
    contourBusy.value = false
  }
  onScopeDispose(clearContour)
  watch(() => layers.heat, visible => { if (!visible) layers.compare = false })
  watch(result, (next, previous) => {
    if (!next || (previous && previous.snapshot_id !== next.snapshot_id)) {
      clearContour()
      layers.compare = false
      layers.mode = 'continuous'
    }
    if (!next) return
    const hasRoute = !!next.path_coords?.length
    if (next.snapshot_id !== previous?.snapshot_id) {
      layers.heat = true
      layers.mode = next.evidence.counts.success ? 'continuous' : 'quality'
      layers.path = hasRoute
    } else if (!hasRoute || !previous?.path_coords?.length) {
      layers.path = hasRoute
    }
  }, { immediate: true })

  async function toggleContour(bounds: Viewport) {
    if (pending) return
    if (layers.contour) { clearContour(); return }
    const request = new AbortController()
    pending = request
    contourBusy.value = true
    try {
      const overlay = await loadContour(bounds, request.signal)
      if (request === pending) layers.contour = overlay
    } catch (error) {
      if (request === pending) throw error
    } finally {
      if (request === pending) {
        pending = undefined
        contourBusy.value = false
      }
    }
  }

  return { layers, contourBusy, toggleContour }
}
