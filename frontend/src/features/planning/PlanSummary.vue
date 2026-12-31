<template>
  <strong>{{ p.locked ? '已冻结' : modeNames[p.draft.controls.mode] }}</strong>
  <template v-if="p.view && p.plan">
    <span class="tn-optional">{{ strategyName(p.draft.controls.strategy, p.draft.settings) }}</span>
    <span>覆盖 {{ p.view.visits.length }}/{{ p.plan.eligible.length }}</span>
    <span>{{ p.view.minutes.toFixed(2) }} min</span>
    <span v-if="p.plan.required.length" class="tn-amber tn-optional">必查 {{ p.plan.required.length }}</span>
    <span v-if="p.view.deferred.length" class="tn-amber">顺延 {{ p.view.deferred.length }}</span>
  </template>
  <span v-else class="plan-note" :class="p.failed || p.plan ? 'tn-amber' : 'tn-muted'">{{ p.status }}</span>
</template>

<script setup lang="ts">
import { usePlanning } from './context'
import { modeNames, strategyName } from './view'
const p = usePlanning()
</script>

<style scoped>
.plan-note { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
@media(max-width: 985px) { .tn-optional { display: none; } }
</style>
