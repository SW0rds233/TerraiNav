import { inject, type InjectionKey } from 'vue'
import type { useField } from './useField'

export const fieldKey: InjectionKey<ReturnType<typeof useField>> = Symbol('field')
export function useChecks() {
  const field = inject(fieldKey)
  if (!field) throw new Error('请在巡查工作台内查看现场核验。')
  return field
}
