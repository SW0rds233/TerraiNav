<template>
  <section class="tn-section tn-stack">
    <div v-if="batch" class="tn-line">
      <strong>今日复查 · {{ batch.ids.length }} 站</strong>
      <router-link :to="{ name:'history', query:{ tab:'queue' } }">重新选择快照</router-link>
    </div>
    <details v-if="rows.length" :open="!!batch">
      <summary>{{ batch ? '到期必查' : '冻结时的复查来源' }} · {{ rows.length }} 项</summary>
      <article v-for="item in rows" :key="item.id">
        <strong>F-{{ item.point }} · {{ item.anomaly || '事项 #' + item.id }} · {{ item.status }}</strong>
        <p>{{ item.label }}</p>
        <small>{{ item.reviewDate }} ·
          <router-link :to="{ name:'map-analysis',query:{ run:item.originRun,point:item.originPoint,issue:item.id } }">
            {{ item.task }} · v{{ item.revision }}
          </router-link>
        </small>
      </article>
    </details>
    <p v-else class="tn-amber">此快照内没有可安排的到期设施。请另选快照或先登记临时点。</p>
    <details v-if="batch?.skipped.length" open>
      <summary>本次未排入 · {{ batch.skipped.length }} 项</summary>
      <article v-for="{item,reason} in batch.skipped" :key="item.id">
        <span class="tn-amber">{{ reason }} · </span>
        <router-link :to="issueLink(item)">{{ item.name }} · {{ item.task }}</router-link>
      </article>
    </details>
    <small v-if="batch">按设施合并到访，保留每项来源。若预约变化，请返回队列重新生成。</small>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { issueLink, type todayDraft } from './work'
import type { Followup } from './types'
const props = defineProps<{batch?: ReturnType<typeof todayDraft>; frozen: Followup[]}>()
const rows = computed(() => props.batch?.included.map(i => ({ ...i, point:i.facility!, label:i.note || i.label })) ?? props.frozen)
</script>

<style scoped>
article { border-top: 1px solid var(--rule); padding: 6px 0; overflow-wrap: anywhere; }
</style>
