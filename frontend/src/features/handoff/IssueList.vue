<template>
  <article v-for="item in items" :key="item.key" class="transfer-issue">
    <div class="tn-line">
      <strong>{{ title(item) }}</strong>
      <small v-if="!point" :class="item.action === 'pending' ? 'tn-amber' : 'tn-muted'">{{ issueState(item,points) }}</small>
    </div>
    <p>{{ item.reason }}</p>
    <small class="tn-muted">{{ item.origin }}{{ dates(item) ? ' · ' + dates(item) : '' }}</small>
    <small v-if="item.ids.length">{{ item.ids.map(n => tag(n, item)).join('、') }}</small>
    <small v-if="item.decision" class="tn-muted">决定依据 · {{ item.decision }}</small>
    <template v-for="id in item.must" :key="id">
      <small v-if="brief.released[id]" class="tn-amber">F-{{ id }} 已解除 · {{ brief.released[id] }}</small>
    </template>
  </article>
</template>

<script setup lang="ts">
import { tag as pointTag } from '../planning/stops'
import { title, dates } from './format'
import type { Brief, FrozenIssue } from './types'
import { issueState } from './transfer'
const props = defineProps<{ items: FrozenIssue[]; points: number[]; brief: Brief; point?: number }>()
function tag(id: number, item: FrozenIssue) {
  const state = !props.points.includes(id) ? ' 已移出' : item.must.includes(id) && !props.brief.released[id] ? ' 必查' : ''
  return pointTag(id) + state
}
</script>

<style scoped>
.transfer-issue { display: grid; gap: 4px; padding: 10px 0; border-top: 1px solid var(--rule); font-size: 13px; overflow-wrap: anywhere; }
.transfer-issue small { font-size: 12px; }
</style>
