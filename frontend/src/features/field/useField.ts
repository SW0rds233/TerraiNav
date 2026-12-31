import { computed, reactive, ref, onScopeDispose } from 'vue'
import { useExecution } from './useExecution.ts'
import { newDraft, changed, reviewConflict } from './drafts.ts'
import type { Assigned, Timing, Check, TimeInput } from './types'
import type { fieldService } from './service'
import type { PointResult } from '../../components/dashboard/inspectionResults'

interface Editor {
  draft: Check
  conflict?: Assigned
  error: string
  message: string
}

export function useField(run: string, api: typeof fieldService, update: (r: PointResult) => void) {
  const items = ref<Assigned[]>([]), timing = ref<Timing | null>(null)
  const edits = reactive<Record<number, Editor>>({})
  const loading = ref(false), saving = ref(false), error = ref(''), loaded = ref(false)
  const progress = useExecution(run, api, saving, timing)
  const controller = new AbortController()
  onScopeDispose(() => controller.abort())
  const filled = computed(() => items.value.filter(i => i.events.some(e => e.run === run)).length)
  const dirty = computed(() => items.value.some(i => {
    const edit = edits[i.id]
    return edit && (edit.conflict || changed(edit.draft, i))
  }))
  function edit(i: Assigned) {
    edits[i.id] ??= { draft: newDraft(i), error:'', message:'' }
    return edits[i.id]!
  }
  function at(point: number) { return items.value.filter(i => i.point === point) }
  function summarize(point: number) {
    const rows = at(point), first = rows[0]
    if (!first || !rows.some(i => i.revision || i.reviewDate)) return
    const n = rows.filter(i => i.active).length
    const status = rows.length === 1 ? first.status : n ? '待办 ' + n + '/' + rows.length : '已完成'
    update({ point, status, note:rows.length === 1 ? first.note : '请逐项回填',
      reviewDate:rows.map(i => i.reviewDate).filter(Boolean).sort()[0] || '',
      revision:Math.max(...rows.map(i => i.revision)) })
  }
  function replace(item: Assigned) {
    items.value = items.value.map(i => i.id === item.id ? item : i)
    summarize(item.point)
  }
  async function load(activate = false) {
    if (!run || loading.value || saving.value) return
    loading.value = true
    error.value = ''
    try {
      const result = await api.load(run, activate, controller.signal)
      if (controller.signal.aborted) return
      items.value = result.items
      progress.apply(result)
      loaded.value = true
      for (const point of new Set(result.items.map(i => i.point))) summarize(point)
    } catch (e) { error.value = api.failure(e) }
    finally { loading.value = false }
  }
  async function submit(item: Assigned) {
    const state = edit(item)
    if (saving.value || loading.value || state.conflict || state.draft.status === '待核验') return
    saving.value = true
    state.message = state.error = ''
    try {
      const saved = await api.save(run, item.id, newDraft(state.draft))
      replace(saved)
      state.draft = newDraft(saved)
      state.message = '已存为 v' + saved.revision
    } catch (e) {
      const current: Assigned | undefined = api.conflict(e)
      if (current?.id === item.id) {
        state.conflict = current
        replace(current)
      }
      state.error = api.failure(e)
    } finally { saving.value = false }
  }
  function reconcile(id: number, keep: boolean) {
    const state = edits[id]
    if (!state?.conflict) return
    state.draft = reviewConflict(state.draft, state.conflict, keep)
    state.conflict = undefined
    state.message = keep ? '已保留输入，请核对后重新提交。' : '已采用服务器版本。'
    state.error = ''
  }
  async function saveTime(input: TimeInput) {
    saving.value = true
    try { progress.manual(await api.timing(run, input)) }
    finally { saving.value = false }
  }
  async function promote(point: number, name: string, text: string) {
    saving.value = true
    try {
      const facility = await api.promote(run, point, name, text)
      for (const i of at(point)) i.facility = facility.id
    } finally { saving.value = false }
  }
  async function download() {
    error.value = ''
    saving.value = true
    try { await api.report(run) }
    catch (e) { error.value = api.failure(e) }
    finally { saving.value = false }
  }
  return reactive({ run, items, timing, progress, filled, dirty, edit, at, load, saving, loading, loaded,
    error, submit, reconcile, saveTime, promote, download })
}
