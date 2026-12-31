import type { Brief } from '../handoff/types'
import type { useDraft } from './useDraft'
import type { Settings, Strategy } from './types'

export const modeNames = { all: '例行全访', timed: '限时巡查', due: '到期复查' }
export const modes = Object.keys(modeNames) as Settings['mode'][]
export const strategies: Strategy[] = ['smart', 'entered', 'nearest']
export function strategyName(key: Strategy, cfg: Settings) {
  if (key === 'entered') return '录入顺序'
  if (key === 'nearest') return '就近巡查'
  return cfg.mode === 'all' ? '全访排序' : cfg.objective === 'value' ? '价值优先' : '覆盖优先'
}
export const reasons = {
  budget: '在含返程的预算内，已取覆盖最多、同覆盖耗时最短的组合。',
  sequence: '按所选顺序抵达时，剩余时间不足以检查并返程。',
  value: '预算有限，已优先安排合计优先值更高的组合。',
  search: '当前启发式方案未纳入这些点，仍可能有其他可行顺序。',
}

// Project task-only decisions for display. The original brief remains unchanged.
export function projectBrief(source: Brief | undefined, draft: ReturnType<typeof useDraft>): Brief | undefined {
  if (!source) return
  return { ...source, items: source.items.map(item => {
    if (item.action !== 'pending') return item
    const id = draft.linked.get(item.key)
    if (id) return { ...item, action: 'assign', ids: [id], must: item.kind === 'must' ? [id] : [] }
    const note = draft.settings.postponed[item.key]
    return note ? { ...item, action: 'defer', decision: note } : item
  }) }
}
