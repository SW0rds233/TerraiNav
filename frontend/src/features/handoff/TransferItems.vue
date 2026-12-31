<template>
  <section class="tn-section tn-stack transfer-brief">
    <div class="tn-line">
      <strong>核查事项 · {{ version(brief.source) }}</strong>
      <router-link :to="origin">回看来源</router-link>
    </div>
    <PendingIssues v-if="planning" />
    <small v-else-if="unassigned" class="tn-amber">另有 {{ unassigned }} 项必查尚未关联设施，未排入路线。</small>
    <details :open="!points.length">
      <summary>必查 {{ required.length }} 处 · 待处理 {{ pending.length }} 项 · 查看全部</summary>
      <p class="tn-muted">{{ planning ? '必查保留至返程。临时点只关联本任务，新增设施可回来源重新审阅。' : '必查随例行巡查带入。到期复查只列到期设施。' }}</p>
      <p class="tn-amber" v-if="required.length">本次必查 {{ stopNames(required) }}</p>
      <IssueList :items="ordered" :points="points" :brief="brief" />
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { version } from './format'
import type { Brief } from './types'
import PendingIssues from '../planning/PendingIssues.vue'
import { stopNames } from '../planning/stops'
import IssueList from './IssueList.vue'
const props = defineProps<{ brief: Brief; points: number[]; required: number[]; planning?: boolean }>()
const origin = computed(() => {
  const source = props.brief.source
  return { name: 'terrain-analysis', query: { report: String(source.history_id),
    ...(source.branch_id ? { branch:source.branch_id, revision:String(source.revision) } : {}) } }
})
const pending = computed(() => props.brief.items.filter(i => i.action === 'pending'))
const unassigned = computed(() => pending.value.filter(i => i.kind === 'must').length)
const ordered = computed(() => [...pending.value, ...props.brief.items.filter(i => i.action !== 'pending')])
</script>

<style scoped>
.transfer-brief { gap: 5px; background: var(--raised); font-size: 13px; overflow-wrap: anywhere; }
.transfer-brief details p { margin: 6px 0; font-size: 12px; }
</style>
