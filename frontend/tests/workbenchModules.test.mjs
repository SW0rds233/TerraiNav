import assert from 'node:assert/strict'
import { test } from 'node:test'
import { effectScope, nextTick, shallowRef } from 'vue'
import { regionCells } from '../src/components/dashboard/terrainGrid.ts'
import { useTerrainLayers } from '../src/features/terrain/useTerrainLayers.ts'
import { useInspectionPlans } from '../src/features/inspection/useInspectionPlans.ts'

const westLake = {
  north: 30.278211153110348, south: 30.26777788528339,
  west: 120.12086391448976, east: 120.14313697814943, zoom: 16,
}
const cells = regionCells(westLake, 3, 5)
const report = (id, count, route) => ({
  snapshot_id: id, evidence: { counts: { success: count } }, path_coords: route,
})

function mapState(t, load = async () => assert.fail('unexpected contour request')) {
  const scope = effectScope()
  t.after(() => scope.stop())
  const result = shallowRef(null)
  return { result, ...scope.run(() => useTerrainLayers(() => result.value, load)) }
}

test('No available scores opens quality. Revisions preserve manual visibility choices', async t => {
  const { result, layers } = mapState(t)
  result.value = report('hangzhou', 0, null)
  await nextTick()
  assert.equal(layers.mode, 'quality')
  assert.equal(layers.path, false)
  result.value = report('hangzhou', 10, [[0, 0], [2, 2]])
  await nextTick()
  assert.equal(layers.path, true)
  layers.mode = 'raw'
  layers.path = false
  layers.compare = true
  layers.heat = false
  result.value = report('hangzhou', 11, [[0, 0], [2, 2]])
  await nextTick()
  assert.equal(layers.compare, false)
  assert.equal(layers.heat, false)
  assert.equal(layers.path, false)
  assert.equal(layers.mode, 'raw')
  result.value = report('other', 1, null)
  await nextTick()
  assert.equal(layers.heat, true)
  assert.equal(layers.mode, 'continuous')
})

test('Late contour response cannot replace a new selection or cancel its loading indicator', async t => {
  const calls = []
  const { result, layers, toggleContour, contourBusy } = mapState(t, (bounds, signal) =>
    new Promise(resolve => calls.push({ bounds, signal, resolve })))
  result.value = report('first', 10, null)
  await nextTick()
  const old = toggleContour(westLake)
  await toggleContour(westLake)
  assert.equal(calls.length, 1)
  result.value = null
  await nextTick()
  assert.equal(calls[0].signal.aborted, true)
  const moved = { ...westLake, east: westLake.east + 0.01 }
  const current = toggleContour(moved)
  calls[0].resolve({ url: 'old', bounds: westLake })
  await old
  assert.equal(contourBusy.value, true)
  assert.equal(layers.contour, null)
  calls[1].resolve({ url: 'new', bounds: moved })
  await current
  assert.equal(contourBusy.value, false)
  assert.equal(layers.contour.url, 'new')
  await toggleContour(moved)
  assert.equal(layers.contour, null)
  assert.equal(calls.length, 2)
})

test('Hangzhou strategy changes only the due plan, with return time included', () => {
  const ordered = [15, 3, 2, 6, 7].map(id => cells[id - 1])
  const p = useInspectionPlans(() => ({ start: cells[0], ordered, due: ordered }))
  p.options.budget = 58
  assert.deepEqual(p.visits.value, [15])
  assert.equal(p.current.value.result.minutes.toFixed(1), '57.3')
  p.options.routine = true
  assert.deepEqual(p.visits.value, [15, 3, 2, 6, 7])
  p.selectOrder('nearest')
  assert.deepEqual(p.visits.value, [6, 7, 2, 3])
  assert.deepEqual(p.deferred.value, [15])
  assert.equal(p.current.value.result.minutes.toFixed(1), '41.3')
  p.options.both = true
  assert.deepEqual(p.routes.value.map(r => r.review), [false, true])
  assert.ok(p.routes.value.every(r => r.route.at(-1) === cells[0].center))
  p.options.showRoute = false
  assert.deepEqual(p.routes.value, [])
})

test('Two facilities in one grid retain separate IDs. Empty and invalid inputs stay editable', () => {
  const ordered = [101, 102].map(id => ({ id, center: cells[1].center }))
  const start = shallowRef(null)
  const due = shallowRef([])
  const p = useInspectionPlans(() => ({ start: start.value, ordered, due: due.value }))
  assert.equal(p.current.value, null)
  assert.deepEqual(p.routes.value, [])
  start.value = cells[0]
  assert.deepEqual(p.visits.value, [101, 102])
  due.value = [ordered[1]]
  assert.deepEqual(p.visits.value, [102])
  p.options.budget = 0
  assert.equal(p.validParams.value, false)
  assert.equal(p.comparisons.value, null)
  assert.deepEqual(p.routes.value, [])
  p.options.routine = true
  assert.deepEqual(p.visits.value, [101, 102])
  p.options.speed = 0
  assert.deepEqual(p.visits.value, [])
})
