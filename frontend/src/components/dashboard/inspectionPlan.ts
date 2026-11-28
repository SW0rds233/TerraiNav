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
  missing: string | null
}

// Great-circle distance between WGS84 coordinates, in metres.
export function metres(a: Position, b: Position) {
  const rad = Math.PI / 180
  const h = Math.sin((b[0] - a[0]) * rad / 2) ** 2 +
    Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin((b[1] - a[1]) * rad / 2) ** 2
  return 6371008.8 * 2 * Math.asin(Math.sqrt(Math.min(1, h)))
}

// Follow the operator's point order. Reserve the return leg and one minute
// per planned inspection before accepting a stop inside a time budget.
export function plan(start: Cell, requested: Cell[], speedKmh: number, minutes = Infinity) {
  const visited: Cell[] = []
  const deferred: Cell[] = []
  let last = start
  let outward = 0
  const metresPerMinute = speedKmh * 1000 / 60
  for (const cell of requested) {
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
