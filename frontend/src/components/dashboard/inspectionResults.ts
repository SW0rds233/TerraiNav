import { onBeforeUnmount, onMounted, ref } from 'vue'

export interface PointResult {
  point: number
  status: '已完成' | '发现异常' | '需复查'
  note: string
  reviewDate: string
  revision: number
}

// Inspection dates are calendar days in China, independent of device timezone.
export function useInspectionDay() {
  const offset = 8 * 3600_000
  const dayMs = 24 * 3600_000
  const today = ref('')
  let timer: ReturnType<typeof setTimeout>
  function refresh() {
    clearTimeout(timer)
    const local = Date.now() + offset
    today.value = new Date(local).toISOString().slice(0, 10)
    timer = setTimeout(refresh, dayMs - local % dayMs)
  }
  onMounted(() => {
    refresh()
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
  })
  onBeforeUnmount(() => {
    clearTimeout(timer)
    window.removeEventListener('focus', refresh)
    document.removeEventListener('visibilitychange', refresh)
  })
  return today
}
