import test from 'node:test'
import assert from 'node:assert/strict'
import { newDraft, reviewConflict, changed, timeDraft } from '../src/features/field/drafts.ts'

const item = { id:7, point:1, status:'发现异常', verdict:'未核实', note:'标识脱落', reviewDate:'2026-12-31', revision:1 }
const latest = { ...item, note:'已移交', status:'需复查', revision:2 }

test('reconciling one issue keeps unsent text in its draft and never changes another draft', () => {
  const a = newDraft(item), b = newDraft({ ...item, id:8 })
  assert.equal(changed(a,item), false)
  a.note = '已核对螺钉'
  a.status = '已解决'
  a.reviewDate = ''
  const copy = reviewConflict(a, latest, true)
  assert.equal(copy.note,'已核对螺钉')
  assert.equal(copy.revision,2)
  assert.equal(changed(copy,latest),true)
  assert.equal(b.note,'标识脱落')
  assert.equal(b.revision,1)
  assert.equal(a.revision,1)
  assert.deepEqual(reviewConflict(a, latest, false), newDraft(latest))
})

test('the actual log preserves frozen T/F sequence and owns its input fields', () => {
  const original = timeDraft([1,-1],null)
  assert.deepEqual(original.visits.map(v => v.point),[1,-1])
  const draft = timeDraft([], { ...original, revision:2 })
  draft.visits[0].arrival = '2026-12-31T10:00'
  assert.equal(original.visits[0].arrival,'')
  assert.equal(draft.revision,2)
})
