import { test } from 'node:test'
import assert from 'node:assert/strict'
import { effectScope } from 'vue'
import { regionCells } from '../src/components/dashboard/terrainGrid.ts'
import { useTerrainTask } from '../src/features/terrain/useTerrainTask.ts'

const westLake = {
  north: 30.278211153110348, south: 30.26777788528339,
  west: 120.12086391448976, east: 120.14313697814943, zoom: 16,
}
const cells = regionCells(westLake, 3, 5)
const report = {
  snapshot_id: 'hangzhou', rows: 3, cols: 5, revision: 1, start_point: [1, 2],
  evidence: { counts: { success: 12 } }, cells, patrol_points: [],
}
function setup(t, api, reportId = '') {
  const scope = effectScope()
  t.after(() => scope.stop())
  const state = scope.run(() => useTerrainTask({
    recentAnalyses: async () => [], ...api,
  }, { sessionToken: () => 'fixture', account: () => 1, failure: e => e.message, reportId }))
  state.viewport.value = westLake
  return state
}

test('stopping a wait discards late progress and leaves the replacement area in charge', async t => {
  const calls = []
  const task = setup(t, { analyze: (region, session, signal, progress) =>
    new Promise(resolve => calls.push({ region, signal, progress, resolve })) })
  const first = task.submit()
  task.viewport.value = { ...westLake, zoom: 15 }
  assert.equal(task.region.value.zoom, 16)
  task.reset()
  assert.equal(calls[0].signal.aborted, true)
  const next = task.submit()
  calls[0].progress('late', 99)
  calls[0].resolve(report)
  await first
  assert.equal(task.busy.value, true)
  assert.equal(task.result.value, null)
  assert.equal(task.region.value.zoom, 15)
  assert.equal(task.percent.value, 0)
  task.reset()
  calls[1].resolve(report)
  await next
})

test('an archive failure retries the same result without a second analysis', async t => {
  let attempts = 0, analyses = 0
  const task = setup(t, {
    analyze: async () => { analyses++; return report },
    saveAnalysis: async data => {
      assert.equal(data, report)
      if (++attempts === 1) throw new Error('offline')
      return 29
    },
  })
  await task.submit()
  assert.equal(task.archiveFailed.value, true)
  assert.equal(task.historyId.value, null)
  await task.persist()
  assert.equal(analyses, 1)
  assert.equal(attempts, 2)
  assert.equal(task.saved.value, '已存入历史 v1')
  assert.equal(task.historyId.value, 29)
  task.reset()
  assert.equal(task.historyId.value, null)
})

test('history restores the recorded start and refuses to overwrite the source', async t => {
  const task = setup(t, {
    readReport: async () => ({ result: report, region: { ...westLake, profile: 'surface', tile_source: 'esri' }, name: '杭州' }),
  }, '13')
  await task.open()
  await task.persist()
  task.reset()
  assert.equal(task.historyId.value, 13)
  assert.equal(task.start.value, 8)
  assert.equal(task.selected.value.id, 8)
  assert.equal(task.saved.value, '只读历史 v1')
  assert.equal(task.result.value, report)
})
