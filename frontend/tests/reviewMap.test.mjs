import test from 'node:test'
import assert from 'node:assert/strict'
import { comparisonClips, changeLabel } from '../src/features/review/reviewMap.ts'

test('before and after crops share a seam when zoomed or panned', () => {
  assert.deepEqual(comparisonClips(900, 50, -300, 700), {
    before: 'inset(0 25% 0 0)', after: 'inset(0 0 0 75%)',
  })
  assert.equal(comparisonClips(900, 50, 600, 700).before, 'inset(0 100% 0 0)')
  assert.equal(comparisonClips(900, 50, 10, 400).after, 'inset(0 0 0 100%)')
})

test('map markers show a withdrawal, a fill and true zero separately', () => {
  assert.equal(changeLabel(100, null), '100 → —')
  assert.equal(changeLabel(null, 50), '— → 50')
  assert.equal(changeLabel(null, 0), '— → 0')
  assert.equal(changeLabel(0, 0), '')
})
