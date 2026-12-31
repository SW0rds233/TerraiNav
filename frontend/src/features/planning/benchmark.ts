import sample from '../../../../contracts/hangzhou-budget.json' with { type: 'json' }
import { regionCells } from '../../components/dashboard/terrainGrid.ts'
import type { DraftRun } from './types'

// Geometry only. The isolated reference exercise never creates facilities or inspection history.
export function benchmark(): DraftRun {
  const { bounds, rows, cols, start, speed, name } = sample
  const cells = regionCells(bounds, rows, cols)
  const points = sample.cells.map(i => -i)
  return {
    version: 3, name, start, speed, budget: 58, classified: false,
    snapshot: { bounds, rows, cols, cells, image: '' }, points, due: [], facilities: [],
    pointInfo: Object.fromEntries(points.map(i => [i, { name: '格心 ' + -i, items: '' }])),
    temporary: points.map(id => {
      const [lat, lng] = cells[-id - 1]!.center
      return { id, lat, lng, issue: null }
    }),
    planning: { mode: 'timed', strategy: 'smart', objective: 'coverage', required: [], postponed: {},
      dwell: Object.fromEntries(points.map(id => [id, sample.dwellSeconds])),
      weights: Object.fromEntries(points.map(id => [id, 1])) },
  }
}
