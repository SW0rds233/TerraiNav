import type { Position } from '../../components/dashboard/inspectionPlan'
import type { AnalyzedCell, Decision, Profile } from '../../components/dashboard/terrainGrid'

export type Shape = 'rectangle' | 'polygon' | 'freehand'
export type Geometry = { shape: Shape; vertices: Position[]; crs: 'EPSG:4326' }
export type Reference = { branch_id: string; revision: number; region_id: string }
export type Mask = { geometry: Geometry } | { reference: Reference }
export type AreaKind = 'clue' | 'must' | 'defer' | 'note'
export type Note = { category: AreaKind; reason: string; origin: string; valid_from: string | null; valid_to: string | null }
export interface Hit {
  cell_id: number
  fraction: number
  area_m2: number
  parts: Position[][]
}
export interface Match extends Partial<Note> {
  geometry: Geometry
  matches: Hit[]
  area_m2: number
  grid: [number, number]
  snapshot_id: string
  reference?: Reference
  previous_area_m2?: number
  previous_grid?: [number, number]
  previous_cells?: number[]
}
export type Region = Match & Note & { id: string; excluded: number[]; revision: number; actor: number }
export type RegionSource = Pick<Region, 'category' | 'area_m2' | 'grid' | 'reason'> &
  { name: string; reference: Reference; cells: number[] }

export type SpatialAction = 'region' | 'remove_region' | 'refine' | 'restore'
export type SpatialOp =
  | ({ kind: 'region'; excluded: number[] } & (({ geometry: Geometry } & Note) | { reference: Reference }))
  | { kind: 'remove_region'; region_id: string }
  | { kind: 'refine'; study_id: string }
  | { kind: 'restore'; parent_id: number }

export interface StudyOptions {
  parent_id: number
  size: 2 | 4
  mode: 'original' | 'higher'
  reason: string
  budget: number
}
interface Source extends Omit<StudyOptions, 'budget'> {
  base_revision: number
  snapshot_id: string
  image_size: [number, number]
  parent_window: [number, number, number, number]
  parent_size: [number, number]
  parent_digest: string | null
  profile: Profile
  zoom: number
  source: string
  captured_at: string | null
  imagery_date: string | null
  model: string | null
  rule_version: string
  prompt_version: string | null
}
export interface LocalPlan extends Source {
  budget: number
  plan_id: string
  study_id: string
  calls: number
  previous_calls: number
  remaining: number[]
  scheduled: number[]
  tiles: number
  dem_samples: number
  min_pixels: number
  blocked: string
}
export type Patch = Pick<AnalyzedCell, 'id' | 'nw' | 'se' | 'row' | 'col' | 'center' | 'pixel_window'> &
  Partial<AnalyzedCell> & { path: string; parent_id: number; area_m2: number
    annotations?: {region_id: string; fraction: number}[] }
export interface Study extends Source {
  id: string
  raster_digest: string | null
  calls: number
  queue: number[]
  status: 'running' | 'complete' | 'partial' | 'paused' | 'unresolved'
  children: Patch[]
}
export interface RoutePoint {
  path: string
  cell_id: number
  child_id?: number
  center: Position
  position: Position
}
export interface LocalData {
  regions: Region[]
  layers: Record<string, Study>
  route?: RoutePoint[]
  stats?: {
    leaves: number; scored: number; area_m2: number; scored_area_m2: number; coverage: number
    mean: number | null; highest: number | null; counts: Record<Decision, number>
  }
}
