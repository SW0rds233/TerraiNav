import type { Execution, Progress } from './execution'
import type { Facility } from '../../components/dashboard/facilities'
import type { FrozenIssue, Source } from '../handoff/types'

export interface Check {
  revision: number
  status: '待核验' | '已完成' | '发现异常' | '需复查' | '无法核实' | '已解决'
  verdict: '符合' | '不符' | '未核实' | '无判读'
  note: string
  reviewDate: string
}
export interface FieldEvent extends Check {
  run: string
  task: string
  point: number
  recorded: string | null
}
export interface FieldItem extends Check {
  id: number
  dispatch?: { run: string; task: string; point: number }
  originRun: string
  originPoint: number
  task: string
  cell: number
  name: string
  label: string
  facility: number | null
  anomaly: string | null
  evidence: { source: Source; item: FrozenIssue } | null
  updated: string
  active: boolean
  events?: FieldEvent[]
}
export interface Assigned extends FieldItem {
  point: number
  baseRevision: number
  events: FieldEvent[]
}
export interface FieldRef { id: number; point: number; revision: number }
export interface Followup extends FieldRef {
  task: string; originRun: string; originPoint: number; status: string
  label: string; reviewDate: string; anomaly: string | null
}
export interface Queue {
  items: FieldItem[]
  legacy: { run: string; point: number; cell: number; task: string; name: string; reviewDate: string }[]
}
export interface FacilityArchive {
  facility: Facility
  items: FieldItem[]
  lastPassed: (FieldEvent & { id: number; recorded: string }) | null
  legacy: { run: string; task: string }[]
}
export interface HistoryEntry {
  execution?: Execution['state'] | null
  id: string
  name: string
  created: string
  summary: { points: number; items: number; filled: number; anomalies: number; due: number } | null
}
interface Visit { point: number; arrival: string; finished: string }
export interface TimeInput { revision: number; departed: string; returned: string; visits: Visit[] }
export interface Timing extends TimeInput {
  visits: (Visit & { travelSeconds: number; staySeconds: number })[]
  totalSeconds: number
  travelSeconds: number
  staySeconds: number
  returnSeconds: number
  source?: 'steps'
  completeRoute?: boolean
  pauseSeconds?: number
  differenceSeconds: number | null
  overBudget: boolean
}
export interface FieldRecord extends Progress { items: Assigned[] }
