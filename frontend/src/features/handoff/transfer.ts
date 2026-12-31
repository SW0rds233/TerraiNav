import { locateFacilities, type Facility } from '../../components/dashboard/facilities.ts'
import type { Brief, DraftResponse, FrozenIssue } from './types'

export function prepareDraft(response: DraftResponse, registry: Facility[], id: string) {
  const { handoff, snapshot, start } = response
  const ids = handoff.points
  const assigned = new Set(handoff.items.flatMap(i => i.ids))
  const required = new Set(handoff.items.flatMap(i => i.must))
  if (handoff.id !== id || new Set(ids).size !== ids.length || ids.length !== assigned.size ||
      ids.some(n => !assigned.has(n)) || handoff.must.length !== required.size ||
      handoff.must.some(n => !required.has(n) || !assigned.has(n))) {
    throw new Error('来源或已确认设施与本次清单不符。')
  }
  const placed = locateFacilities(registry, snapshot)
  const origin = start == null ? null : snapshot?.cells[start - 1]
  if (snapshot && (snapshot.cells.length !== snapshot.rows * snapshot.cols ||
      (start != null && (!origin || origin.id !== start || origin.missing)))) {
    throw new Error('地形网格或起点不匹配。')
  }
  const pointInfo = Object.fromEntries(ids.map(n => {
    const entry = placed.get(n)
    if (snapshot && (!entry || entry.cell.missing)) throw new Error('F-' + n + ' 已不在可用范围，请返回地形分析核对。')
    const f = entry?.facility ?? registry.find(f => f.id === n)
    if (!f) throw new Error('请核对设施库中的 F-' + n + '。')
    return [n, { name: f.name, items: f.items }]
  }))
  return { brief: { ...handoff, released: {} } as Brief, ids: [...ids], pointInfo, start: origin ?? null, snapshot }
}

export const lockIds = (brief?: Brief) => brief?.must.filter(n => !brief.released[n]) ?? []
export function checkRemoval(must: number[], removed: number[]) {
  const hit = removed.filter(n => must.includes(n))
  return hit.length ? '请先解除本次必查再移出 ' + hit.map(n => 'F-' + n).join('、') + '。' : ''
}
export function issueState(item: FrozenIssue, points: number[]) {
  if (item.action === 'exclude') return '已排除'
  if (item.action === 'defer') return '暂缓'
  if (item.action === 'pending') return item.located ? '待选择' : item.unavailable ? '待补图' : '待定位'
  const kept = item.ids.filter(n => points.includes(n)).length
  return !kept ? '已移出' : kept < item.ids.length ? '部分移出' : '已关联'
}
