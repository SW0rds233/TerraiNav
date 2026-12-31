import test from 'node:test'
import assert from 'node:assert/strict'
import { effectScope } from 'vue'
import { useField } from '../src/features/field/useField.ts'

const row = id => ({ id, point:1, active:true, revision:1, status:'发现异常', verdict:'未核实', reviewDate:'2026-12-30',
  note:'松动', events:[{ run:'earlier' }] })
test('杭州同站两项冲突，独立草稿留存，核对后显式提交，不覆盖另一项', async t => {
  const scope = effectScope()
  t.after(() => scope.stop())
  const calls = [], summaries = []
  const server = { ...row(1), revision:2, note:'处理中' }
  const service = {
    load: async () => ({ items:[row(1),row(2)], timing:null }),
    save: async (run, id, body) => {
      calls.push({ run, id, ...body })
      if (body.revision !== server.revision) throw { current:server }
      return { ...server,...body, active:false, revision:3, events:[...server.events,{run}] }
    },
    failure: () => '版本冲突', conflict:e => e.current,
  }
  const field = scope.run(() => useField('today', service, s => summaries.push(s)))
  await field.load()
  const [a,b] = field.at(1)
  assert.equal(field.filled,0)
  const form = field.edit(a)
  Object.assign(form.draft, { status:'已解决', reviewDate:'', note:'已加固' })
  field.edit(b).draft.note = '另一处正在核对'
  await field.submit(a)
  assert.equal(form.draft.note,'已加固')
  assert.equal(form.conflict.note,'处理中')
  assert.equal(form.draft.revision,1)
  await field.submit(a)
  field.reconcile(1, true)
  assert.equal(calls.length,1)
  assert.equal(form.draft.revision,2)
  await field.submit(field.at(1)[0])
  assert.equal(calls.length,2)
  assert.equal(calls[1].note,'已加固')
  assert.equal(field.filled,1)
  assert.equal(field.edit(b).draft.note,'另一处正在核对')
  assert.equal(field.dirty,true)
  assert.equal(summaries.at(-1).status,'待办 1/2')
  assert.equal(summaries.at(-1).reviewDate,'2026-12-30')
})

test('尚未填写的必查点保留原到期标记', async t => {
  const scope = effectScope()
  t.after(() => scope.stop())
  const pending = { ...row(1), status:'待核验', revision:0, reviewDate:'', events:[] }
  const service = { load: async () => ({items:[pending], timing:null}) }
  const updates = []
  const field = scope.run(() => useField('today', service, r => updates.push(r)))
  await field.load()
  assert.equal(field.items.length,1)
  assert.equal(updates.length,0)
})
