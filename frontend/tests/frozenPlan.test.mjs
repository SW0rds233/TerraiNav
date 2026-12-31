import { test } from 'node:test'
import assert from 'node:assert/strict'
import { benchmark } from '../src/features/planning/benchmark.ts'
import { restoreDraft, routeView } from '../src/features/planning/restore.ts'

test('read saved visit order without reordering, add the return leg, suppress invalid plans', () => {
  const r = benchmark()
  const stops = new Map(r.temporary.map(p => [p.id, { id:p.id, center:[p.lat,p.lng] }]))
  const selected = { visits:[-7,-15,-3,-2], deferred:[-6], seconds:3773.4, metres:3926,
    legs:[-7,-15,-3,-2,null].map(to => ({ to })), missing:[] }
  const view = routeView({ status:'ok', selected }, r.snapshot.cells[0], i => stops.get(i))
  assert.deepEqual(view.visits, selected.visits)
  assert.deepEqual(view.deferred, [-6])
  assert.deepEqual(view.route, [r.snapshot.cells[0].center, ...selected.visits.map(i => stops.get(i).center), r.snapshot.cells[0].center])
  assert.equal(view.minutes.toFixed(2), '62.89')
  assert.equal(routeView({ status:'infeasible', selected }, r.snapshot.cells[0], () => assert.fail()), null)
})

test('a legacy cell copy becomes temporary, a v2 facility stays a facility, v3 copy drops frozen output', () => {
  const b = benchmark()
  const v1 = { ...b, version:1, points:[15,2], due:[15], pointInfo:{ 15:{name:'远点',items:''} } }
  const copy = restoreDraft(v1)
  assert.deepEqual(copy.points, [-15,-2])
  assert.deepEqual(copy.due, [-15])
  assert.equal(copy.pointInfo[-15].name,'远点')
  assert.equal(copy.temporary[0].lat, b.snapshot.cells[14].center[0])
  const v2 = { ...v1, version:2, reviewOrder:'nearest' }
  const second = restoreDraft(v2)
  assert.deepEqual(second.points,[15,2])
  assert.deepEqual(second.temporary,[])
  assert.equal(second.planning.strategy,'nearest')
  assert.equal(restoreDraft({ ...b, plan:{key:'never reuse'} }).plan, undefined)
  assert.deepEqual(v1.points, [15,2])
})
