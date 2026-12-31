import type { Facility, Snapshot } from '../../components/dashboard/facilities'

export interface Source {
  history_id: number
  snapshot_id: string
  source_revision: number
  branch_id: string | null
  revision: number | null
}
export interface Issue {
  key: string
  kind: 'auto' | 'must' | 'clue' | 'defer' | 'note' | 'dispute' | 'manual'
  cells: number[]
  reason: string
  origin: string
  score: number | null
  rank?: number
  path?: string
  due?: string | null
  observed_at?: string | null
  area_m2?: number
  valid_from?: string | null
  valid_to?: string | null
}
export interface Suggestion extends Issue {
  options: number[]
  blocked: number[]
}
export interface Choice {
  key: string
  action: 'assign' | 'exclude' | 'defer'
  ids: number[]
  must: number[]
  reason: string
}
export interface CandidateBoard {
  source: Source
  name: string
  items: Suggestion[]
  facilities: (Facility & { cell_id: number; available: boolean })[]
  previous: { id: string; choices: Choice[] } | null
}
export interface FrozenIssue extends Issue {
  action: Choice['action'] | 'pending'
  ids: number[]
  must: number[]
  decision: string
  located: boolean
  unavailable: boolean
}
export interface Handoff {
  id: string
  name: string
  source: Source
  items: FrozenIssue[]
  choices: Choice[]
  points: number[]
  must: number[]
}
export interface Brief extends Handoff {
  released: Record<number, string>
}
export interface DraftResponse {
  handoff: Handoff
  snapshot: Snapshot | null
  start: number | null
}
