import test from 'node:test'
import assert from 'node:assert/strict'
import { regionCells, sample, verifyRegistration, routeCells } from '../src/components/dashboard/terrainGrid.ts'

const bounds = { north: 30.278211153110348, south: 30.26777788528339,
  west: 120.12086391448976, east: 120.14313697814943 }
const request = { ...bounds, rows: 3, cols: 5, start_point: '0,4' }
const matrix = [[100, 75, 54, 11, 0], Array(5).fill(null), [0, 9, 21, 31, 50]]
const cells = regionCells(bounds, 3, 5).map(c => ({
  ...c, score: matrix[c.row][c.col], missing: c.row === 1 ? '判读缺失' : null,
}))
const result = { ...request, cells, bounds, start_point: [0, 4], threat_matrix: matrix,
  snapshot_id: 'hangzhou', path_coords: [[0, 4], [2, 4], [0, 0], [0, 4]] }

test('Hangzhou 3 × 5 matches independent slippy map pixel coordinates at z16', t => {
  const scale = 256 * 2 ** 16
  const project = ([lat, lng]) => [(180 + lng) / 360 * scale,
    (1 - Math.log(Math.tan((90 + lat) * Math.PI / 360)) / Math.PI) * scale / 2]
  const [left, top] = project([bounds.north, bounds.west])
  const [right, bottom] = project([bounds.south, bounds.east])
  let max = 0
  for (const [i, cell] of cells.entries()) {
    assert.equal(cell.id, i + 1)
    for (const [key, t] of [['nw', 0], ['center', 0.5], ['se', 1]]) {
      const [x, y] = project(cell[key])
      max = Math.max(max, Math.abs(x - left - (right-left)*(i%5+t)/5),
        Math.abs(y - top - (bottom-top)*(Math.floor(i/5)+t)/3))
    }
  }
  t.diagnostic('maximum error on 45 controls: ' + max + ' px')
  assert.ok(max < 1e-6, 'projection error: ' + max)
  assert.deepEqual(regionCells(bounds, 0, 5), [])
  assert.deepEqual(regionCells(bounds, 2.5, 5), [])
})

test('Grid, matrix, snapshot and route agree even with a missing middle row', () => {
  verifyRegistration(result, request, 'hangzhou')
  assert.deepEqual(routeCells(result).map(c => c.id), [5, 15, 1, 5])
  const moved = { ...request, north: request.north + 0.01 }
  assert.throws(() => verifyRegistration(result, moved, 'hangzhou'))
  assert.throws(() => verifyRegistration(result, request, 'different'))
  for (const change of [{ rows: 5, cols: 3 }, { cells: cells.toReversed() },
    { start_point: [0, 0] }, { path_coords: [[1, 2]] }, { threat_matrix: matrix.toReversed() }]) {
    assert.throws(() => verifyRegistration({ ...result, ...change }, request, 'hangzhou'))
  }
})

test('Valid zero, masked holes, raw scores and view interpolation stay distinct', () => {
  const before = structuredClone(matrix)
  assert.equal(sample(matrix, 0.5, 0.5), 100)
  assert.equal(sample(matrix, 0.5, 4.5), 0)
  assert.equal(sample(matrix, 2.5, 4.5), 50)
  for (const x of [0.01, 2.5, 4.99]) assert.equal(sample(matrix, 1.99, x), null)
  assert.equal(sample(matrix, 0.5, 1), 87.5)
  assert.equal(sample(matrix, 0.5, 1, true), 75)
  assert.equal(sample([[0, null], [null, 100]], 0.99, 0.99), 0)
  assert.deepEqual(matrix, before)
})
