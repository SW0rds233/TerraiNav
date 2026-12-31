import type { SpatialAction, SpatialOp } from '../detail/localTypes'
import type { Fact, TerrainResult } from '../../components/dashboard/terrainGrid'

export type VisualField = 'cover' | 'boundary' | 'features'
export type ReviewField = Fact['key'] | 'note' | 'must' | 'clue' | 'defer'
export type Decision = 'set' | 'confirm' | 'dispute' | 'unlock' | 'add' | 'clear' | 'accept_ai' | 'reject_ai'
export type Advice = {
  verdict: 'support' | 'oppose' | 'insufficient'
  value: string | null
  evidence: string
  clue?: string
  model?: string
}
export interface Edit {
  cell_id: number
  field: ReviewField
  action: Decision
  value?: number | string | null
  reason: string
  origin: string
  observed_at?: string | null
  due?: string | null
  applies?: boolean
  enabled?: boolean
  scale_m?: number
  unit?: '°' | 'm'
  lock?: boolean
  advice_id?: string
}
export type RecordItem = Omit<Edit, 'action' | 'field'> & {
  field: ReviewField | 'revision' | 'refinement' | 'region'
  cell_ids?: number[]
  region_id?: string
  study_id?: string
  action: Decision | 'undo' | SpatialAction
  actor: number
  revision?: number
  advice?: Advice
}
export interface Draft { generation: number; base_revision: number | null; edits: Edit[] }
export interface Branch { branch_id: string; revision: number; created_at: string }
export interface Content {
  result: TerrainResult
  edits: RecordItem[]
  undo_revision: number | null
  notes: Record<string, Record<string, RecordItem>>
  summary: { reviewed: number[]; must: number[]; pending: number[] }
}
export interface ReviewView extends Content, Branch {
  history_id: number
  source_revision: number
  head: number
  parent_revision: number | null
  image_available: boolean
  draft: Draft | null
}
export interface Proposal {
  base_revision: number
  edits?: Edit[]
  spatial?: SpatialOp
  undo_revision?: number
}
export interface Preview extends Content {
  preview_id: string
  base_revision: number
  added: number[]
  removed: number[]
  route_changed: boolean
  outcomes: { index: number; cell_id: number; field: RecordItem['field']
    status: 'ready' | 'failed' | 'conflict' | 'skipped'; detail: string }[]
}
export interface RequestPlan {
  base_revision: number
  cell_ids: number[]
  fields: VisualField[]
  clue: string
}
export interface RejudgeItem {
  cell_id: number
  status: 'send' | 'cached' | 'pending' | 'skipped' | 'complete' | 'failed'
  advice_id?: string
  detail?: string
  locked: VisualField[]
  materials: Pick<Fact, 'key' | 'label' | 'value' | 'evidence' | 'status'>[]
  pixel_window: [number, number, number, number]
  fields?: Partial<Record<VisualField, Advice>>
  invalid?: VisualField[]
}
export interface SendPlan {
  plan_id: string
  base_revision: number
  model: string
  calls: number
  send_ids: number[]
  fields: VisualField[]
  clue: string
  items: RejudgeItem[]
}
