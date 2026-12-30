import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { rectangle, simplify, coverage, geometry } from '../src/features/detail/drawing.ts'
import { effectScope, ref } from 'vue'
import { useRegion } from '../src/features/detail/useRegion.ts'

const fixture = JSON.parse(readFileSync(new URL('../../contracts/hangzhou-region.json', import.meta.url)))
const outline = geometry('rectangle', fixture.vertices)
const matches = Object.entries(fixture.coverage).map(([key, fraction]) =>
  ({ cell_id: Number(key), fraction, area_m2: fraction * 1000, parts: [fixture.vertices] }))
const match = { grid: [3, 5], snapshot_id: 'west-lake', matches, geometry: outline }

test('rectangle drag direction and freehand smoothing preserve a geographic boundary', () => {
  const [a, , c] = fixture.vertices
  assert.deepEqual(rectangle(c, a), fixture.vertices)
  const points = Array.from({ length: 500 }, (_, x) => [x, x < 250 ? x : 500 - x])
  assert.deepEqual(simplify(points, 2), [points[0], points[250], points.at(-1)])
  assert.ok(simplify(points.map(([x]) => [x, (x % 2) * 30]), 1).length <= 128)
  assert.equal(coverage(.000001), '<0.1%')
  assert.equal(coverage(.01), '1%')
})

test('exclusion retains fractional coverage, late matches cannot change another revision', async t => {
  const scope = effectScope()
  t.after(() => scope.stop())
  const id = ref(1)
  let finish
  const ops = []
  const api = { match: async () => match }
  const region = scope.run(() => useRegion(api, {
    view: () => ({ branch_id: 'a', revision: id.value, result: { snapshot_id: 'west-lake', rows: 3, cols: 5 } }),
    failure: String, preview: op => ops.push(op),
  }))
  await region.match({ geometry: outline })
  region.toggle(9)
  assert.equal(region.keptArea, 850)
  region.submit({ category: 'clue', origin: '记录', reason: '疑似施工' })
  assert.deepEqual(ops[0].excluded, [9])
  assert.deepEqual(ops[0].geometry.vertices, fixture.vertices)
  api.match = () => new Promise(resolve => { finish = resolve })
  const late = region.match({ geometry: outline })
  id.value++
  finish(match)
  await late
  assert.equal(region.hit, undefined)
  assert.equal(region.loading, false)
})
