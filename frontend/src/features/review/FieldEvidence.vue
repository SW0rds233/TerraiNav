<template>
  <div class="review-fields">
    <div class="review-field review-captions"><span>核对项</span><span>初判</span><span>当前采用</span></div>
    <details v-for="fact in visible" :key="fact.key">
      <summary class="review-field">
        <span>{{ fact.label }}</span>
        <span>{{ value(first(fact)) }}</span>
        <strong :class="{ 'tn-mint': fact.review, 'tn-amber': fact.disputed }">
          {{ value(fact) }}<small v-if="fact.locked"> · 已锁</small>
        </strong>
      </summary>
      <p class="tn-muted">初判 · {{ first(fact)?.reason || first(fact)?.evidence }}</p>
      <p>{{ fact.source }} · {{ fact.reason || fact.evidence }}</p>
      <p v-if="fact.review" class="tn-muted">{{ fact.review.origin }} · {{ fact.review.observed_at || '观察时间未知' }} · v{{ fact.review.revision }}</p>
      <p v-if="fact.review && fact.review.reason !== fact.evidence">{{ fact.review.reason }}</p>
    </details>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { AnalyzedCell, Fact } from '@/components/dashboard/terrainGrid'
import { value } from './reviewFormat'
const props = defineProps<{ original: AnalyzedCell; current: AnalyzedCell; relief: boolean }>()
const visible = computed(() => props.current.facts.filter(f => !props.relief || ['elevation', 'slope'].includes(f.key)))
const first = (fact: Fact) => props.original.facts.find(f => f.key === fact.key)
</script>
