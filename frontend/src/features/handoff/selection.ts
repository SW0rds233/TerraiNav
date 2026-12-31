import type { Choice, Source, Suggestion } from './types'

export const sameSource = (a: Source, b: Source) => a.history_id === b.history_id && a.snapshot_id === b.snapshot_id &&
  a.source_revision === b.source_revision && a.branch_id === b.branch_id && a.revision === b.revision

function replace(choices: Choice[], row: Choice) {
  const found = choices.some(c => c.key === row.key)
  return found ? choices.map(c => c.key === row.key ? row : c) : [...choices, row]
}

export function assign(choices: Choice[], item: Suggestion, id: number) {
  if (!item.options.includes(id)) throw new Error('该设施不在当前事项可选范围内。')
  const saved = choices.find(c => c.key === item.key)
  const prev = saved?.action === 'assign' ? saved : undefined
  if (prev?.must.includes(id)) throw new Error('请先解除本次必查。')
  const selected = prev?.ids.includes(id)
  const ids = selected ? prev!.ids.filter(n => n !== id) : [...(prev?.ids ?? []), id]
  if (!ids.length) return choices.filter(c => c.key !== item.key)
  const locks = prev?.must ?? []
  const must = !selected && item.kind === 'must' ? [...locks, id] : locks
  return replace(choices, { key: item.key, action: 'assign', ids, must, reason: prev?.reason ?? '' })
}

export function mark(choices: Choice[], item: Suggestion, id: number, reason = '') {
  const prev = choices.find(c => c.key === item.key)
  if (!prev?.ids.includes(id)) throw new Error('请先选中设施。')
  const release = prev.must.includes(id)
  if (release && (!reason.trim() || reason.trim().length > 300)) throw new Error('请填写解除必查的理由，最多 300 字。')
  return replace(choices, { ...prev, must: release ? prev.must.filter(n => n !== id) : [...prev.must, id],
    reason: release ? reason.trim() : prev.reason })
}

export function decide(choices: Choice[], item: Suggestion, action: 'reset' | 'exclude' | 'defer', reason = '') {
  if (choices.find(c => c.key === item.key)?.must.length) throw new Error('请先解除本次必查。')
  if (action === 'reset') return choices.filter(c => c.key !== item.key)
  if (!reason.trim() || reason.trim().length > 300) throw new Error('请填写决定理由，最多 300 字。')
  return replace(choices, { key: item.key, action, ids: [], must: [], reason: reason.trim() })
}

export function summarize(items: Suggestion[], choices: Choice[]) {
  const selected = new Map(choices.map(c => [c.key, c]))
  const points = [...new Set(choices.flatMap(c => c.ids))]
  const required = new Set(choices.flatMap(c => c.must))
  const pending = items.filter(i => i.kind !== 'manual' && !selected.has(i.key) && i.kind !== 'defer')
  return { points, must: points.filter(id => required.has(id)), pending: pending.length,
    unlocated: pending.filter(i => !i.options.length).length,
    excluded: choices.filter(c => c.action === 'exclude').length }
}

export function validateChoices(items: Suggestion[], choices: Choice[]) {
  const allowed = new Map(items.map(i => [i.key, i.options]))
  if (new Set(choices.map(c => c.key)).size !== choices.length || choices.some(c => !allowed.has(c.key) ||
      c.ids.some(id => !allowed.get(c.key)!.includes(id)) || c.must.some(id => !c.ids.includes(id)))) {
    throw new Error('之前的选择与当前设施范围不符，请重新核对。')
  }
}
