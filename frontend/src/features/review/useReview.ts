import { computed, onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import type { TerrainResult } from '../../components/dashboard/terrainGrid'
import { verifyCopy, verifyProjection } from './verifyReview.ts'
import type { Branch, Edit, Preview, Proposal, ReviewView } from './reviewTypes'
import type { SpatialOp } from '../detail/localTypes'
import type { reviewService } from './reviewService'

interface Context {
  source: () => TerrainResult | null
  history: () => number | null
  failure: (reason: unknown) => string
}

export function useReview(api: typeof reviewService, context: Context) {
  const visible = ref(false), busy = ref(false), message = ref(''), error = ref('')
  const branches = shallowRef<Branch[]>([])
  const head = shallowRef<ReviewView>()
  const current = shallowRef<ReviewView>()
  const preview = shallowRef<Preview>()
  const pending = ref<Edit[]>([])
  const multiple = ref(false), selectedIds = ref<number[]>([])
  const panel = ref<'edit' | 'advice' | 'local' | 'versions' | 'selection'>('edit')
  let controller = new AbortController()
  let forkKey = ''
  let confirmation: { body: Proposal; key: string } | undefined

  const content = computed(() => preview.value ?? current.value)
  const result = computed(() => content.value?.result ?? context.source())
  const previous = computed(() => preview.value ? head.value?.result : undefined)
  const editable = computed(() => !!current.value && current.value.revision === head.value?.revision &&
    current.value.revision === current.value.head)
  const staleDraft = computed(() => !!head.value?.draft?.edits.length &&
    head.value.draft.base_revision !== head.value.revision)
  const dirty = computed(() => staleDraft.value ? !!pending.value.length
    : JSON.stringify(pending.value) !== JSON.stringify(head.value?.draft?.edits ?? []))
  const summary = computed(() => content.value?.summary)
  const label = computed(() => preview.value ? '预览 · 未采纳' : current.value ? '复核 v' + current.value.revision : '')

  function cancelPreview() {
    preview.value = undefined
    confirmation = undefined
    error.value = ''
  }
  function leave() {
    controller.abort()
    controller = new AbortController()
    busy.value = visible.value = multiple.value = false
    selectedIds.value = []
    branches.value = []
    current.value = head.value = undefined
    pending.value = []
    panel.value = 'edit'
    forkKey = message.value = ''
    cancelPreview()
  }
  watch([context.history, context.source], leave, { flush: 'sync' })
  onScopeDispose(() => controller.abort())

  async function run(operation: (signal: AbortSignal) => Promise<void>) {
    if (busy.value) return
    const signal = controller.signal
    busy.value = true
    message.value = error.value = ''
    try { await operation(signal) }
    catch (e) { if (!signal.aborted) error.value = context.failure(e) }
    finally { if (!signal.aborted) busy.value = false }
  }

  async function open() {
    visible.value = true
    if (current.value || !context.history()) return
    await run(async signal => {
      const rows = await api.list(context.history()!, signal)
      if (!signal.aborted) branches.value = rows
    })
  }

  function useHead(view: ReviewView) {
    head.value = current.value = view
    pending.value = staleDraft.value ? [] : (view.draft?.edits ?? []).map(item => ({ ...item }))
    if (staleDraft.value) message.value = '有旧版本草稿，请在待审清单核对后载入。'
    panel.value = pending.value.length ? 'selection' : 'edit'
    multiple.value = false
    selectedIds.value = []
    cancelPreview()
  }

  function load(id?: string) {
    return run(async signal => {
      const history = context.history()!
      if (!id && !forkKey) forkKey = crypto.randomUUID()
      const data = id ? await api.get(id, undefined, signal) : await api.fork(history, forkKey, signal)
      if (signal.aborted) return
      verifyCopy(context.source()!, history, data, id)
      forkKey = ''
      useHead(data)
    })
  }

  function inspect(number: number) {
    const latest = head.value
    if (!latest) return
    return run(async signal => {
      const view = number === latest.revision ? latest : await api.get(latest.branch_id, number, signal)
      if (signal.aborted) return
      verifyCopy(context.source()!, context.history()!, view, latest.branch_id, number)
      current.value = view
      multiple.value = false
      selectedIds.value = []
      cancelPreview()
    })
  }

  function choose(id: number) {
    if (!multiple.value || !visible.value || preview.value) return
    if (selectedIds.value.includes(id)) selectedIds.value = selectedIds.value.filter(i => i !== id)
    else if (selectedIds.value.length < 24) selectedIds.value.push(id)
    else error.value = '一次最多选择 24 格。'
  }

  function stage(items: Edit[]) {
    if (!editable.value || busy.value || !items.length) return
    const next = pending.value.filter(a => !items.some(b => a.cell_id === b.cell_id && a.field === b.field))
    if (next.length + items.length > 96) { error.value = '一次最多暂存 96 项。'; return }
    const replaced = pending.value.length - next.length
    pending.value = [...next, ...items]
    cancelPreview()
    message.value = '已加入待审 ' + items.length + ' 项' + (replaced ? '，替换同格同项 ' + replaced + ' 条。' : '。')
    panel.value = 'selection'
  }

  function saveDraft() {
    if (!editable.value || preview.value || !dirty.value) return
    const view = head.value!
    return run(async signal => {
      const draft = await api.draft(view.branch_id, view.revision, pending.value, view.draft?.generation ?? 0, signal)
      if (signal.aborted) return
      head.value = current.value = { ...view, draft }
      message.value = '草稿已保存，未修改采用结果。'
    })
  }

  function propose(undo?: number, spatial?: SpatialOp) {
    if (!head.value || (!undo && !editable.value)) return
    const base = head.value
    const body: Proposal = { base_revision: base.revision }
    if (undo) body.undo_revision = undo
    else if (spatial) body.spatial = spatial
    else body.edits = pending.value.map(item => ({ ...item }))
    return run(async signal => {
      const data = await api.preview(base.branch_id, body, signal)
      if (signal.aborted) return
      if (data.base_revision !== base.revision) throw new Error('预览已过期，请重试。')
      verifyProjection(context.source()!, data.result)
      preview.value = data
      confirmation = { body, key: crypto.randomUUID() }
    })
  }

  function confirm() {
    const p = preview.value, submit = confirmation, base = head.value
    if (!p?.edits.length || !submit || !base) return
    return run(async signal => {
      const saved = await api.apply(base.branch_id, submit.body, p.preview_id, submit.key, signal)
      if (signal.aborted) return
      verifyCopy(context.source()!, context.history()!, saved, base.branch_id, base.revision + 1)
      const leftovers = p.undo_revision || submit.body.spatial ? pending.value :
        p.outcomes.filter(r => r.status !== 'ready').map(r => pending.value[r.index]!)
      useHead(saved)
      if (leftovers.length) pending.value = leftovers
      panel.value = submit.body.spatial ? 'local' : 'versions'
      message.value = '已生成复核 v' + saved.revision + '，原报告保持不变。'
    })
  }

  return reactive({
    visible, busy, message, error, branches, current, head, preview, result, previous, summary, pending,
    editable, dirty, staleDraft, multiple, selectedIds, panel, label, open, leave, load, inspect,
    choose, stage, saveDraft, propose, cancelPreview, confirm,
  })
}

export type Review = ReturnType<typeof useReview>
