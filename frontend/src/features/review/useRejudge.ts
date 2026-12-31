import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue'
import type { reviewService } from './reviewService'
import type { RejudgeItem, RequestPlan, SendPlan, VisualField } from './reviewTypes'

interface Options {
  branch: () => string
  revision: () => number
  scope: () => number[]
  session: () => string
  failure: (e: unknown) => string
}

export function useRejudge(api: Pick<typeof reviewService, 'plan' | 'ask'>, opts: Options) {
  const fields = ref<VisualField[]>(['boundary']), clue = ref('')
  const plan = shallowRef<SendPlan>()
  const answers = shallowRef<RejudgeItem[]>([])
  const loading = ref(false), error = ref('')
  const params = computed<RequestPlan>(() => ({ base_revision: opts.revision(),
    cell_ids: [...opts.scope()], fields: [...fields.value], clue: clue.value.trim() }))
  let request = new AbortController()
  let key = ''
  function invalidate() {
    request.abort()
    request = new AbortController()
    loading.value = false
    plan.value = undefined
    answers.value = []
    error.value = key = ''
  }
  watch([opts.session, opts.branch, () => JSON.stringify(params.value)], invalidate, { flush: 'sync' })
  onScopeDispose(() => request.abort())

  async function check() {
    if (loading.value || !params.value.clue || !fields.value.length || !opts.session()) return
    invalidate()
    const signal = request.signal
    loading.value = true
    try {
      const next = await api.plan(opts.branch(), params.value, opts.session(), signal)
      if (signal.aborted) return
      const sending = next.items.filter(i => i.status === 'send').map(i => i.cell_id)
      if (next.base_revision !== opts.revision() || next.items.map(i => i.cell_id).join() !== opts.scope().join() ||
          next.calls !== sending.length || next.send_ids?.join() !== sending.join() ||
          next.clue !== params.value.clue || [...next.fields].sort().join() !== [...params.value.fields].sort().join()) {
        throw new Error('发送清单与所选范围不符，请重新核对。')
      }
      plan.value = next
      key = crypto.randomUUID()
    } catch (e) { if (!signal.aborted) error.value = opts.failure(e) }
    finally { if (!signal.aborted) loading.value = false }
  }

  async function send() {
    const disclosed = plan.value
    if (!disclosed || loading.value || answers.value.length) return
    const signal = request.signal
    loading.value = true
    error.value = ''
    try {
      const body = { ...params.value, send_ids: disclosed.send_ids }
      const response = await api.ask(opts.branch(), body, disclosed.plan_id, key, opts.session(), signal)
      if (signal.aborted) return
      if (response.base_revision !== opts.revision() ||
          response.items.map(i => i.cell_id).join() !== opts.scope().join()) {
        throw new Error('已忽略与当前复核版本或范围不符的建议。')
      }
      answers.value = response.items
    } catch (e) { if (!signal.aborted) error.value = opts.failure(e) }
    finally { if (!signal.aborted) loading.value = false }
  }
  return { fields, clue, plan, answers, loading, error, check, send }
}
