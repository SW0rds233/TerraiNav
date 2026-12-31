import assert from 'node:assert/strict'
import test from 'node:test'
import { effectScope } from 'vue'
import { readyExecution, nextAction, makeStep, beijingMinute } from '../src/features/field/execution.ts'
import { useField } from '../src/features/field/useField.ts'

test('杭州逐站按冻结点序切换，暂停可恢复到站状态，跳过后保留临时编号', () => {
  const ready = readyExecution()
  const path = [1,-1]
  const running = { ...ready, state:'running', revision:1 }
  const paused = { ...running, state:'paused', current:1 }
  assert.equal(nextAction(ready, path), 'start')
  assert.equal(nextAction(running, path), 'arrive')
  assert.equal(nextAction(paused, path), 'resume')
  assert.equal(nextAction({ ...paused,state:'running' }, path), 'finish')
  const skipped = { ...running, skipped:[1] }
  assert.deepEqual(makeStep(skipped, path, 'arrive', '2026-12-31T08:20'), {
    action:'arrive', point:-1, revision:1, at:'2026-12-31T08:20', note:'',
  })
  assert.equal(nextAction({ ...skipped,finished:[-1] }, path), 'return')
  for (const state of ['completed','cancelled']) {
    assert.equal(nextAction({ ...running, state }, path), null)
  }
  assert.equal(beijingMinute(Date.parse('2026-12-31T16:02:05Z')), '2027-01-01T00:02')
})

test('晚到一步收到 409，保留本地说明与核验草稿，核对前不能再次提交', async t => {
  const scope = effectScope(), calls = []
  t.after(() => scope.stop())
  const item = {id:1,point:1,revision:1,status:'发现异常',note:'护栏',reviewDate:'2026-12-30',active:true,events:[]}
  const state = {...readyExecution(),state:'running',revision:1}
  const newest = {...state,revision:2,state:'paused',events:[{action:'pause',note:'同事已暂停'}]}
  const api = {
    load:async () => ({items:[item],execution:state,timing:null}),
    advance:async (id, step) => {
      calls.push([id,step])
      if(step.revision < 2) throw { current:{execution:newest,timing:null} }
      return {execution:{...newest,state:'running',revision:3},timing:null}
    },
    conflict:e=>e.current, failure:()=> '进度冲突',
  }
  const field = scope.run(()=>useField('hz',api,()=>{}))
  await field.load()
  const p = field.progress
  field.edit(item).draft.note = '核对中'
  p.open('pause',[1])
  p.command.note = '临时等候'
  await p.submit()
  assert.equal(p.view.state,'paused')
  assert.equal(p.command.note,'临时等候')
  assert.equal(field.edit(item).draft.note,'核对中')
  assert.equal(p.stale,true)
  await p.submit()
  assert.equal(calls.length,1)
  p.close()
  p.open('resume',[1])
  await p.submit()
  assert.equal(p.view.state,'running')
  assert.equal(calls[1][1].revision,2)
  assert.equal(p.command,null)
})
