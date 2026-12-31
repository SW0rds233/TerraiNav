import assert from 'node:assert/strict'
import { test } from 'node:test'
import { regionCells } from '../src/components/dashboard/terrainGrid.ts'
import { previewRegrid } from '../src/features/inspection/regrid.ts'

const westLake = {
  north: 30.278211153110348, south: 30.26777788528339,
  west: 120.12086391448976, east: 120.14313697814943, zoom: 16,
}
const cells = regionCells(westLake, 3, 5)
const registry = [23, 27, 42].map((id, i) => {
  const [lat, lng] = cells[i === 2 ? 4 : 0].center
  return { id, lat, lng, name: '灯 ' + id, items: '' }
})
const draft = { version: 2, points: [42, 23, 27], due: [27, 42], start: cells[4] }

test('杭州同格两处设施在可选分类失败时保留各自的 ID、顺序与到期状态', () => {
  const next = { cells: regionCells(westLake, 4, 6).map(c => ({ ...c, classification_status: 'failed' })) }
  const preview = previewRegrid(draft, registry, next)
  assert.deepEqual(preview.points, draft.points)
  assert.deepEqual(preview.due, draft.due)
  assert.equal(preview.start.id, 6)
  assert.deepEqual(preview.removed, [])
  assert.equal(preview.lostStart, false)
})

test('缺图、范围外及旧格心点的变更在确认前只生成清单', () => {
  const next = { cells: cells.map(c => c.id === 5 ? { ...c, missing: '影像缺失' } : c) }
  const preview = previewRegrid(draft, registry, next)
  assert.deepEqual(preview.points, [23, 27])
  assert.deepEqual(preview.due, [27])
  assert.deepEqual(preview.removed, [42])
  assert.equal(preview.lostStart, true)
  assert.equal(preview.start, null)
  assert.deepEqual(previewRegrid(draft, registry, { cells: cells.slice(1) }).removed, [23, 27])
  assert.deepEqual(previewRegrid({ ...draft, version: 1 }, registry, next).removed, [42, 23, 27])
  assert.deepEqual(draft.points, [42, 23, 27])
  assert.deepEqual(draft.due, [27, 42])
  assert.equal(draft.start.id, 5)
})
