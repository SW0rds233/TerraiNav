import { computed, ref, shallowRef, watch, type Ref } from 'vue'
import type { Plan } from './types'
import type { Preview } from './request'

export function usePreview(input: Readonly<Ref<Preview | null>>,
  load: (request: Preview, signal: AbortSignal) => Promise<Plan>, delay = 170) {
  const pending = ref(false), error = ref(''), retry = ref(0)
  const resolved = shallowRef<{ input: Preview; plan: Plan }>()
  const plan = computed(() => resolved.value?.input === input.value ? resolved.value?.plan ?? null : null)
  watch([input, retry], ([request], _, cleanup) => {
    error.value = ''
    pending.value = !!request
    resolved.value = undefined
    if (!request) return
    const controller = new AbortController()
    const { signal } = controller
    const timer = setTimeout(async () => {
      try {
        const answer = await load(request, signal)
        if (!signal.aborted) resolved.value = { input: request, plan: answer }
      } catch (e) {
        if (!signal.aborted) error.value = (e as Error).message
      } finally {
        if (!signal.aborted) pending.value = false
      }
    }, delay)
    cleanup(() => { clearTimeout(timer); controller.abort() })
  }, { immediate: true })
  return { plan, pending, error, refresh: () => retry.value++ }
}
