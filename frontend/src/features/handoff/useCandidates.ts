import { computed, onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import { assign, decide, mark, sameSource, summarize, validateChoices } from './selection.ts'
import type { handoffService } from './handoffService'
import type { CandidateBoard, Choice, Source, Suggestion } from './types'

interface Context {
  source: () => Source | undefined
  enter: (key: string) => void | Promise<unknown>
  failure: (e: unknown) => string
}

export function useCandidates(api: Pick<typeof handoffService,'catalog' | 'create'>, ctx: Context) {
  const visible = ref(false), busy = ref(false), error = ref('')
  const data = shallowRef<CandidateBoard>(), choices = shallowRef<Choice[]>([])
  const history = shallowRef<Choice[][]>([])
  const focus = ref(''), saved = ref('[]')
  const dirty = computed(() => JSON.stringify(choices.value) !== saved.value)
  const selected = computed(() => new Map(choices.value.map(c => [c.key,c])))
  const summary = computed(() => summarize(data.value?.items ?? [], choices.value))
  const active = computed(() => data.value?.items.find(i => i.key === focus.value))
  let controller = new AbortController()

  function reset() {
    controller.abort()
    controller = new AbortController()
    data.value = undefined
    visible.value = busy.value = false
    focus.value = error.value = ''
    choices.value = []
    history.value = []
    saved.value = '[]'
  }
  watch(() => JSON.stringify(ctx.source()), reset, { flush: 'sync' })
  onScopeDispose(() => controller.abort())

  async function open(refresh = false) {
    if (busy.value) return
    visible.value = true
    error.value = ''
    const source = ctx.source()
    if (!source) { error.value = '请先将报告保存到历史，再审阅选点。'; return }
    if (!refresh && data.value) return
    busy.value = true
    const signal = controller.signal
    try {
      const next = await api.catalog(source, signal)
      if (signal.aborted) return
      if (!sameSource(next.source, source)) throw new Error('来源已变化，请重新审阅。')
      const allowed = new Set(next.facilities.filter(f => f.available).map(f => f.id))
      if (next.items.some(i => i.options.some(id => !allowed.has(id)))) throw new Error('设施与位置不匹配。')
      const restored = dirty.value ? choices.value : next.previous?.choices ?? []
      validateChoices(next.items, restored)
      if (!dirty.value) {
        saved.value = JSON.stringify(restored)
        history.value = []
      }
      choices.value = restored
      data.value = next
      if (!active.value) focus.value = next.items[0]?.key ?? ''
    } catch (e) { if (!signal.aborted) error.value = ctx.failure(e) }
    finally { if (!signal.aborted) busy.value = false }
  }

  function change(update: () => Choice[]) {
    if (busy.value) return
    error.value = ''
    try {
      const changed = update()
      history.value = [...history.value.slice(-49), choices.value]
      choices.value = changed
    } catch (e) { error.value = ctx.failure(e) }
  }
  function undo() {
    const last = history.value.at(-1)
    if (!last || busy.value) return
    choices.value = last
    history.value = history.value.slice(0, -1)
    error.value = ''
  }
  function toggle(item: Suggestion, id: number) { change(() => assign(choices.value, item, id)) }
  function requireVisit(item: Suggestion, id: number, note?: string) {
    change(() => mark(choices.value, item, id, note))
  }
  function disposition(item: Suggestion, state: 'exclude'|'defer'|'reset', reason?: string) {
    change(() => decide(choices.value, item, state, reason))
  }
  async function send() {
    if (busy.value || !data.value) return
    const { source } = data.value
    const signal = controller.signal
    busy.value = true
    error.value = ''
    try {
      const draft = await api.create(source, choices.value, signal)
      if (signal.aborted) return
      if (!sameSource(source, draft.source) || draft.points.join() !== summary.value.points.join() ||
          draft.must.join() !== summary.value.must.join()) throw new Error('返回的设施或版本与确认内容不符。')
      saved.value = JSON.stringify(choices.value)
      data.value = { ...data.value, previous: { id: draft.id, choices: draft.choices } }
      await ctx.enter(draft.id)
    } catch (e) { if (!signal.aborted) error.value = ctx.failure(e) }
    finally { if (!signal.aborted) busy.value = false }
  }

  return reactive({ source: computed(ctx.source), visible, data, focus, busy, error, choices, history, selected, active, summary, dirty,
    open, undo, toggle, requireVisit, disposition, send })
}
export type Candidates = ReturnType<typeof useCandidates>
