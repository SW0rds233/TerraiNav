import type { Followup } from '../field/types'
import axios from 'axios'
import { accountHeaders, service } from '@/shared/http/client'
import { requestError, runs } from '@/components/dashboard/inspectionHistory'
import type { Plan, Settings, TemporaryPoint } from '../planning/types'
import type { Brief } from '../handoff/types'
import type { PointResult } from '@/components/dashboard/inspectionResults'
import type { Bounds, Facility, Snapshot } from '@/components/dashboard/facilities'
import type { ReviewOrder } from '@/components/dashboard/inspectionPlan'

export interface PointInfo { name: string; items: string }
export interface SavedRun {
  version: 1 | 2 | 3; name: string; snapshot: Snapshot; start: number; points: number[]
  facilities?: Facility[]
  planning?: Settings
  plan?: Plan
  temporary?: TemporaryPoint[]
  followups?: Followup[]
  handoff?: Brief
  due: number[]; speed: number; budget: number; classified: boolean
  pointInfo?: Record<number, PointInfo>
  reviewOrder?: ReviewOrder
}

interface SnapshotRequest extends Bounds {
  zoom: number
  rows: number
  cols: number
  classify: boolean
}

export async function fetchInspectionSnapshot(request: SnapshotRequest, signal: AbortSignal) {
  const headers = accountHeaders()
  const [snapshot, registry] = await Promise.all([
    axios.post<Snapshot>(service + '/api/inspection_snapshot', request, {
      signal, timeout: 480000,
      headers: request.classify
        ? { ...headers, 'X-Session-Token': localStorage.getItem('terrainav_session_token') || '' }
        : headers,
    }),
    runs.get<Facility[]>('facilities', { signal }),
  ])
  return { next: { ...snapshot.data, zoom: request.zoom }, registry: registry.data }
}

export async function loadInspectionRun(id: string, locked: boolean, signal: AbortSignal) {
  let resultError = ''
  const [{ data: record }, { data: results }] = await Promise.all([
    runs.get<SavedRun>(id, { signal }),
    runs.get<PointResult[]>(id + '/results', { signal }).catch(error => {
      if (!locked) throw error
      resultError = requestError(error)
      return { data: [] }
    }),
  ])
  if (![1, 2, 3].includes(record.version)) throw new Error('未知任务版本')
  if (record.version === 3 && (!record.plan?.selected || !record.planning || !record.temporary)) {
    throw new Error('冻结记录不完整，请检查保存版本。')
  }
  // Replay keeps historical facility coordinates. Only an editable copy needs the live registry.
  const facilities = !locked
    ? (await runs.get<Facility[]>('facilities', { signal })).data
    : record.facilities ?? []
  return { record, results, facilities, resultError }
}
