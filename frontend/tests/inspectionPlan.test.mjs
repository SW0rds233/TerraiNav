import assert from 'node:assert/strict'
import test from 'node:test'
import { plan } from '../src/components/dashboard/inspectionPlan.ts'

// Cell centres of the Hangzhou 3 × 5 snapshot, interpolated in Web Mercator.
const north = 30.278211153110348, south = 30.26777788528339
const west = 120.12086391448976, east = 120.14313697814943
const radians = Math.PI / 180
const mercator = lat => Math.asinh(Math.tan(lat * radians))
const cells = Array.from({ length: 15 }, (_, i) => {
  const row = Math.floor(i / 5), col = i % 5
  const y = mercator(north) + (row + 0.5) / 3 * (mercator(south) - mercator(north))
  return { id: i + 1, center: [Math.atan(Math.sinh(y)) / radians, west + (col + 0.5) / 5 * (east - west)] }
})

function compare(ids, minutes) {
  const requested = ids.map(id => cells[id - 1])
  return ['entered', 'nearest'].map(order => {
    const p = plan(cells[0], requested, 4, minutes, order)
    assert.deepEqual(requested.map(c => c.id), ids)
    assert.deepEqual(p.route.at(-1), cells[0].center)
    assert.ok(p.minutes <= minutes)
    assert.deepEqual([...p.visited, ...p.deferred].map(c => c.id).sort(), [...ids].sort())
    return p
  })
}

test('original due list and 14-minute budget give the same plan', () => {
  for (const p of compare([15, 2], 14)) {
    assert.deepEqual(p.visited.map(c => c.id), [2])
    assert.equal(p.distance.toFixed(0), '856')
  }
})

test('same five due facilities, same 58-minute budget', () => {
  const [entered, nearest] = compare([15, 3, 2, 6, 7], 58)
  assert.deepEqual(entered.visited.map(c => c.id), [15])
  assert.deepEqual(nearest.visited.map(c => c.id), [6, 7, 2, 3])
  assert.equal(entered.minutes.toFixed(1), '57.3')
  assert.equal(nearest.minutes.toFixed(1), '41.3')
})

test('empty and infeasible lists produce a zero-distance return', () => {
  for (const ids of [[], [15, 2]]) {
    for (const p of compare(ids, 1)) assert.equal(p.distance, 0)
  }
})
