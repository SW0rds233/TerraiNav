import { computed, onScopeDispose, ref, shallowRef } from 'vue'
import axios from 'axios'
import { requestError, runs } from '@/components/dashboard/inspectionHistory'
import { useInspectionDay, type PointResult } from '@/components/dashboard/inspectionResults'
import { facilityStop, locateFacilities, type Facility, type Bounds, type Snapshot } from '@/components/dashboard/facilities'
import type { Cell, Stop } from '@/components/dashboard/inspectionPlan'
import { usePlanner } from '../planning/usePlanner'
import { mapStops, tag } from '../planning/stops'
import { benchmark } from '../planning/benchmark'
import { restoreDraft } from '../planning/restore'
import type { Plan } from '../planning/types'
import { useTransfer } from '../handoff/useTransfer'
import { useInspectionPlans } from './useInspectionPlans'
import { previewRegrid } from './regrid'
import { fetchInspectionSnapshot, loadInspectionRun, type PointInfo } from './inspectionRequests'

export function useInspectionRun(runId: string, locked: boolean, handoffId = '', sample = false) {
  const transfer = useTransfer(locked)
  const { brief } = transfer
  const controller = new AbortController()
  onScopeDispose(() => controller.abort())
  const taskName = ref('双任务巡查')
  const pendingBounds = ref<Bounds | null>(null)
  let saveId = crypto.randomUUID()
  const bounds = ref<(Bounds & { zoom: number }) | null>(null)
  const rows = ref(3), cols = ref(5)
  const classify = ref(false), busy = ref(false), error = ref(''), feedback = ref('')
  const data = shallowRef<Snapshot | null>(null)
  const version = ref<1 | 2 | 3>(3)
  const facilities = shallowRef<Facility[]>([])
  const start = shallowRef<Cell | null>(null)
  const ids = ref<number[]>([]), due = ref<number[]>([])
  const results = ref<Record<number, PointResult>>({})
  const pointInfo = ref<Record<number, PointInfo>>({})
  const planner = usePlanner({ locked, sample, ids, start, data, brief, due, stopOf }, async (input, signal) => {
    try { return (await runs.post<Plan>('plan', input, { signal })).data }
    catch (err) { throw new Error(requestError(err)) }
  })
  const required = computed(() => version.value === 3 ? planner.draft.required : transfer.required.value)
  const removalError = (removed: number[]) => {
    const blocked = removed.filter(id => required.value.includes(id))
    return blocked.length ? '请先解除必查再移出 ' + blocked.map(tag).join('、') : ''
  }
  const located = computed(() => locateFacilities(mapStops(facilities.value, planner.draft.temporary, pointInfo.value), data.value))
  const markers = computed(() => [...located.value.values()].filter(entry => !entry.cell.missing))
  const visibleFacilities = computed(() => markers.value.filter(entry => entry.facility.id > 0))
  function gridOf(id: number) { return version.value === 1 ? id : located.value.get(id)?.cell.id }
  function stopOf(id: number): Stop {
    return version.value === 1 ? data.value!.cells[id - 1]! : facilityStop(located.value.get(id)!.facility)
  }
  const savingResult = ref(false), resultError = ref('')
  const today = useInspectionDay()
  const reviewPoints = computed(() => ids.value.filter(id => {
    const r = results.value[id]
    return r ? Boolean(r.reviewDate && r.reviewDate <= today.value) : due.value.includes(id)
  }))
  async function saveResult(value: PointResult) {
    if (!locked || savingResult.value) return
    savingResult.value = true
    resultError.value = ''
    try {
      const { data: result } = await runs.put<PointResult>(runId + '/results/' + value.point, value)
      results.value[result.point] = result
    } catch (err) { resultError.value = requestError(err) }
    finally { savingResult.value = false }
  }
  function pointLabel(id: number) {
    const name = pointInfo.value[id]?.name.trim() || (version.value !== 1 ? located.value.get(id)?.facility.name : '')
    const cell = gridOf(id)
    return name ? name + '（' + cell + '号格）' : cell + '号格'
  }
  const available = computed(() => data.value?.cells.filter(c => !c.missing) ?? [])
  const legacy = useInspectionPlans(() => ({
    start: start.value, ordered: ids.value.map(stopOf), due: reviewPoints.value.map(stopOf),
  }))
  const { options: strategy, validParams, comparisons, reviewLabel, selectOrder, current } = legacy
  const visits = computed(() => version.value === 3 ? planner.view?.visits ?? [] : legacy.visits.value)
  const deferred = computed(() => version.value === 3 ? planner.view?.deferred ?? [] : legacy.deferred.value)
  const routes = computed(() => version.value !== 3 ? legacy.routes.value :
    strategy.showRoute && planner.view ? [{ route: planner.view.route, review: false, color: '#54ead6' }] : [])
  const selectedCells = computed(() => new Set(ids.value.map(gridOf).filter((n): n is number => n !== undefined)))
  const dueCells = computed(() => new Set(reviewPoints.value.map(gridOf).filter((n): n is number => n !== undefined)))
  const displayIds = computed(() => [...new Set([...visits.value, ...deferred.value, ...ids.value])])
  const capturedClassification = ref(false)
  const classificationFailures = computed(() => available.value.filter(c => c.classification_status === 'failed').length)

  async function restore() {
    if (sample) {
      const r = benchmark()
      taskName.value = r.name
      data.value = r.snapshot
      pointInfo.value = r.pointInfo
      ids.value = r.points
      start.value = r.snapshot.cells[r.start-1]!
      planner.restore(r.planning, r.temporary, r.speed, r.budget)
      return
    }
    if (!runId && !handoffId) return
    busy.value = true
    try {
      if (handoffId && !runId) {
        const draft = await transfer.loadTransfer(handoffId, controller.signal)
        if (controller.signal.aborted) return
        brief.value = draft.brief
        if (!draft.snapshot) throw new Error('归档原图无法核验。已保留清单，请返回来源检查图片。')
        taskName.value = draft.brief.name.slice(0, 190) + ' · 现场核查'
        rows.value = draft.snapshot.rows
        cols.value = draft.snapshot.cols
        facilities.value = draft.facilities
        data.value = draft.snapshot
        start.value = draft.start
        pointInfo.value = draft.pointInfo
        ids.value = draft.ids
        feedback.value = '已带入原图和事项。冻结前请核对必查位置。'
        return
      }
      const { record: r, results: savedResults, facilities: registry } =
        await loadInspectionRun(runId, locked, controller.signal)
      if (controller.signal.aborted) return
      const locations = locateFacilities(mapStops(registry, r.temporary ?? [], r.pointInfo ?? {}), r.snapshot)
      if (r.version !== 1 && r.points.some(id => !locations.has(id) || locations.get(id)!.cell.missing)) {
        throw new Error('无法定位任务中的检查点，原记录仍保留。')
      }
      brief.value = r.handoff
      version.value = r.version
      facilities.value = registry
      rows.value = r.snapshot.rows
      cols.value = r.snapshot.cols
      data.value = r.snapshot
      start.value = r.snapshot.cells[r.start - 1]!
      ids.value = r.points
      pointInfo.value = Object.fromEntries(r.points.map(id => {
        const f = located.value.get(id)?.facility
        return [id, r.pointInfo?.[id] ?? { name: f?.name ?? '', items: f?.items ?? '' }]
      }))
      due.value = r.due
      results.value = Object.fromEntries(savedResults.map(item => [item.point, item]))
      if (!locked || r.version === 3) {
        const draft = restoreDraft({ ...r, due: locked ? r.due : [...reviewPoints.value] })
        version.value = 3
        ids.value = draft.points
        due.value = draft.due
        pointInfo.value = draft.pointInfo
        planner.restore(draft.planning, draft.temporary, draft.speed, draft.budget, r.plan)
        if (!locked) results.value = {}
      }
      strategy.speed = r.speed
      strategy.budget = r.budget
      strategy.order = r.reviewOrder ?? 'entered'
      classify.value = r.classified
      capturedClassification.value = r.classified
      taskName.value = locked ? r.name : r.name.slice(0, 195) + '（副本）'
      feedback.value = locked ? (r.version === 3 ? '' : '旧版按保存参数重算，未冻结实际方案。') :
        r.version === 1 ? '旧格心已按原坐标复制为临时点。' : '副本可调整，冻结后将新增独立记录。'
    } catch (err) { error.value = requestError(err) }
    finally { busy.value = false }
  }

  async function save() {
    if (busy.value || !planner.canFreeze || !taskName.value.trim()) return
    const registry = ids.value.filter(i => i > 0).map(id => located.value.get(id)!.facility)
    const record = planner.freeze(taskName.value, registry, capturedClassification.value, pointInfo.value)
    if (!record) return
    busy.value = true
    error.value = ''
    try {
      await runs.post('', { id: saveId, name: taskName.value, record })
      return saveId
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.status === 409) {
        saveId = crypto.randomUUID()
        planner.retry()
      }
      error.value = requestError(err)
    } finally { busy.value = false }
  }

  async function capture(sameRegion: boolean, confirmRemoval: (labels: string[]) => boolean) {
    if (!bounds.value || busy.value || locked || sample) return
    if (![rows.value, cols.value].every(n => Number.isInteger(n) && n >= 1 && n <= 24)) {
      error.value = '行列数须为 1 至 24 的整数。'
      return
    }
    const request = { ...bounds.value, rows: rows.value, cols: cols.value, classify: classify.value }
    if (sameRegion && data.value) Object.assign(request, data.value.bounds, { zoom: data.value.zoom ?? request.zoom })
    pendingBounds.value = request
    busy.value = true
    error.value = ''
    try {
      const { next, registry } = await fetchInspectionSnapshot(request, controller.signal)
      const changes = previewRegrid({
        version: version.value, points: ids.value, due: due.value, start: start.value,
      }, mapStops(registry, planner.draft.temporary, pointInfo.value), next)
      const blocked = removalError(changes.removed)
      if (blocked) { error.value = blocked; return }
      if (changes.removed.length || changes.lostStart) {
        const labels = changes.removed.map(id => tag(id) + ' ' + pointLabel(id))
        if (changes.lostStart) labels.push('当前起点')
        if (!confirmRemoval(labels)) return
      }
      start.value = changes.start
      pointInfo.value = Object.fromEntries(changes.points.map(id => [id, pointInfo.value[id]!]))
      due.value = changes.due
      ids.value = changes.points
      planner.draft.forget(changes.removed)
      version.value = 3
      facilities.value = registry
      feedback.value = ''
      data.value = next
      capturedClassification.value = request.classify
      return next.bounds
    } catch (err) {
      error.value = requestError(err)
    } finally { busy.value = false; pendingBounds.value = null }
  }

  return {
    planner, markers, sample, runId, locked, taskName, pendingBounds, bounds, rows, cols, classify, busy, error, feedback, data,
    version, facilities, located, visibleFacilities, gridOf, stopOf, start, ids, due, results, savingResult,
    resultError, reviewPoints, saveResult, pointInfo, pointLabel, available, strategy, validParams, comparisons,
    current, reviewLabel, visits, deferred, routes, selectOrder, selectedCells, dueCells, displayIds,
    capturedClassification, classificationFailures, restore, save, capture,
    brief, required, removalError, release: transfer.release, relock: transfer.relock,
  }
}
