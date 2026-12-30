import { test } from 'node:test'
import assert from 'node:assert/strict'
import { sample } from '../src/components/dashboard/terrainGrid.ts'
import { adaptiveSampler, childAt } from '../src/features/detail/localSurface.ts'

const values = [[0, 50, 55, 60, 50], [20, 40, null, 80, 30], [50, 60, 70, 80, 90]]
const layer = { size: 2, image_size: [209, 189], children: [10, 0, null, 100].map((score, i) => {
  const x = i%2, y = Math.floor(i/2)
  return { id: i+1, score, pixel_window: [x*104, y*94, x ? 209 : 104, y ? 189 : 94] }
}) }

test('Hangzhou 08 samples raw children at actual pixel centres with null and zero distinct', () => {
  const read = adaptiveSampler(values, { 8: layer })
  for (const child of layer.children) {
    const [l, t, r, b] = child.pixel_window
    const y = 1 + (t+b)/378, x = 2 + (l+r)/418
    assert.equal(read(y, x, true), child.score)
    if (child.score == null) assert.equal(read(y, x), null)
    else assert.ok(Math.abs(read(y, x) - child.score) < .00001)
  }
  assert.equal(childAt(layer, 94/189, 104/209).id, 4)
  assert.equal(read(1.8, 2.02), null)
})

test('refined seams join the coarse grid without repainting distant cells', () => {
  const read = adaptiveSampler(values, { 8: layer })
  assert.ok(Math.abs(read(1.25, 3 - 1e-6) - read(1.25, 3 + 1e-6)) < .002)
  assert.ok(Math.abs(read(1 - 1e-6, 2.75) - read(1 + 1e-6, 2.75)) < .002)
  assert.equal(read(1.5, 3.5), 80)
  assert.equal(read(.41, .37), sample(values, .41, .37))
  assert.equal(read(1.05, 2.99, true), 0)
  assert.equal(read(1.05, 3.01, true), 80)
})
