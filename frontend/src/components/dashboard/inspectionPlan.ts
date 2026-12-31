export type Position = [number, number]
export interface Cell {
  id: number
  row: number
  col: number
  center: Position
  nw: Position
  se: Position
  elevation_m: number | null
  cover: string | null
  classification_status?: 'not_requested' | 'success' | 'failed'
  missing: string | null
}

// Great-circle distance between WGS84 coordinates, in metres.
export function metres(a: Position, b: Position) {
  const rad = Math.PI / 180
  const h = Math.sin((b[0] - a[0]) * rad / 2) ** 2 +
    Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin((b[1] - a[1]) * rad / 2) ** 2
  return 6371008.8 * 2 * Math.asin(Math.sqrt(Math.min(1, h)))
}

export type ReviewOrder = 'entered' | 'nearest'
export type Stop = Pick<Cell, 'id' | 'center'>

// Both orders reserve the return leg and one minute per accepted inspection.
export function plan(start: Stop, requested: Stop[], speedKmh: number, minutes = Infinity,
                     order: ReviewOrder = 'entered') {
  const visited: Stop[] = []
  const deferred: Stop[] = []
  let last = start
  let outward = 0
  const metresPerMinute = speedKmh * 1000 / 60
  const remaining = [...requested]
  while (remaining.length) {
    let index = 0
    if (order === 'nearest') {
      let shortest = Infinity
      for (const [i, candidate] of remaining.entries()) {
        const distance = metres(last.center, candidate.center)
        if (distance < shortest) {
          shortest = distance
          index = i
        }
      }
    }
    const cell = remaining.splice(index, 1)[0]!
    const leg = metres(last.center, cell.center)
    const total = outward + leg + metres(cell.center, start.center)
    if (total / metresPerMinute + visited.length + 1 > minutes) {
      deferred.push(cell)
      continue
    }
    visited.push(cell)
    outward += leg
    last = cell
  }
  const distance = outward + metres(last.center, start.center)
  return { visited, deferred, distance, minutes: distance / metresPerMinute + visited.length,
    route: [start, ...visited, start].map(cell => cell.center) }
}
