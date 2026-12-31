<template>
  <div class="stop-settings">
    <label><input type="checkbox" :checked="draft.required.includes(id)"
      :disabled="p.locked || draft.inherited.includes(id)" @change="draft.toggle(id)" />
      {{ draft.inherited.includes(id) ? '来自核查事项的必查' : '本次必查' }}
    </label>
    <div class="tn-pair">
      <label>停留（秒）<input type="number" min="1" max="86400" step="1" :value="draft.settings.dwell[id]"
        :disabled="p.locked" @input="draft.controls.dwell[id] = asNumber($event)" /></label>
      <label>优先值（1–100）<input type="number" min="1" max="100" step="1" :value="draft.settings.weights[id]"
        :disabled="p.locked" @input="draft.controls.weights[id] = asNumber($event)" /></label>
    </div>
    <small v-if="!p.locked">停留包含本次到访的全部事项。优先值仅用于价值优先，不改变地形分。</small>
    <template v-if="temp">
      <small>仅本任务 · {{ temp.lat.toFixed(6) }}, {{ temp.lng.toFixed(6) }}</small>
      <label v-if="draft.pending.length && !p.locked">关联待处理事项
        <select :value="temp.issue || ''" @change="draft.link(id, ($event.target as HTMLSelectElement).value || null)">
          <option value="">独立临时点</option>
          <option v-for="item in draft.pending" :key="item.key" :value="item.key"
            :disabled="draft.linked.has(item.key) && item.key !== temp.issue">{{ title(item) }} · {{ item.reason }}</option>
        </select>
      </label>
      <small v-if="p.failed" class="tn-amber" role="alert">{{ p.failed }}</small>
    </template>
    <div v-if="p.plan?.selected?.visits.includes(id)" class="tn-mint">第 {{ p.plan.selected.visits.indexOf(id)+1 }} 站 · 含返程 {{ minutes(p.plan.selected.seconds) }} 分钟</div>
    <small v-else-if="p.status" class="tn-amber">{{ p.status }}</small>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { title } from '../handoff/format'
import { minutes } from './stops'
import { usePlanning } from './context'
const props = defineProps<{ id: number }>()
const p = usePlanning(), draft = p.draft
const temp = computed(() => draft.temporary.find(t => t.id === props.id))
const asNumber = (event: Event) => Number((event.target as HTMLInputElement).value)
</script>

<style scoped>
.stop-settings { display: grid; gap: 6px; min-width: 0; }
.stop-settings label { min-width: 0; }
</style>
