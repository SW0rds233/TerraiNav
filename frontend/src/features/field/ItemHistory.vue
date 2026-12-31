<template>
  <details v-if="item.events?.length" class="field-log">
    <summary>历次核验 · {{ item.events.length }} 条</summary>
    <article v-for="e in [...item.events].reverse()" :key="e.revision">
      <strong>v{{ e.revision }} · {{ e.status }} · {{ e.verdict }}</strong>
      <p>{{ e.note || '未填备注' }}</p>
      <small v-if="e.reviewDate">预约 {{ e.reviewDate }} · </small>
      <small>{{ e.recorded ? localTime(e.recorded) : '旧回填，时间未知' }} ·
        <router-link :to="{ name:'map-analysis', query:{ run:e.run, point:e.point, issue:item.id } }">{{ e.task }}</router-link>
      </small>
    </article>
  </details>
</template>

<script setup lang="ts">
import type { FieldItem } from './types'
import { localTime } from './work'
defineProps<{item: FieldItem}>()
</script>

<style scoped>
.field-log article { padding: 8px 0; border-top: 1px solid var(--rule, #b3c5d3); }
.field-log p { white-space: pre-wrap; margin: 4px 0; }
.field-log { overflow-wrap: anywhere; }
summary { cursor: pointer; }
</style>
