import type { Issue, Source } from './types'
import { code } from '../review/reviewFormat'

const kinds = { auto: '自动候选', must: '必查要求', note: '意见', clue: '待核实', defer: '暂缓', dispute: '争议', manual: '补选设施' }
export function title(item: Issue) {
  const place = item.path ?? item.cells.slice(0, 3).map(code).join('、')
  const suffix = item.cells.length > 3 ? ' 等 ' + item.cells.length + ' 格' : ''
  return (item.area_m2 ? '区域 ' : '格 ') + place + suffix + ' · ' + kinds[item.kind]
}
export function version(ref: Source) {
  return ref.branch_id ? '复核 ' + ref.branch_id.slice(0,6) + ' · v' + ref.revision : '初查 v' + ref.source_revision
}
export function dates(item: Issue) {
  if (item.due) return '期限 ' + item.due
  if (item.valid_from || item.valid_to) return '适用 ' + (item.valid_from ?? '不限') + ' 至 ' + (item.valid_to ?? '不限')
  return item.observed_at ? '观察 ' + item.observed_at : ''
}
