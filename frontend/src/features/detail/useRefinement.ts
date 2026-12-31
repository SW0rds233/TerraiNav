import { computed, onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import type { localService } from './localService'
import type { LocalContext } from './useRegion'
import type { LocalPlan, Study, StudyOptions } from './localTypes'
import { verifyStudy } from './verifyLocal.ts'

interface Options extends Omit<LocalContext, 'preview'> {
  parent: () => number
  session: () => string
}

export function useRefinement(api: Pick<typeof localService, 'plan' | 'perform'>, ctx: Options) {
  const size = ref<2 | 4>(2), mode = ref<'original' | 'higher'>('original')
  const reason = ref(''), budget = ref(4)
  const plan = shallowRef<LocalPlan>(), study = shallowRef<Study>()
  const checking = ref(false), running = ref(false), stopping = ref(false), error = ref('')
  const options = computed<StudyOptions>(() => ({ parent_id: ctx.parent(), size: size.value,
    mode: mode.value, budget: budget.value, reason: reason.value.trim() }))
  let active = new AbortController()
  let requestId = ''
  function invalidate() {
    active.abort()
    active = new AbortController()
    plan.value = study.value = undefined
    checking.value = running.value = stopping.value = false
    error.value = requestId = ''
  }
  watch([() => ctx.view()?.branch_id, () => ctx.view()?.revision, ctx.parent], () => {
    invalidate()
    reason.value = ''
    mode.value = 'original'
  }, { flush: 'sync' })
  watch([ctx.session, () => JSON.stringify(options.value)], invalidate, { flush: 'sync' })
  onScopeDispose(() => active.abort())

  async function check() {
    const view = ctx.view()
    if (!view || checking.value || running.value || !options.value.reason) return
    invalidate()
    checking.value = true
    const signal = active.signal
    try {
      const { plan: data, study: cached } = await api.plan(view.branch_id, view.revision, options.value, ctx.session(), signal)
      if (signal.aborted) return
      const ids = data.scheduled
      if (data.base_revision !== view.revision || data.snapshot_id !== view.result.snapshot_id ||
          data.parent_id !== ctx.parent() || data.size !== size.value || data.mode !== mode.value ||
          data.reason !== options.value.reason || data.budget !== budget.value ||
          !Number.isInteger(data.calls) || data.calls < 0 || data.calls > Math.min(ids.length, budget.value) ||
          new Set(ids).size !== ids.length || ids.some(i => !Number.isInteger(i) || i < 1 || i > size.value**2)) {
        throw new Error('调用清单与当前格、尺度或预算不符。')
      }
      if (cached) {
        verifyStudy(cached, view.result)
        if (cached.id !== data.study_id || cached.parent_id !== data.parent_id) throw new Error('已忽略旧精查。')
      }
      plan.value = data
      study.value = cached ?? undefined
      requestId = crypto.randomUUID()
    } catch (e) { if (!signal.aborted) error.value = ctx.failure(e) }
    finally { if (!signal.aborted) checking.value = false }
  }

  async function start() {
    const view = ctx.view(), confirmed = plan.value
    if (!view || !confirmed || confirmed.blocked || !confirmed.scheduled.length || running.value) return
    const signal = active.signal, token = ctx.session()
    const common = { base_revision: view.revision, request_id: requestId }
    const batch = new Set(confirmed.scheduled)
    running.value = true
    error.value = ''
    async function perform(action: 'start' | 'step' | 'pause', params: object) {
      const next = await api.perform(view!.branch_id, action, { ...params, ...common }, token, signal)
      if (signal.aborted) return
      verifyStudy(next, view!.result)
      if (next.id !== confirmed!.study_id || next.parent_id !== confirmed!.parent_id ||
          next.base_revision !== view!.revision || next.size !== confirmed!.size ||
          next.queue.some(i => !batch.has(i))) throw new Error('已停止不在确认范围内的请求。')
      study.value = next
      return next
    }
    try {
      let current = await perform('start', { ...options.value, plan_id: confirmed.plan_id })
      while (current?.status === 'running' && !signal.aborted) {
        if (stopping.value) {
          await perform('pause', { study_id: confirmed.study_id })
          break
        }
        const child_id = current.queue[0]
        if (child_id == null || !batch.delete(child_id)) throw new Error('子格顺序已变化，请重新核对。')
        current = await perform('step', { study_id: confirmed.study_id, child_id })
      }
      if (!signal.aborted) plan.value = undefined
    } catch (e) { if (!signal.aborted) error.value = ctx.failure(e) }
    finally { if (!signal.aborted) running.value = stopping.value = false }
  }
  function stop() { if (running.value) stopping.value = true }
  return reactive({ size, mode, budget, reason, plan, study, checking, running, stopping, error, check, start, stop, invalidate })
}
export type RefinementState = ReturnType<typeof useRefinement>
