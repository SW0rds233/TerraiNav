import { inject, type InjectionKey } from 'vue'
import type { Local } from './useLocal'

export const localKey: InjectionKey<Local> = Symbol('terrain-detail')
export function localWorkspace() {
  const workspace = inject(localKey)
  if (!workspace) throw new Error('当前没有地形工作台。')
  return workspace
}
