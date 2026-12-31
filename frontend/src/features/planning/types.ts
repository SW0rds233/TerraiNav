import type { FieldRef } from '../field/types'
import type { Facility, Snapshot } from '../../components/dashboard/facilities'
import type { PointInfo } from '../inspection/inspectionRequests'
import type { Brief } from '../handoff/types'

export interface TemporaryPoint {
  id: number
  lat: number
  lng: number
  issue: string | null
}
export type Strategy = 'smart' | 'entered' | 'nearest'
export interface Settings {
  mode: 'all' | 'timed' | 'due'
  strategy: Strategy
  objective: 'coverage' | 'value'
  required: number[]
  dwell: Record<number, number>
  weights: Record<number, number>
  postponed: Record<string, string>
}
export interface RouteStats {
  visits: number[]
  seconds: number
  value: number
  missing: number[]
}
export interface Step extends RouteStats {
  budget: number
  count?: number
}
export interface Leg {
  to: number | null
  metres: number
  travel: number
  dwell: number
}
export interface Itinerary extends RouteStats {
  legs: Leg[]
  deferred: number[]
  metres: number
  reason: 'sequence' | 'budget' | 'value' | 'search' | null
}
export interface Plan {
  key: string
  version: string
  exact: boolean
  engine: string
  costModel: string
  status: 'ok' | 'empty' | 'conflict' | 'unknown' | 'infeasible' | 'unlocated'
  eligible: number[]
  required: number[]
  pending: string[]
  minimum: number | null
  selected: Itinerary | null
  choices: Partial<Record<Strategy, RouteStats | null>>
  unlocked: RouteStats | null
  steps: Step[]
  trials: Step[]
}
export interface PlanInput {
  version: 3
  start: number
  points: number[]
  due: number[]
  speed: number
  budget: number
  temporary: TemporaryPoint[]
  planning: Settings
  snapshot: Snapshot
  fieldRefs?: FieldRef[]
  handoff?: Pick<Brief, 'id' | 'released'>
}
export interface DraftRun extends PlanInput {
  name: string
  facilities: Facility[]
  pointInfo: Record<number, PointInfo>
  classified: boolean
}
