import { inject, type InjectionKey } from 'vue'
import type { usePlanner } from './usePlanner'

export const planningKey: InjectionKey<ReturnType<typeof usePlanner>> = Symbol('inspection planning')
export function usePlanning() {
  const planning = inject(planningKey)
  if (!planning) throw new Error('缺少巡查编排上下文')
  return planning
}
