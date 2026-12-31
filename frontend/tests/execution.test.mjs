import assert from 'node:assert/strict'
import test from 'node:test'
import { benchmark } from '../src/features/planning/benchmark.ts'
import { todayDraft, dispatchLink, queueGroup } from '../src/features/field/work.ts'

test('杭州护栏的已安排事项只能跳转执行任务，同站另一项仍可排入新草稿', () => {
  const { snapshot } = benchmark()
  const [lat,lng] = snapshot.cells[7].center
  const day = '2026-12-31'
  const facility = {id:1,lat,lng,name:'湖岸护栏',items:'检查标识'}
  const a = {id:1,facility:1,reviewDate:day,active:true,revision:3,originPoint:-1,originRun:'early',
    dispatch:{run:'today',task:'已分派',point:1}}
  const b = {...a,id:2,dispatch:undefined}
  assert.equal(queueGroup(a,day),'已安排')
  assert.equal(queueGroup(b,day),'今日')
  assert.deepEqual(dispatchLink(a).query,{run:'today',point:1,issue:1})
  assert.deepEqual(todayDraft([a,b],[facility],snapshot,day).refs,[{id:2,point:1,revision:3}])
  assert.equal(todayDraft([a],[facility],snapshot,day).ids.length,0)
})
