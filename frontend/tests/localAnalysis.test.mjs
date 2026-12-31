import { test } from 'node:test'
import assert from 'node:assert/strict'
import { effectScope, ref } from 'vue'
import { useRefinement } from '../src/features/detail/useRefinement.ts'
import { verifyStudy } from '../src/features/detail/verifyLocal.ts'

const parent = { id: 8, nw: [30.3,120.1], se: [30.2,120.2], image_digest: 'p', pixel_window: [200,100,300,200] }
const source = { snapshot_id: 'lake', cells: Array(8).fill(parent), evidence: { profile: 'surface', version: 'v1' } }
const token = 'local-model'
const inputs = { size: 2, parent_id: 8, mode: 'original', reason: '核对交界', budget: 4 }
const plan = { ...inputs, study_id: 'abc', plan_id: 'ticket', base_revision: 1, snapshot_id: 'lake',
  scheduled: [1,2,3,4], calls: 4, profile: 'surface', parent_digest: 'p', image_size: [100,100] }
const rad = Math.PI/180
const y = lat => Math.asinh(Math.tan(lat * rad))
const at = (r,c) => [Math.atan(Math.sinh(y(30.3)+(y(30.2)-y(30.3))*r/2))/rad,120.1 + .05*c]
function study(queue) {
  const children = [1,2,3,4].map((id,i) => {
    const r = Math.floor(i/2), c = i%2
    return { id, path: '08/2/' + (r+1) + '/' + (c+1), row:r, col:c, parent_id:8, nw:at(r,c),
      se:at(r+1,c+1), center:at(r+.5,c+.5), pixel_window:[50*c,50*r,50*c+50,50*r+50] }
  })
  return { ...plan, id:'abc', rule_version:'v1', parent_window:parent.pixel_window, queue,
    status:queue.length ? 'running' : 'paused', children }
}
function setup(t, api) {
  const scope = effectScope()
  t.after(() => scope.stop())
  const selected = ref(8)
  const view = { branch_id:'branch', revision:1, result:source }
  const run = scope.run(() => useRefinement(api, {
    view: () => view, parent: () => selected.value, session: () => token, failure: String,
  }))
  run.reason = inputs.reason
  run.budget = 4
  return { run, selected }
}

test('a shifted child, invalid window or snapshot cannot be placed over the map', () => {
  const data = study([1,2,3,4])
  verifyStudy(data, source)
  data.children[2].center[0] += .001
  assert.throws(() => verifyStudy(data, source))
  const other = study([3])
  other.children[1].pixel_window[0]++
  assert.throws(() => verifyStudy(other, source))
  assert.throws(() => verifyStudy({ ...study([]), snapshot_id:'other' }, source))
})

test('confirm once then cancel during the first crop: no second child or automatic adoption', async t => {
  const calls = []
  let stop
  const { run } = setup(t, {
    plan: async () => ({ plan }),
    perform: async (_, action, data) => {
      calls.push([action, data.child_id])
      if (action === 'step') stop()
      return study(action === 'start' ? [1,2,3,4] : action === 'pause' ? [] : [2,3,4])
    },
  })
  stop = () => run.stop()
  await run.check()
  assert.deepEqual(calls, [])
  const work = run.start()
  await run.start()
  await work
  assert.deepEqual(calls, [['start',undefined], ['step',1], ['pause',undefined]])
  assert.equal(run.study.status,'paused')
})

test('new parent invalidates a pending response and the display budget cannot be exceeded', async t => {
  let finish
  const api = { plan: async () => new Promise(resolve => { finish = resolve }) }
  const { run, selected } = setup(t, api)
  const pending = run.check()
  selected.value = 7
  finish({ plan })
  await pending
  assert.equal(run.plan, undefined)
  selected.value = 8
  run.reason = inputs.reason
  api.plan = async () => ({ plan: { ...plan, calls: 5 } })
  await run.check()
  assert.equal(run.plan, undefined)
  assert.match(run.error,/清单/)
})
