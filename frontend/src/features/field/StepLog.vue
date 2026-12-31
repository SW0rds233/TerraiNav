<template>
  <div v-if="actual?.source === 'steps'" class="totals">
    <strong :class="actual.overBudget ? 'tn-amber' : 'tn-mint'">总用时 {{ minutes(actual.totalSeconds) }} 分{{ actual.overBudget ? ' · 超预算' : '' }}</strong>
    <small>行进 {{ minutes(actual.travelSeconds) }} · 检查 {{ minutes(actual.staySeconds) }} · 暂停 {{ minutes(actual.pauseSeconds ?? 0) }} 分</small>
    <small v-if="actual.differenceSeconds != null">较计划 {{ actual.differenceSeconds > 0 ? '+' : '' }}{{ minutes(actual.differenceSeconds) }} 分</small>
    <small v-else class="tn-amber">有跳站，保留实绩，整程用时不与原路线比较。</small>
  </div>
  <details>
    <summary>逐站记录 · {{ steps.length }} 步</summary>
    <ol class="step-log">
      <li v-for="(step,index) in steps" :key="index">
        <time :datetime="step.at">{{ step.at.replace('T',' ') }}</time>
        <strong>{{ verbs[step.action] }} {{ step.point !== null ? tag(step.point) : '' }}</strong>
        <p v-if="step.note">{{ step.note }}</p>
      </li>
    </ol>
  </details>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { minutes, tag } from '../planning/stops'
import { verbs } from './execution'
import { useChecks } from './context'

const field = useChecks()
const steps = computed(() => field.progress.view.events)
const actual = computed(() => field.timing)
</script>

<style scoped>
.totals, .step-log { display: grid; gap: 6px; }
.step-log { list-style: none; margin: 0; padding: 0; }
.step-log li { display: grid; grid-template-columns: auto 1fr; gap: 4px 12px; align-items: baseline; }
.step-log time { font-size: 12px; color: var(--muted); }
.step-log p { grid-column: 1 / -1; overflow-wrap: anywhere; white-space: pre-line; }
</style>
