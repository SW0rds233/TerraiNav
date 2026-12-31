<template>
  <section v-if="must.length" class="pending-obligations">
    <p v-if="draft.unresolved.length" class="tn-muted">选地图「临时点」落点，在详情关联原事项。尚未定位的必查须处理后再冻结。</p>
    <article v-for="item in must" :key="item.key">
      <p>{{ title(item) }} · {{ item.reason }}</p>
      <div v-if="!draft.linked.has(item.key)" class="tn-line">
        <small class="tn-amber">{{ draft.settings.postponed[item.key] || '待定位' }}</small>
        <button v-if="!p.locked" @click="decide(item.key)">{{ draft.settings.postponed[item.key] ? '恢复必查' : '说明暂缓' }}</button>
      </div>
      <p v-else class="tn-mint">已关联临时点 {{ tag(draft.linked.get(item.key)!) }}</p>
    </article>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { title } from '../handoff/format'
import { tag } from './stops'
import { usePlanning } from './context'
const p = usePlanning()
const draft = p.draft
const must = computed(() => draft.pending.filter(i => i.kind === 'must'))
function decide(key: string) {
  if (draft.settings.postponed[key]) return draft.postpone(key, null)
  const reason = window.prompt('仅暂缓本次任务，请写明原因（1 至 300 字）。')
  if (reason !== null) {
    if (!reason.trim() || reason.trim().length > 300) window.alert('原因须为 1 至 300 字。')
    else draft.postpone(key, reason)
  }
}
</script>

<style scoped>
.pending-obligations { font-size: 12px; }
.pending-obligations article { padding-top: 5px; overflow-wrap: anywhere; }
</style>
