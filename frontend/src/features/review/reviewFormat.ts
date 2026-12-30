import type { Fact, TerrainResult } from '../../components/dashboard/terrainGrid'
import type { RecordItem, VisualField } from './reviewTypes'

export const names: Record<RecordItem['field'], string> = {
  cover: '主要地物', boundary: '地物交界', features: '人工地物', elevation: '格心高程', slope: '邻域坡度',
  refinement: '子格分析', region: '区域标注',
  must: '必查要求', note: '意见', clue: '待核实线索', defer: '暂缓复核', revision: '本格修订',
}
export const options: Record<VisualField, string[]> = {
  cover: ['建筑', '道路', '植被', '水域', '裸地', '混合'], boundary: ['未见', '单一', '多处'],
  features: ['未见', '零散', '集中'],
}
export const actionText: Record<RecordItem['action'], string> = {
  set: '修订', confirm: '确认', dispute: '保留争议', unlock: '解除锁定', add: '登记', clear: '取消',
  refine: '采纳', restore: '恢复父格 · ', region: '新增', remove_region: '移除',
  accept_ai: '采用重判', reject_ai: '维持原判', undo: '撤销',
}
export const verdict = { support: '支持', oppose: '反对', insufficient: '证据不足' }
export const code = (n: number) => String(n).padStart(2, '0')
export const score = (n: number | null) => n == null ? '未评分' : n + ' 分'
export const ids = (list: number[]) => list.length ? list.map(code).join('、') : '无'
export const route = (data: TerrainResult) => data.local?.route?.length ? data.local.route.map(p => p.path).join(' → ') : data.path_coords?.length
  ? data.path_coords.map(([r, c]) => code(r * data.cols + c + 1)).join(' → ') : '无可用路线'
export function value(f?: Fact) {
  if (!f) return '—'
  if (f.status !== 'success') return f.disputed ? '待核实' : { abstained: '拒判', failed: '失败', not_requested: '未请求' }[f.status]
  return String(f.value) + (f.key === 'elevation' ? ' m' : f.key === 'slope' ? '°' : '')
}
export function describe(f?: Fact) {
  return value(f) + (f?.points == null ? '' : ' · +' + f.points)
}
export const title = (entry: Pick<RecordItem, 'cell_id' | 'action' | 'field'>) =>
  '格 ' + code(entry.cell_id) + ' · ' + actionText[entry.action] + names[entry.field]
