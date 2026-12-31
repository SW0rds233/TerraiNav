<template>
  <section class="tn-section tn-stack local-panel">
    <div class="tn-line">
      <button :disabled="local.run.running" @click="local.close()">‹ 返回判据与版本</button>
      <button @click="local.overview()">全局</button>
    </div>
    <div class="tn-segments detail-shapes" role="group" aria-label="区域与子格">
      <button :aria-pressed="local.tab === 'regions'" :disabled="local.run.running" @click="local.open('regions')">圈选区域</button>
      <button :aria-pressed="local.tab === 'refine'" @click="local.open('refine')">精细分析</button>
    </div>
    <RegionEditor v-if="local.tab === 'regions'" :review="review" />
    <RefineEditor v-else v-model:session="session" :review="review" />
  </section>
</template>

<script setup lang="ts">
import type { Review } from '../review/useReview'
import { localWorkspace } from './localContext'
import RegionEditor from './RegionEditor.vue'
import RefineEditor from './RefineEditor.vue'
defineProps<{ review: Review }>()
const session = defineModel<string>('session', { required: true })
const local = localWorkspace()
</script>
