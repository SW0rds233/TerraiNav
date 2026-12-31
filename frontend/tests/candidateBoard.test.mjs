import test from 'node:test'
import assert from 'node:assert/strict'
import { effectScope, shallowRef } from 'vue'
import { useCandidates } from '../src/features/handoff/useCandidates.ts'

const source = { history_id: 7, snapshot_id: 'hangzhou', source_revision: 1, branch_id: 'copy', revision: 2 }
const item = { key: 'cell:8:clue', kind: 'clue', options: [1,2], blocked: [], cells:[8], score:null }
const facilities = [1,2].map(id => ({ id, cell_id: 8, available:true }))
const catalog = { source, items:[item], facilities, previous:null }
function setup(t, api) {
  const scope = effectScope(), origin = shallowRef(source), entered = []
  t.after(() => scope.stop())
  const board = scope.run(() => useCandidates(api, { source: () => origin.value,
    enter: id => { entered.push(id) }, failure: e => e.message }))
  return { board, origin, entered }
}

test('candidate board ignores an old response and clears selections when changing evidence', async t => {
  let finish
  const { board, origin } = setup(t, { catalog: () => new Promise(r => { finish=r }) })
  const pending = board.open()
  origin.value = { ...source, revision: 3 }
  finish(catalog)
  await pending
  assert.equal(board.data, undefined)
  assert.equal(board.busy, false)
  assert.equal(board.visible, false)
})

test('choices and undo stay local, repeated sends are guarded, previously accepted scope reloads', async t => {
  const prev = { key:item.key, ids:[1], must:[], action:'assign', reason:'' }
  let calls=0
  const { board, entered } = setup(t, {
    catalog: async () => ({ ...catalog, previous:{ id:'previous', choices:[prev] } }),
    create: async (ref, choices) => {
      calls++
      assert.deepEqual(ref,source)
      assert.deepEqual(choices[0].ids,[1,2])
      return { id:'confirmed', source:ref, points:[1,2], must:[], choices }
    },
  })
  await board.open()
  assert.equal(board.dirty, false)
  assert.deepEqual(board.summary.points,[1])
  board.toggle(item,2)
  assert.equal(board.dirty,true)
  board.undo()
  assert.equal(board.dirty,false)
  board.toggle(item,2)
  await Promise.all([board.send(), board.send()])
  assert.equal(board.error,'')
  assert.deepEqual(entered, ['confirmed'])
  assert.equal(calls,1)
  assert.equal(board.dirty,false)
})

test('a mismatched transfer cannot navigate or replace a selection', async t => {
  const { board, entered } = setup(t, { catalog:async () => catalog,
    create:async () => ({ id:'old',source:{ ...source, revision:1 },points:[2],must:[] }) })
  await board.open()
  board.toggle(item,1)
  await board.send()
  assert.equal(entered.length,0)
  assert.ok(board.error)
  assert.equal(board.dirty,true)
  assert.deepEqual(board.summary.points,[1])
})
