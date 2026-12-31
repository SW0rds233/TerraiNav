import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { assign, decide, summarize, mark } from '../src/features/handoff/selection.ts'
import { prepareDraft, lockIds, checkRemoval, issueState } from '../src/features/handoff/transfer.ts'

const hz = JSON.parse(readFileSync(new URL('../../contracts/hangzhou-handoff.json', import.meta.url)))
const clue = { key: 'cell:8:clue', kind: 'clue', cells: [8], options: [1,2], score: null }
const required = { ...clue, key: 'cell:8:must', kind: 'must' }
const north = { ...required, key: 'cell:2:must', cells: [2], score: 0, options: [3] }
const missing = { ...required, key: 'cell:6:must', cells: [6], options: [] }
const list = [clue, required, north, missing]

test('Hangzhou 08 keeps distinct F IDs, one visit can have two issues, zero and unknown remain separate', () => {
  let picked = assign([], clue, 1)
  picked = assign(picked, clue, 2)
  picked = assign(picked, required, 2)
  picked = assign(picked, north, 3)
  assert.deepEqual(summarize(list, picked), { points: hz.selected, must: hz.required, pending: 1, unlocated: 1, excluded: 0 })
  assert.throws(() => assign(picked, missing, 1))
  assert.throws(() => assign(picked, north, 3))
  assert.throws(() => mark(picked, north, 3, ''))
  const released = mark(picked, north, 3, '本次由值班员接手')
  assert.deepEqual(summarize(list, released).must, [2])
  assert.equal(released.at(-1).reason, '本次由值班员接手')
  assert.deepEqual(summarize(list, assign(released, north, 3)).points, [1, 2])
  assert.equal(north.score, 0)
  assert.equal(clue.score, null)
})

test('exclusion requires a reason, undo restores the previous selection and locks survive deduplication', () => {
  const selected = mark(assign([], clue, 1), clue, 1)
  assert.throws(() => decide(selected, clue, 'exclude', '已处理'))
  const normal = mark(selected, clue, 1, '只作为普通巡查')
  assert.throws(() => decide(normal, clue, 'exclude', '   '))
  const excluded = decide(normal, clue, 'exclude', '已经完成')
  assert.deepEqual(summarize(list, excluded).points, [])
  assert.equal(summarize(list, excluded).excluded, 1)
  assert.deepEqual(summarize(list, selected).must, [1])
  assert.deepEqual(decide(excluded, clue, 'reset'), [])
})

test('reusing the original grid accepts refusal but blocks missing, foreign, or relocated facilities', () => {
  const data = { bounds: { north: 31, south: 30, east: 121, west: 120 },
    rows: 1, cols: 1, cells: [{ id: 1, nw: [31,120], se: [30,121], center: [30.5,120.5], missing: null }],
    image: 'data:image/png;base64,png' }
  const link = { id: 'key', points: [2], must: [2], items: [{ ids: [2], must: [2] }] }
  const second = { id: 2, lat: 30.5, lng: 120.5, name: '东岸灯', items: '核对编号' }
  const draft = { handoff: link, snapshot: data, start: 1 }
  const first = prepareDraft(draft, [second], 'key')
  assert.equal(first.start.id, 1)
  assert.equal(first.pointInfo[2].name, second.name)
  assert.deepEqual(first.ids, [2])
  assert.throws(() => prepareDraft(draft, [second], 'stale'))
  assert.throws(() => prepareDraft(draft, [], 'key'))
  assert.throws(() => prepareDraft(draft, [{ ...second, lat: 35 }], 'key'))
  assert.throws(() => prepareDraft({ ...draft, snapshot: { ...data, cells: [{ ...data.cells[0], missing: '影像缺失' }] } }, [second], 'key'))
})

test('required points survive regrid and removal until explicit release, disconnected work remains visible', () => {
  const draft = { must: [2, 3], released: { 3: '现场已核实' } }
  const locked = lockIds(draft)
  assert.deepEqual(locked, [2])
  assert.match(checkRemoval(locked, [3,2]), /F-2/)
  assert.equal(checkRemoval(locked, [1,3]), '')
  assert.equal(issueState({ action:'pending', located:false }, []), '待定位')
  assert.equal(issueState({ action:'assign', ids:[1,2] }, [2]), '部分移出')
  assert.equal(issueState({ action:'assign', ids:[1] }, [2]), '已移出')
  assert.equal(issueState({ action:'defer' }, []), '暂缓')
})
