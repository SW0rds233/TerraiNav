import test from 'node:test'
import assert from 'node:assert/strict'
import { effectScope, ref } from 'vue'
import { useRejudge } from '../src/features/review/useRejudge.ts'

function setup(t, api) {
  const scope = effectScope()
  t.after(() => scope.stop())
  const selected = ref([8]), session = ref('offline')
  const state = scope.run(() => useRejudge(api, {
    scope: () => selected.value, session: () => session.value, revision: () => 2,
    branch: () => 'copy', failure: e => e.message,
  }))
  state.clue.value = '核实东侧交界'
  return { ...state, selected, session }
}

const response = { base_revision: 2, plan_id: 'plan-8', fields: ['boundary'],
  clue: '核实东侧交界', calls: 1, send_ids: [8], items: [{ cell_id: 8, status: 'send' }] }

test('Hangzhou 08 requires disclosure and a second action, suppressing duplicate and stale results', async t => {
  const sent = []
  let finish
  const form = setup(t, {
    plan: async () => response,
    ask: (...args) => {
      sent.push(args)
      return new Promise(resolve => { finish = resolve })
    },
  })
  await form.send()
  await form.check()
  assert.equal(sent.length, 0)
  const first = form.send()
  await form.send()
  assert.equal(sent.length, 1)
  assert.equal(sent[0][2], 'plan-8')
  assert.deepEqual(sent[0][1].send_ids, [8])
  form.selected.value = [4]
  assert.equal(sent[0].at(-1).aborted, true)
  finish(response)
  await first
  assert.equal(form.plan.value, undefined)
  assert.deepEqual(form.answers.value, [])
  await form.check()
  assert.match(form.error.value, /范围/)
})

test('a changed model session, clue or field selection invalidates the disclosure', async t => {
  const form = setup(t, { plan: async () => response })
  await form.check()
  assert.equal(form.plan.value.calls, 1)
  form.session.value = 'reconnected'
  assert.equal(form.plan.value, undefined)
  await form.check()
  form.fields.value.push('features')
  assert.equal(form.plan.value, undefined)
  form.fields.value.pop()
  await form.check()
  form.clue.value = '核实西侧交界'
  assert.equal(form.plan.value, undefined)
})

test('reject a send list containing an undisclosed crop', async t => {
  const form = setup(t, { plan: async () => ({ ...response, send_ids: [4, 8] }) })
  await form.check()
  assert.equal(form.plan.value, undefined)
  assert.match(form.error.value, /范围/)
})
