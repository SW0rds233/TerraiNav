import { test } from 'node:test'
import assert from 'node:assert/strict'
import { effectScope, ref, nextTick } from 'vue'
import { isReportPath, useReportMedia } from '../src/shared/http/useReportMedia.ts'

const first = '/uploads/map_abcd.png'
const second = '/static/output/heatmap_20261230_102036_a5a5.png'

test('only server report paths receive the account and model headers', () => {
  assert.equal(isReportPath(first), true)
  assert.equal(isReportPath(second), true)
  assert.equal(isReportPath('/static/output/pathmap_01_1_ae.png'), true)
  for (const url of ['//other.example' + first, 'https://other.example' + second,
    first + '?x=1', '/uploads/../map_a.png', '/static/output/legacy_heatmap_11.png', 'data:image/png,']) {
    assert.equal(isReportPath(url), false)
  }
})

test('late media is ignored and a retained crop shares one object URL until disposal', async t => {
  const scope = effectScope()
  t.after(() => scope.stop())
  const paths = ref([first, first, 'https://other.example/file'])
  const calls = []
  const url = scope.run(() => useReportMedia(() => paths.value, (path, signal) =>
    new Promise(resolve => calls.push({ path, signal, resolve }))))
  assert.equal(calls.length, 1)
  paths.value = [second]
  await nextTick()
  assert.equal(calls[0].signal.aborted, true)
  for (const request of calls) request.resolve(new Blob([request.path]))
  await nextTick()
  assert.equal(url(first), undefined)
  assert.match(url(second), /^blob:/)
  paths.value = [second, second]
  await nextTick()
  assert.equal(calls.length, 2)
  scope.stop()
  assert.equal(url(second), undefined)
})
