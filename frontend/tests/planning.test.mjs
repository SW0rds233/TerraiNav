import assert from 'node:assert/strict'
import test from 'node:test'
import { effectScope, nextTick, ref, shallowRef } from 'vue'
import { benchmark } from '../src/features/planning/benchmark.ts'
import { useDraft } from '../src/features/planning/useDraft.ts'
import { usePreview } from '../src/features/planning/usePreview.ts'
import { previewPayload, freezePayload } from '../src/features/planning/request.ts'
import { previewRegrid } from '../src/features/inspection/regrid.ts'
import { regionCells } from '../src/components/dashboard/terrainGrid.ts'
import { mapStops, tag } from '../src/features/planning/stops.ts'

test('Hangzhou five-point sample has distinct temporary keys and a lean, image-free preview', () => {
  const r = benchmark()
  const input = previewPayload(r)
  assert.deepEqual(input.points, [-15, -3, -2, -6, -7])
  assert.equal(input.budget, 58)
  assert.equal(input.planning.dwell[-15], 60)
  assert.ok(!('image' in input.snapshot) && !('pointInfo' in input) && !('facilities' in input))
  assert.equal(input.temporary[0].lat, input.snapshot.cells[14].center[0])
  const draft = freezePayload(r, 'a'.repeat(64))
  assert.equal(draft.planKey, 'a'.repeat(64))
  assert.equal(draft.plan, undefined)
})

test('task-only T-1 coexists with F-1 and regrids by coordinates without changing identity', () => {
  const r = benchmark()
  const draft = useDraft(ref([1]), shallowRef(), false)
  const added = draft.add(r.snapshot.cells[7].center)
  const f = { id:1, lat:added.lat, lng:added.lng, name:'灯', items:'' }
  assert.deepEqual([tag(f.id), tag(added.id)], ['F-1','T-1'])
  const registry = mapStops([f], draft.temporary, {})
  assert.deepEqual(registry.map(p => p.id), [1, -1])
  const next = { ...r.snapshot, rows:6, cols:10, cells:regionCells(r.snapshot.bounds,6,10) }
  const change = previewRegrid({ version:3, points:[1,-1], due:[-1], start:r.snapshot.cells[0] }, registry, next)
  assert.deepEqual(change.points, [1,-1])
  assert.deepEqual(change.due, [-1])
  draft.forget([-1])
  assert.equal(draft.add(r.snapshot.cells[2].center).id, -2)
})

test('inherited and assigned musts survive toggles, reasons and reloading a copy', () => {
  const brief = shallowRef({ must:[1], released:{}, items:[{ key:'m6', kind:'must', action:'pending' }] })
  const ids = ref([1,2])
  const d = useDraft(ids, brief, false)
  const p = d.add([30.27,120.13])
  ids.value.push(p.id)
  d.toggle(1)
  assert.deepEqual(d.required, [1])
  d.toggle(2)
  d.postpone('m6','交接')
  d.link(-1,'m6')
  assert.deepEqual(d.settings.postponed, {})
  assert.deepEqual(d.required, [1,2,-1])
  assert.equal(d.unresolved.length, 0)
  d.settings.dwell[-1] = 90
  const copy = useDraft(ids, brief, false)
  copy.restore(d.settings, d.temporary)
  copy.link(-1, null)
  assert.deepEqual(copy.required, [1,2])
  assert.equal(copy.unresolved.length, 1)
  assert.equal(d.temporary[0].issue, 'm6')
  assert.equal(copy.settings.dwell[-1], 90)
  copy.forget([-1])
  assert.equal(copy.temporary.length, 0)
})

test('late or cancelled preview cannot replace a newer solution or enable stale saves', async t => {
  const scope = effectScope()
  t.after(() => scope.stop())
  const input = shallowRef({ budget:58 })
  const calls = []
  const p = scope.run(() => usePreview(input, (r, signal) =>
    new Promise(resolve => calls.push({ r, resolve, signal })), 0))
  const tick = async () => { await nextTick(); await new Promise(resolve => setTimeout(resolve, 5)) }
  await tick()
  input.value = { budget:63 }
  await tick()
  assert.ok(calls[0].signal.aborted)
  calls[1].resolve({ key:'fresh' })
  await tick()
  assert.equal(p.plan.value.key, 'fresh')
  calls[0].resolve({ key:'obsolete' })
  await tick()
  assert.equal(p.plan.value.key, 'fresh')
  input.value = null
  assert.equal(p.plan.value, null)
  await tick()
  assert.equal(calls.length, 2)
})
