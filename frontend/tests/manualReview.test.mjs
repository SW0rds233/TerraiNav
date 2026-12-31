import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { effectScope, shallowRef } from 'vue'
import { regionCells } from '../src/components/dashboard/terrainGrid.ts'
import { useReview } from '../src/features/review/useReview.ts'
import { verifyProjection } from '../src/features/review/verifyReview.ts'
import { score, value } from '../src/features/review/reviewFormat.ts'

const { rows, cols, cases } = JSON.parse(readFileSync(new URL('../../contracts/hangzhou-review.json', import.meta.url)))
const bounds = { north: 30.278211153110348, south: 30.26777788528339,
  west: 120.12086391448976, east: 120.14313697814943 }
function sample(revised = false) {
  const counts = { success: revised ? 15 : 14, abstained: revised ? 0 : 1, failed: 0, not_requested: 0 }
  const cells = regionCells(bounds, rows, cols).map(c => {
    const row = cases.find(i => i.cell_id === c.id)
    const n = row ? row[revised ? 'after' : 'before'] : 0
    const status = n == null ? 'abstained' : 'success'
    const facts = ['cover', 'boundary', 'features', 'elevation', 'slope'].map((key, i) => ({
      key, required: i < 3, status: i === 1 ? status : 'success', evidence: '现场核实',
      value: i === 1 && n == null ? null : '示例', reason: i === 1 && n == null ? '阴影' : '',
      ...(i === 1 && n != null ? { points: n } : {}),
    }))
    return { ...c, facts, score: n, missing: n == null ? '证据不足' : null,
      image_digest: 'cell' + c.id, status, quality: n == null ? 'insufficient' : 'complete',
      model_status: c.id === 8 ? 'abstained' : 'success', observation_revision: 1,
      pixel_window: [c.col, c.row, c.col + 1, c.row + 1].map(x => x * 200) }
  })
  return { cells, bounds, rows, cols, image_size: [1000, 600], revision: 1, snapshot_id: 'hangzhou',
    start_point: [0, 0], path_coords: null, patrol_points: [{ cell_id: 4 }],
    threat_matrix: Array.from({ length: rows }, (_, i) => cells.slice(i * cols, (i + 1) * cols).map(c => c.score)),
    evidence: { version: 'evidence-v1', profile: 'surface', threshold: 50,
      counts, model_counts: { ...counts, success: 14, abstained: 1 } } }
}
const source = sample()
const copy = { branch_id: 'a', history_id: 1, source_revision: 1, revision: 1, head: 1, result: source,
  draft: { edits: [], generation: 0, base_revision: null } }

function setup(t, api) {
  const scope = effectScope()
  t.after(() => scope.stop())
  const history = shallowRef(1)
  const review = scope.run(() => useReview({ get: async () => copy, ...api }, {
    history: () => history.value, source: () => source, failure: e => e.message,
  }))
  return { review, history }
}

test('Hangzhou review keeps the machine refusal count distinct from the adopted score', () => {
  const revised = sample(true)
  verifyProjection(source, revised)
  assert.equal(score(revised.cells[7].score), '50 分')
  assert.equal(score(revised.cells[1].score), '0 分')
  assert.equal(value(source.cells[7].facts[1]), '拒判')
  assert.equal(score(source.cells[7].score), '未评分')
  revised.cells[7].model_status = 'success'
  revised.evidence.model_counts = revised.evidence.counts
  assert.throws(() => verifyProjection(source, revised))
})

test('preview is cancellable and a lost adoption reply reuses the same request key', async t => {
  const requests = []
  const { review } = setup(t, {
    preview: async () => ({ base_revision: 1, preview_id: 'p', edits: [{}],
      outcomes: [{ index: 0, status: 'ready' }], result: sample(true) }),
    apply: async (_id, _body, _ticket, key) => {
      requests.push(key)
      if (requests.length === 1) throw new Error('timeout')
      return { ...copy, head: 2, revision: 2, result: sample(true) }
    },
  })
  await review.load('a')
  review.stage([{ cell_id: 8, field: 'boundary', action: 'set', value: '单一' }])
  await review.propose()
  assert.equal(review.result.cells[7].score, 50)
  assert.equal(review.previous.cells[7].score, null)
  review.cancelPreview()
  assert.equal(review.result.cells[7].score, null)
  await review.propose()
  await review.confirm()
  assert.equal(review.current.revision, 1)
  await review.confirm()
  assert.equal(review.current.revision, 2)
  assert.equal(review.pending.length, 0)
  assert.equal(requests.length, 2)
  assert.equal(requests[0], requests[1])
})

test('old branches cannot replace a newly selected report', async t => {
  let resolve
  const { review, history } = setup(t, { get: () => new Promise(r => { resolve = r }) })
  const late = review.load('a')
  history.value = 2
  resolve(copy)
  await late
  assert.equal(review.current, undefined)
  assert.equal(review.busy, false)
})

test('a draft from a previous revision stays separate until the user restores it', async t => {
  const draft = { generation: 1, base_revision: 1, edits: [{ cell_id: 8, field: 'clue', action: 'add' }] }
  const { review } = setup(t, { get: async () => ({ ...copy, revision: 2, head: 2, draft }) })
  await review.load('a')
  assert.equal(review.staleDraft, true)
  assert.deepEqual(review.pending, [])
  assert.equal(review.dirty, false)
  review.stage([{ cell_id: 2, field: 'must', action: 'add' }])
  assert.equal(review.dirty, true)
  assert.equal(review.head.draft.edits[0].cell_id, 8)
})

test('spatial adoption preserves the pending C.1 edits and returns to the local panel', async t => {
  const spatial = { kind: 'remove_region', region_id: 'west' }
  const note = { cell_id: 2, field: 'must', action: 'add' }
  const { review } = setup(t, {
    preview: async (_id, body) => {
      assert.deepEqual(body, { base_revision: 1, spatial })
      return { base_revision: 1, preview_id: 'west', edits: [spatial], result: source }
    },
    apply: async (_id, body, token) => {
      assert.equal(token, 'west')
      assert.deepEqual(body, { base_revision: 1, spatial })
      return { ...copy, head: 2, revision: 2 }
    },
  })
  await review.load('a')
  review.stage([note])
  review.panel = 'local'
  await review.propose(undefined, spatial)
  review.cancelPreview()
  assert.equal(review.current.revision, 1)
  await review.propose(undefined, spatial)
  await review.confirm()
  assert.equal(review.error, '')
  assert.equal(review.current.revision, 2)
  assert.equal(review.panel, 'local')
  assert.deepEqual(review.pending, [note])
})
