import { onScopeDispose, shallowReactive, watch } from 'vue'

// A history record may contain legacy URLs. Never send credentials to an arbitrary URL.
export function isReportPath(value: string) {
  return /^\/(?:uploads\/map_[a-f0-9]+|static\/output\/(?:heatmap|pathmap)_[a-f0-9_]+)\.png$/.test(value)
}

type ReadFile = (path: string, signal: AbortSignal) => Promise<Blob>

// A single object URL feeds Leaflet, the zoomed crop and the download link.
// Keep unchanged files alive across revisions. Ignore responses that arrive after release.
export function useReportMedia(paths: () => (string | null | undefined)[], read: ReadFile,
                               failed?: (path: string) => void) {
  const files = shallowReactive(new Map<string, string>())
  const pending = new Map<string, AbortController>()

  function release(path: string) {
    pending.get(path)?.abort()
    pending.delete(path)
    const url = files.get(path)
    if (url) URL.revokeObjectURL(url)
    files.delete(path)
  }

  watch(paths, values => {
    const active = new Set(values.filter((p): p is string => !!p && isReportPath(p)))
    for (const path of [...pending.keys(), ...files.keys()]) {
      if (!active.has(path)) release(path)
    }
    for (const path of active) {
      if (files.has(path) || pending.has(path)) continue
      const controller = new AbortController()
      pending.set(path, controller)
      read(path, controller.signal).then(blob => {
        if (!controller.signal.aborted) files.set(path, URL.createObjectURL(blob))
      }).catch(() => {
        if (!controller.signal.aborted) failed?.(path)
      }).finally(() => {
        if (pending.get(path) === controller) pending.delete(path)
      })
    }
  }, { immediate: true })
  onScopeDispose(() => {
    for (const path of [...pending.keys(), ...files.keys()]) release(path)
  })
  return (path: string) => files.get(path)
}
