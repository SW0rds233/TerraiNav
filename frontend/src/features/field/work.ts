import { locateFacilities, type Facility, type Snapshot } from '../../components/dashboard/facilities.ts'
import { sameSource } from '../handoff/selection.ts'
import type { Source } from '../handoff/types'
import type { FieldItem, FieldRef } from './types'

export function bucket(day: string, today: string) {
  return !day ? '未预约' : day < today ? '逾期' : day > today ? '未来' : '今日'
}

export function queueGroup(item: FieldItem, today: string) {
  return item.dispatch ? '已安排' : bucket(item.reviewDate, today)
}

export function dispatchLink(item: FieldItem) {
  if (!item.dispatch) return issueLink(item)
  return { name: 'map-analysis', query: { run:item.dispatch.run, point:item.dispatch.point, issue:item.id } }
}

export function todayDraft(items: FieldItem[], registry: Facility[], snapshot: Snapshot, today: string) {
  const located = locateFacilities(registry, snapshot)
  const byId = new Map(registry.map(f => [f.id, f]))
  const refs: FieldRef[] = [], included: FieldItem[] = []
  const skipped: { item: FieldItem; reason: string }[] = []
  const info = new Map<number, { name: string; items: string }>()
  for (const item of items) {
    if (item.dispatch || !item.active || !item.reviewDate || item.reviewDate > today) continue
    const f = item.facility && byId.get(item.facility)
    const cell = f ? located.get(f.id)?.cell : undefined
    if (!f || !cell || cell.missing) {
      skipped.push({ item, reason: !item.facility ? '尚未登记设施' : !f ? '找不到设施' : !cell ? '选区外' : '所在格缺图' })
      continue
    }
    info.set(f.id, { name: f.name, items: f.items })
    refs.push({ id: item.id, point: f.id, revision: item.revision })
    included.push(item)
  }
  return { ids: [...info.keys()], refs, pointInfo: Object.fromEntries(info), included, skipped }
}

export function evidenceItems(items: FieldItem[], source: Source, cell: number) {
  return items.filter(({ evidence }) => {
    return evidence && sameSource(evidence.source, source) && evidence.item.cells.includes(cell)
  })
}

export function evidenceLink(i: FieldItem) {
  if (!i.evidence) return undefined
  const { source, item } = i.evidence
  const cell = item.cells.includes(i.cell) ? i.cell : item.cells[0]
  return { name: 'terrain-analysis', query: {
    report: source.history_id, cell, ...(source.branch_id ? { branch: source.branch_id, revision: source.revision } : {}),
  } }
}

export function issueLink(item: FieldItem) {
  return { name: 'map-analysis', query: { run: item.originRun, point: item.originPoint, issue: item.id } }
}

export function localTime(value: string) {
  return new Date(value).toLocaleString('zh-CN', { timeZone:'Asia/Shanghai', hour12:false, dateStyle:'short', timeStyle:'short' })
}

export function dayOf(value: string) {
  return new Date(Date.parse(value) + 8 * 3600000).toISOString().slice(0,10)
}
