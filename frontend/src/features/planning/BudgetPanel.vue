<template>
  <section class="tn-fold-body budget-panel" aria-label="预算试算与策略对比">
    <div class="budget-controls">
      <label>速度 km/h<input type="number" v-model.number="p.speed" min="0.01" step="0.1" :disabled="p.locked" /></label>
      <template v-if="cfg.mode !== 'all'">
        <label>时限 min<input type="number" v-model.number="p.budget" min="0.01" step="1" :disabled="p.locked" /></label>
        <input v-if="!p.locked" aria-label="调整巡查时限（分钟）" type="range" min="1"
          :max="Math.max(120, Math.ceil(p.budget / 60) * 60)" step="1" v-model.number="p.budget" />
        <label><select v-model="cfg.objective" aria-label="选点目标" :disabled="p.locked">
          <option value="coverage">覆盖优先</option><option value="value">价值优先</option>
        </select></label>
      </template>
      <span v-else class="tn-muted">全访不设时限 · 全部检查并返回起点</span>
      <span v-if="p.plan" class="tn-muted">{{ p.plan.exact ? '小规模精确求解' : '启发式试算' }}</span>
    </div>
    <div v-if="p.plan && p.plan.status !== 'unlocated'" class="budget-choices">
      <button v-for="row in choices" :key="row.key" type="button" :aria-pressed="cfg.strategy === row.key"
        :disabled="p.locked || !row.result?.visits.length || !!row.result.missing.length"
        @click="cfg.strategy = row.key">
        <strong>{{ strategyName(row.key, p.draft.settings) }}</strong>
        <template v-if="row.result">
          <span>{{ row.result.visits.length }}/{{ p.plan.eligible.length }} 处 · {{ minutes(row.result.seconds) }} min</span>
          <small v-if="row.result.missing.length" class="tn-amber" :title="stopNames(row.result.missing)">漏查 {{ stopNames(row.result.missing) }}</small>
          <small v-else-if="cfg.objective === 'value' && cfg.mode !== 'all'">合计优先值 {{ row.result.value }}</small>
          <small v-else>{{ row.result.visits.length === p.plan.eligible.length ? '全部到访' : '顺延 ' + (p.plan.eligible.length - row.result.visits.length) + ' 处' }}</small>
        </template>
        <span v-else class="tn-amber">未找到可行方案</span>
      </button>
    </div>
    <div v-if="p.plan && cfg.mode !== 'all' && steps.length" class="budget-steps">
      <small>{{ p.plan.exact ? '下一档与增时试算' : '可行试算' }}</small>
      <button v-for="s in steps" :key="s.budget" :disabled="p.locked" :title="'按推荐策略到访 ' + stopNames(s.visits)"
        @click="apply(s.budget)">
        {{ s.budget }} 分钟 · {{ s.visits.length }} 处
      </button>
    </div>
    <p v-else-if="!p.view" class="tn-muted" role="status">{{ p.status }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { usePlanning } from './context'
import { minutes, stopNames } from './stops'
import { strategies, strategyName } from './view'
const p = usePlanning()
const cfg = p.draft.controls
const choices = computed(() => strategies.map(key => ({ key, result: p.plan?.choices[key] })))
const steps = computed(() => {
  if (!p.plan || p.plan.selected?.deferred.length === 0) return []
  const rows = [...p.plan.trials]
  const first = p.plan.steps[0]
  if (first && cfg.objective === 'coverage') rows.push(first)
  return [...new Map(rows.map(r => [r.budget, r])).values()].sort((a,b) => a.budget - b.budget)
})
function apply(minutes: number) {
  p.budget = minutes
  cfg.strategy = 'smart'
}
</script>

<style scoped>
.budget-controls, .budget-steps, .budget-controls label { display: flex; gap: 10px; align-items: center; white-space: nowrap; }
.budget-controls input[type=number] { max-width: 80px; }
.budget-controls input[type=range] { min-width: 70px; flex: 1; }
.budget-choices { display: grid; gap: 8px; grid-template-columns: repeat(3, minmax(0,1fr)); }
.budget-choices button { padding: 7px 12px; display: grid; gap: 1px; justify-items: start; justify-content: stretch; text-align: left; background: var(--raised); box-shadow: var(--edge); }
.budget-choices button[aria-pressed=true] { box-shadow: inset 0 0 0 1px var(--mint); color: var(--mint); opacity: 1; }
.budget-choices button:disabled { opacity: .8; }
.budget-choices small { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.budget-steps button { color: var(--mint); background: var(--raised); padding: 4px 10px; }
@media (max-width: 1120px) {
  .budget-controls span, .budget-steps small { display: none; }
  .budget-controls, .budget-steps { flex-wrap: wrap; gap: 6px; }
}
@media (max-width: 580px) {
  .budget-controls input[type=range], .budget-choices small { display: none; }
  .budget-choices button { padding: 5px; font-size: 11px; }
}
</style>
