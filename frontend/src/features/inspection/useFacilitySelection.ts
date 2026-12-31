import { computed, ref } from 'vue'
import { requestError, runs } from '@/components/dashboard/inspectionHistory'
import { containingCell, type Facility, type LocatedFacility } from '@/components/dashboard/facilities'
import type { Cell, Position } from '@/components/dashboard/inspectionPlan'
import { tag } from '../planning/stops'
import type { useInspectionRun } from './useInspectionRun'

export function useFacilitySelection(run: ReturnType<typeof useInspectionRun>,
                                     showPanel: () => void, focusHeading: () => void) {
  const { locked, data, version, facilities, located, visibleFacilities, feedback, busy, pointInfo,
    pointLabel, start, ids, due, savingResult } = run
  const configuring = ref(!run.runId && !run.queueId)
  const picker = ref<{ cell: number | null; position: Position | null } | null>(null)
  const pickerError = ref('')
  const pickerFacilities = computed(() => visibleFacilities.value
    .filter(entry => !picker.value?.cell || entry.cell.id === picker.value.cell).map(entry => entry.facility))
  function showLibrary() {
    configuring.value = false
    showPanel()
    pickerError.value = ''
    activePoint.value = null
    picker.value = { cell: null, position: null }
  }
  const mapTools = [
    { value: 'start', label: '设置起点', hint: '点击可用格设置共同起点。' },
    { value: 'point', label: '选设施', hint: '点已有设施查看详情，也可在地图上登记新设施。' },
    { value: 'temp', label: '临时点', hint: '点击实际位置新增临时检查点，仅用于本任务。可在详情中关联待定位事项。' },
    { value: 'due', label: '标记到期', hint: '点格子标记到期，再点取消；新格子会加入检查点。' },
  ] as const
  type MapTool = typeof mapTools[number]['value']
  const tool = ref<MapTool>('start')
  const toolHint = computed(() => {
    if (version.value !== 1 && tool.value === 'point') return '点设施查看详情，点地图位置登记或选择同格设施。'
    if (version.value !== 1 && tool.value === 'due') return '点设施标记到期；同格多处可在详情中分别标记。'
    return mapTools.find(mode => mode.value === tool.value)?.hint
  })
  function chooseTool(mode: MapTool) {
    configuring.value = false
    tool.value = mode
    activePoint.value = null
    picker.value = null
    feedback.value = ''
  }
  const activePoint = ref<number | null>(null)
  const activeInfo = computed(() => activePoint.value === null ? undefined : pointInfo.value[activePoint.value])
  function openDetails(id: number) {
    configuring.value = false
    showPanel()
    picker.value = null
    activePoint.value = id
    focusHeading()
  }
  function removePoint(id: number) {
    if (locked || run.sample || busy.value || run.removalError([id])) return
    ids.value = ids.value.filter(point => point !== id)
    due.value = due.value.filter(point => point !== id)
    run.planner.draft.forget([id])
    delete pointInfo.value[id]
    activePoint.value = null
  }
  function addFacility(id: number) {
    const entry = located.value.get(id)
    if (locked || run.sample || id <= 0 || !entry || entry.cell.missing) return
    if (!ids.value.includes(id)) {
      ids.value.push(id)
      pointInfo.value[id] = { name: entry.facility.name, items: entry.facility.items }
    }
    openDetails(id)
  }

  let lastRegistration = { signature: '', key: '' }
  async function registerFacility(name: string, items: string) {
    const position = picker.value?.position
    if (!position || busy.value || locked || run.sample) return
    const payload = { name, items, lat: position[0], lng: position[1] }
    const signature = JSON.stringify(payload)
    if (lastRegistration.signature !== signature) lastRegistration = { signature, key: crypto.randomUUID() }
    busy.value = true
    pickerError.value = ''
    try {
      const { data: f } = await runs.post<Facility>('facilities', { ...payload, requestId: lastRegistration.key })
      facilities.value = [...facilities.value.filter(old => old.id !== f.id), f]
      addFacility(f.id)
      lastRegistration.signature = ''
    } catch (err) { pickerError.value = requestError(err) }
    finally { busy.value = false }
  }

  function toggleDue(id: number) {
    if (locked || busy.value || run.sample) return
    if (run.queue.fieldRefs.value.some(i => i.point === id)) {
      feedback.value = '今日队列带入的复查须保留到期标记。'
      return
    }
    due.value = due.value.includes(id) ? due.value.filter(point => point !== id) : [...due.value, id]
    feedback.value = pointLabel(id) + (due.value.includes(id) ? '已标记到期。' : '已取消到期标记。')
  }
  function selectMarker(entry: LocatedFacility) {
    if (busy.value || savingResult.value) return
    const { facility: f, cell } = entry
    if (!locked && tool.value === 'start') return select(cell, [f.lat, f.lng])
    if (ids.value.includes(f.id)) {
      openDetails(f.id)
      if (!locked && tool.value === 'due') toggleDue(f.id)
    } else select(cell, [f.lat, f.lng])
  }
  function select(cell: Cell, position: Position) {
    if (busy.value || savingResult.value) return
    if (version.value !== 1 && data.value) cell = containingCell(data.value.cells, ...position) ?? cell
    feedback.value = '格 ' + cell.id + ' · ' + (cell.cover ?? (cell.classification_status === 'failed' ? '地表识别失败' : '无地表分类')) + ' · ' +
      (cell.elevation_m === null ? '高程缺失' : cell.elevation_m + ' m')
    if (cell.missing) { feedback.value += ' · ' + cell.missing; return }
    if (run.sample) {
      if (ids.value.includes(-cell.id)) openDetails(-cell.id)
      return
    }
    if (!locked && tool.value === 'temp') {
      const p = run.planner.draft.add(position)
      pointInfo.value[p.id] = { name: '临时点 ' + tag(p.id), items: '' }
      ids.value.push(p.id)
      feedback.value = tag(p.id) + ' 仅用于本任务，未登记设施。'
      openDetails(p.id)
      return
    }
    if (version.value !== 1 && (locked || tool.value !== 'start')) {
      activePoint.value = null
      pickerError.value = ''
      configuring.value = false
      showPanel()
      picker.value = { cell: cell.id, position: locked ? null : position }
      return
    }
    if (locked) {
      if (ids.value.includes(cell.id)) openDetails(cell.id)
    } else if (tool.value === 'start') {
      start.value = cell
      tool.value = 'point'
      feedback.value = cell.id + ' 号格已设为共同起点。'
    } else {
      if (!ids.value.includes(cell.id)) ids.value.push(cell.id)
      pointInfo.value[cell.id] ??= { name: '', items: '' }
      if (tool.value === 'due') {
        toggleDue(cell.id)
        activePoint.value = null
      } else openDetails(cell.id)
    }
  }

  return {
    configuring, picker, pickerFacilities, pickerError, mapTools, tool, toolHint, activePoint, activeInfo,
    showLibrary, chooseTool, openDetails, removePoint, addFacility, registerFacility, toggleDue, selectMarker, select,
  }
}
