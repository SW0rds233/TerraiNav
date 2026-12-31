import assert from 'node:assert/strict'
import test from 'node:test'
import { ref, shallowRef } from 'vue'
import { benchmark } from '../src/features/planning/benchmark.ts'
import { useDraft } from '../src/features/planning/useDraft.ts'
import { previewPayload, freezePayload } from '../src/features/planning/request.ts'
import { todayDraft, bucket, evidenceItems, evidenceLink } from '../src/features/field/work.ts'
import { returnPath } from '../src/shared/auth/returnPath.ts'

const today = '2026-12-31'
const item = (id, facility, reviewDate = today) => ({ id, facility, reviewDate, revision: 2, active: true, task: '来源' + id })

test('Hangzhou queue merges by facility only, leaves both issues and separates unavailable stops', () => {
  const { snapshot } = benchmark()
  const facility = (id, i) => {
    const [lat, lng] = snapshot.cells[i-1].center
    return { id, lat, lng, name: '护栏', items: '查验' }
  }
  snapshot.cells[3].missing = '缺图'
  const registry = [facility(1,8), facility(2,8), facility(3,4), { ...facility(4,8), lat: 60 }]
  const rows = [item(1,1,'2026-12-30'), item(2,1), item(3,2), item(4,3), item(5,4),
    item(6,null), item(7,1,''), item(8,2,'2027-01-01'), item(9,7)]
  const task = todayDraft(rows, registry, snapshot, today)
  assert.deepEqual(task.ids, [1,2])
  assert.deepEqual(task.refs.map(r => r.point), [1,1,2])
  assert.deepEqual(task.refs.map(r => r.id), [1,2,3])
  assert.deepEqual(task.skipped.map(s => s.reason), ['所在格缺图','选区外','尚未登记设施','找不到设施'])
  assert.deepEqual(rows.map(r => bucket(r.reviewDate, today)).slice(5,8), ['今日','未预约','未来'])
  assert.equal(bucket(rows[0].reviewDate, today), '逾期')
  assert.deepEqual(todayDraft([{ ...rows[0], active:false }], registry, snapshot, today).refs, [])
})

test('dated source references travel with both requests, cannot be toggled off as optional', () => {
  const refs = [{ id:7, point:1, revision:3 }, { id:8, point:1, revision:1 }]
  const req = benchmark()
  assert.ok(!('fieldRefs' in previewPayload(req)))
  const draft = useDraft(ref([1,2]), shallowRef(), false, () => refs.map(r => r.point))
  draft.toggle(1)
  assert.deepEqual(draft.required,[1])
  const data = { ...req, points:[1,2], temporary:[], due:[1], planning:draft.settings, fieldRefs:refs }
  const preview = previewPayload(data)
  assert.deepEqual(preview.fieldRefs, refs)
  assert.deepEqual(freezePayload(data, 'k').fieldRefs, refs)
  refs[0].revision++
  assert.equal(preview.fieldRefs[0].revision, 3)
})

test('cell feedback must match the precise report, snapshot, branch and adopted revision', () => {
  const source = { history_id:4, snapshot_id:'h', source_revision:3, branch_id:'abc', revision:2 }
  const feedback = { ...item(1,2), cell:17, evidence:{ source, item:{cells:[7,8]} } }
  const items = [feedback, item(3,2)]
  assert.equal(evidenceItems(items, source, 8).length, 1)
  assert.equal(evidenceItems(items, source, 17).length, 0)
  for (const key of Object.keys(source)) {
    assert.equal(evidenceItems(items, { ...source, [key]:null }, 8).length, 0)
  }
  assert.deepEqual(evidenceLink(feedback).query, { report:4, branch:'abc', revision:2, cell:7 })
})

test('login restores a dashboard link with a point and issue, rejects external and malformed targets', () => {
  const link = '/dashboard/map-analysis?run=foo&point=-1&issue=2'
  assert.equal(returnPath(link), link)
  for (const value of ['//bad.tld', '/dashboard/../login','/login','https://bad.tld', ['/dashboard/history'],undefined]) {
    assert.equal(returnPath(value), '/dashboard/map-analysis')
  }
})
