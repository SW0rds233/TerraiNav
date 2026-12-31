<template>
  <section class="tn-section tn-stack plan-mode">
    <div v-if="!p.locked" class="tn-segments">
      <button v-for="mode in modes" :key="mode" :aria-pressed="cfg.mode === mode" type="button"
        :disabled="mode === 'due' && !due && !p.draft.required.length && cfg.mode !== 'due'"
        @click="select(mode)">{{ modeNames[mode] }}</button>
    </div>
    <div class="tn-line">
      <strong>{{ p.locked ? '已冻结 · ' + modeNames[cfg.mode] : start ? '起点 · 格 ' + start : '起点待选' }}</strong>
      <button type="button" @click="emit('expand')">{{ p.speed }} km/h · {{ cfg.mode === 'all' ? '不限时' : p.budget + ' min' }}</button>
    </div>
    <p v-if="p.locked" class="tn-muted">格 {{ start }} 出发 · 当前到期 {{ due }} 处。回填不改动冻结路线，复制后可重新规划。</p>
    <p v-else-if="p.sample" class="tn-muted">格心基准 · 点 T-15 设为必查，再试算 63 或 68 分钟。此示例不保存。</p>
    <p v-else-if="cfg.mode === 'due'" class="tn-muted">本次只排到期与必查点，合并同一处到访。</p>
    <p v-else class="tn-muted">{{ hint }}</p>
    <div v-if="p.status && !p.loading" class="tn-amber" role="status">
      {{ p.status }}
      <p v-if="p.plan?.status === 'infeasible'">冲突点 {{ stopNames(p.plan.required) }}</p>
      <button v-if="p.failed" type="button" class="tn-outline" @click="p.retry">重新试算</button>
      <button v-else-if="!p.locked && ['empty','infeasible','unknown','conflict'].includes(p.plan?.status ?? '')"
        type="button" class="tn-outline" @click="emit('expand')">检查策略与时限</button>
    </div>
    <template v-if="p.view && p.plan">
      <div v-if="cfg.mode !== 'all'" class="budget-gauge">
        <div class="tn-line"><small>含返程 · 剩余 {{ minutes(Math.max(0, p.budget*60 - p.plan.selected!.seconds)) }} 分钟</small>
          <small v-if="cfg.objective === 'value'">优先值 {{ p.plan.selected!.value }}</small></div>
        <progress :max="p.budget * 60" :value="p.plan.selected!.seconds" aria-label="已用预算" />
      </div>
      <Itinerary />
    </template>
    <PlanDelta />
  </section>
</template>

<script setup lang="ts">
import { usePlanning } from './context'
import { modeNames, modes } from './view'
import { minutes, stopNames } from './stops'
import type { Settings } from './types'
import PlanDelta from './PlanDelta.vue'
import Itinerary from './Itinerary.vue'
defineProps<{ start?: number; hint?: string; due: number }>()
const emit = defineEmits<{ expand: [] }>()
const p = usePlanning()
const cfg = p.draft.controls
function select(mode: Settings['mode']) {
  cfg.mode = mode
  if (mode !== 'all') emit('expand')
}
</script>

<style scoped>
.plan-mode { gap: 8px; }
.plan-mode .tn-segments button { padding: 0 4px; font-size: 12px; }
.budget-gauge progress { display: block; margin-top: 4px; height: 6px; }
.plan-mode .tn-amber button { display: flex; margin-top: 5px; }
</style>
