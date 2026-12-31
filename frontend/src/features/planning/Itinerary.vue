<template>
  <details v-if="selected && p.plan" class="itinerary">
    <summary>分段估时 · 返程 {{ minutes(selected.legs.at(-1)!.travel) }} min</summary>
    <p class="tn-muted">行进 {{ minutes(selected.seconds - stay) }} 分钟，检查 {{ minutes(stay) }} 分钟。直连估算，未核实道路通行。</p>
    <div class="leg tn-muted"><span>到达</span><span>距离</span><span>行进</span><span>停留</span></div>
    <div v-for="leg in selected.legs" :key="leg.to ?? 'home'" class="leg">
      <span>{{ leg.to ? tag(leg.to) : '返程' }}</span><span>{{ Math.round(leg.metres) }} m</span>
      <span>{{ minutes(leg.travel) }} 分</span><span>{{ leg.dwell }} 秒</span>
    </div>
    <p v-if="p.locked" class="tn-muted">{{ p.plan.version }} · {{ p.plan.engine }} · {{ p.plan.costModel }}</p>
  </details>
  <p v-if="selected?.reason" class="tn-amber defer-note">
    顺延 {{ selected.deferred.length }} 处 · {{ reasons[selected.reason] }}
  </p>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { usePlanning } from './context'
import { tag, minutes } from './stops'
import { reasons } from './view'
const p = usePlanning()
const selected = computed(() => p.plan?.selected)
const stay = computed(() => selected.value?.legs.reduce((n, l) => n+l.dwell, 0) ?? 0)
</script>

<style scoped>
.itinerary, .defer-note { font-size: 12px; }
.leg { display: grid; grid-template-columns: 1fr 1.1fr 1.2fr .9fr; text-align: right; padding: 5px 0; border-bottom: 1px solid var(--rule); }
.leg span:first-child { text-align: left; overflow-wrap: anywhere; }
</style>
