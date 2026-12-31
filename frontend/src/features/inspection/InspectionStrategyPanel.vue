<template>
  <div class="tn-fold-body">
    <div class="tn-line">
      <strong>到期复查 · 策略对比</strong>
      <span class="tn-muted">每处 1 min · 含返程</span>
    </div>
    <div class="tn-pair">
      <label>速度 km/h<input type="number" v-model.number="speed" min="0.1" step="0.1" :disabled="locked" /></label>
      <label>时限 min<input type="number" v-model.number="budget" min="1" :disabled="locked" /></label>
    </div>
    <p v-if="!validParams" class="tn-amber">请填写大于零的速度和时限。</p>
    <template v-else-if="comparisons">
      <button class="tn-strategy" v-for="item in comparisons" :key="item.order"
        :aria-pressed="reviewOrder === item.order" :disabled="locked && item.order !== reviewOrder"
        @click="emit('choose', item.order)">
        <span>{{ item.label }}</span><span>覆盖 {{ item.result.visited.length }}/{{ dueCount }}</span>
        <span>{{ item.result.distance.toFixed(0) }} m</span><span>{{ item.result.minutes.toFixed(1) }} min</span>
        <span class="tn-amber">顺延 {{ item.result.deferred.length }} 处</span>
      </button>
    </template>
    <p v-else class="tn-muted">设置起点并标记到期检查点后可对比方案。</p>
  </div>
</template>

<script setup lang="ts">
import type { ReviewOrder } from '@/components/dashboard/inspectionPlan'
import type { Comparison } from './useInspectionPlans'

const speed = defineModel<number>('speed', { required: true })
const budget = defineModel<number>('budget', { required: true })
defineProps<{
  locked: boolean
  validParams: boolean
  comparisons: Comparison[] | null
  dueCount: number
  reviewOrder: ReviewOrder
}>()
const emit = defineEmits<{ choose: [order: ReviewOrder] }>()
</script>
