import { computed, reactive, ref, shallowRef, type Ref } from 'vue'
import type { Cell, Stop } from '../../components/dashboard/inspectionPlan'
import type { Facility, Snapshot } from '../../components/dashboard/facilities'
import type { Brief } from '../handoff/types'
import type { PointInfo } from '../inspection/inspectionRequests'
import { useDraft } from './useDraft.ts'
import { usePreview } from './usePreview.ts'
import { routeView } from './restore.ts'
import { freezePayload, previewPayload, type Preview } from './request.ts'
import type { Plan, PlanInput, RouteStats, Settings, TemporaryPoint } from './types'

interface Workspace {
  locked: boolean
  sample: boolean
  ids: Ref<number[]>
  brief: Ref<Brief | undefined>
  data: Ref<Snapshot | null>
  start: Ref<Cell | null>
  due: Ref<number[]>
  fieldRefs?: Ref<PlanInput['fieldRefs']>
  stopOf: (i: number) => Stop
}
export function usePlanner(ws: Workspace, load: (p: Preview, signal: AbortSignal) => Promise<Plan>) {
  const draft = useDraft(ws.ids, ws.brief, ws.locked, () => ws.fieldRefs?.value?.map(i => i.point) ?? [])
  const speed = ref(4), budget = ref(20)
  const archived = shallowRef<Plan | null>(null)
  const pinned = shallowRef<{ stats: RouteStats; budget: number; mode: string; required: number[] } | null>(null)
  const input = computed<PlanInput | null>(() => {
    const start = ws.start.value, snapshot = ws.data.value, brief = ws.brief.value
    if (ws.locked || !snapshot || !start || !ws.ids.value.length) return null
    return {
      version: 3, snapshot, start: start.id, points: [...ws.ids.value], due: [...ws.due.value],
      speed: speed.value, budget: budget.value, planning: draft.settings,
      fieldRefs: ws.fieldRefs?.value,
      temporary: draft.temporary.map(p => ({ ...p })),
      handoff: brief ? { id: brief.id, released: brief.released } : undefined,
    }
  })
  const preview = usePreview(computed(() => input.value && previewPayload(input.value)), load)
  const plan = computed(() => ws.locked ? archived.value : preview.plan.value)
  const view = computed(() => routeView(plan.value, ws.start.value, ws.stopOf))
  const canFreeze = computed(() => !ws.sample && !ws.locked && !!view.value && !preview.pending.value)
  const status = computed(() => {
    if (preview.error.value) return preview.error.value
    if (!ws.data.value) return '待固定选区'
    if (!ws.start.value) return '请选择可用起点'
    if (draft.unresolved.length) return '还有 ' + draft.unresolved.length + ' 项必查待定位或说明暂缓原因'
    if (!ws.ids.value.length) return '待添加检查点'
    if (preview.pending.value) return '正在试算…'
    const p = plan.value
    if (!p) return '暂无方案'
    if (p.status === 'infeasible') return '必查往返超时，至少需 ' + (Math.ceil(p.minimum! / 0.6) / 100).toFixed(2) + ' 分钟'
    if (p.status === 'unknown') return '本次启发式搜索未找到满足必查和返程的方案'
    if (p.status === 'conflict') return '当前策略漏查，请切换至推荐方案'
    if (p.status === 'empty') return !p.eligible.length ? '暂无到期或必查点' :
      p.choices.smart?.visits.length ? '当前策略未选中点，请切换至推荐方案' : '预算内未找到可往返的检查点'
    if (p.status === 'unlocated') return '必查事项尚未定位'
    return view.value ? '' : '路线与分段记录不一致'
  })
  function restore(settings: Settings, temporary: TemporaryPoint[], kmh: number, minutes: number, saved?: Plan) {
    speed.value = kmh
    budget.value = minutes
    draft.restore(settings, temporary)
    archived.value = ws.locked ? saved ?? null : null
    if (!ws.locked && saved?.selected) pinned.value = {
      stats: saved.selected, budget: minutes, mode: settings.mode, required: [...settings.required],
    }
  }
  function pin() {
    if (pinned.value) pinned.value = null
    else if (plan.value?.selected) pinned.value = {
      stats: plan.value.selected, budget: budget.value, mode: draft.controls.mode, required: [...draft.required],
    }
  }
  function freeze(name: string, facilities: Facility[], classified: boolean, pointInfo: Record<number, PointInfo>) {
    if (!canFreeze.value || !input.value || !plan.value) return null
    return freezePayload({ ...input.value, name, facilities, classified, pointInfo }, plan.value.key)
  }
  return reactive({ draft, speed, budget, plan, view, canFreeze, status, pin, pinned,
    loading: preview.pending, retry: preview.refresh, failed: preview.error, locked: ws.locked,
    sample: ws.sample, restore, freeze })
}
