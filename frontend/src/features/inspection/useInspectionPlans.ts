import { computed, reactive } from 'vue'
import { plan, type ReviewOrder, type Stop } from '../../components/dashboard/inspectionPlan.ts'

interface InspectionStops {
  start: Stop | null
  ordered: Stop[]
  due: Stop[]
}
const choices = [
  { order: 'entered', label: '按录入顺序' },
  { order: 'nearest', label: '就近巡查' },
] as const

export interface Comparison {
  order: ReviewOrder
  label: string
  result: ReturnType<typeof plan>
}

// The caller resolves grid IDs (v1) or facility IDs (v2) before comparing routes.
// Only the due visits spend the review budget. Both plans include the return leg.
export function useInspectionPlans(readStops: () => InspectionStops) {
  const stops = computed(readStops)
  const options = reactive({
    speed: 4, budget: 20, order: 'entered' as ReviewOrder,
    routine: false, showRoute: true, both: false,
  })
  const validSpeed = computed(() => Number.isFinite(options.speed) && options.speed > 0)
  const validParams = computed(() => validSpeed.value && Number.isFinite(options.budget) && options.budget > 0)
  const comparisons = computed<Comparison[] | null>(() => {
    const { start, due } = stops.value
    if (!start || !validParams.value) return null
    return choices.map(choice => ({
      ...choice, result: plan(start, due, options.speed, options.budget, choice.order),
    }))
  })
  const routineResult = computed(() => {
    const { start, ordered } = stops.value
    return start && validSpeed.value ? plan(start, ordered, options.speed) : null
  })
  const routine = computed(() => ({
    name: '例行巡查', review: false, result: routineResult.value,
  }))
  const review = computed(() => ({
    name: '到期复查', review: true,
    result: comparisons.value?.find(item => item.order === options.order)?.result ?? null,
  }))
  const current = computed(() => !stops.value.start ? null :
    stops.value.due.length && !options.routine ? review.value : routine.value)
  const reviewLabel = computed(() => choices.find(c => c.order === options.order)?.label)
  const visits = computed(() => current.value?.result?.visited.map(p => p.id) ?? [])
  const deferred = computed(() => current.value?.result?.deferred.map(p => p.id) ?? [])
  const routes = computed(() => {
    if (!options.showRoute) return []
    const visible = options.both ? [routine.value, review.value] : [current.value]
    return visible.flatMap(item => item?.result?.visited.length ? [{
      route: item.result.route, review: item.review,
      color: options.both && item.review ? '#ffbc63' : '#54ead6',
    }] : [])
  })
  function selectOrder(order: ReviewOrder) {
    options.order = order
    options.routine = false
  }

  return { options, validParams, comparisons, current, reviewLabel, visits, deferred, routes, selectOrder }
}
