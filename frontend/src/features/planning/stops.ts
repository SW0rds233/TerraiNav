import type { Facility } from '../../components/dashboard/facilities'
import type { PointInfo } from '../inspection/inspectionRequests'
import type { TemporaryPoint } from './types'

export const tag = (id: number) => id < 0 ? 'T-' + Math.abs(id) : 'F-' + id
export const minutes = (seconds: number) => (seconds / 60).toFixed(2)
export const stopNames = (ids: number[]) => ids.map(tag).join('、')

// Reuse position lookup for task-only markers, never include them in the facility registry.
export function mapStops(facilities: Facility[], temporary: TemporaryPoint[], info: Record<number, PointInfo>) {
  return [...facilities, ...temporary.map(({ id, lat, lng }) => ({
    id, lat, lng, name: info[id]?.name || '临时点', items: info[id]?.items ?? '',
  }))]
}
