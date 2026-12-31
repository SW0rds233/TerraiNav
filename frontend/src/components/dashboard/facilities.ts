import type { Cell, Position } from './inspectionPlan'

export interface Facility {
  id: number
  name: string
  items: string
  lat: number
  lng: number
}
export interface Bounds { north: number; south: number; east: number; west: number }
export interface Snapshot { terrainProfile?: 'surface' | 'shore' | 'relief'; bounds: Bounds; zoom?: number; rows: number; cols: number; cells: Cell[]; image: string }
export interface LocatedFacility {
  facility: Facility
  cell: Cell
}
export function containingCell(cells: Cell[], lat: number, lng: number) {
  return cells.find(({ nw, se }) => se[0] <= lat && lat <= nw[0] && nw[1] <= lng && lng <= se[1])
}

// Snapshot cells are in row-major order. Shared edges belong to the first
// matching cell, including when that cell's imagery is missing.
export function locateFacilities(facilities: Facility[], snapshot: Snapshot | null) {
  const found = new Map<number, LocatedFacility>()
  if (!snapshot) return found
  for (const facility of facilities) {
    const { lat, lng } = facility
    const cell = containingCell(snapshot.cells, lat, lng)
    if (cell) found.set(facility.id, { facility, cell })
  }
  return found
}

export function facilityStop(f: Facility) {
  const center: Position = [f.lat, f.lng]
  return { id: f.id, center }
}
