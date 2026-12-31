<template>
  <section aria-label="复查队列">
    <div class="field-action">
      <div>
        <h3>{{ due.length }} 项到期待排 · {{ count }} 处已登记设施</h3>
        <p>{{ today }} 北京时间 · 已安排的事项可继续执行，其余到期事项按设施合并。</p>
      </div>
      <form v-if="due.length" class="field-filters" @submit.prevent="start">
        <label>复用选区和起点
          <select v-model="base" required>
            <option value="" disabled>选择已保存的快照</option>
            <option v-for="r in history" :key="r.id" :value="r.id">{{ r.name }} · {{ localTime(r.created) }}</option>
          </select>
        </label>
        <button class="field-main" :disabled="!base || !count">生成今日草稿</button>
      </form>
    </div>
    <p v-if="due.length" class="field-note">草稿将列出区外、缺图和未登记的事项。临时点可从原任务登记，旧格心保留原编号。</p>
    <div v-for="[group,rows] in groups" :key="group">
      <details v-if="rows.length" :open="group === '逾期' || group === '今日' || group === '已安排' || !due.length" class="field-group">
        <summary>{{ group }} · {{ rows.length }} 项</summary>
        <article v-for="i in rows" :key="i.id" class="field-entry">
          <div>
            <strong>{{ i.facility ? 'F-' + i.facility : '未登记' }} · {{ i.name }} · {{ i.anomaly || '事项 #' + i.id }}</strong>
            <p>{{ i.note || i.label }}</p>
            <p v-if="i.dispatch"><strong>已安排到 {{ i.dispatch.task }}</strong></p>
            <small>{{ i.task }} · 原格 {{ i.cell }} · {{ i.status }} · {{ i.reviewDate || '尚未安排日期' }}</small>
          </div>
          <router-link :to="dispatchLink(i)">{{ i.dispatch ? '继续执行' : '定位并核验' }} →</router-link>
        </article>
      </details>
    </div>
    <div v-if="queue.legacy.length" class="field-group">
      <h3>旧版预约 · {{ queue.legacy.length }} 项</h3>
      <p>先从原任务开启逐项核验。旧格心不会按格号关联设施。</p>
      <article v-for="r in queue.legacy" :key="r.run + ':' + r.point" class="field-entry">
        <span>{{ r.task }} · {{ r.name }} · 格 {{ r.cell }} · {{ r.reviewDate }}</span>
        <router-link :to="{ name:'map-analysis', query:{ run:r.run, point:r.point } }">查看原任务</router-link>
      </article>
    </div>
    <p v-if="!queue.items.length && !queue.legacy.length" class="field-note">目前没有待核验或预约的事项。</p>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useInspectionDay } from '@/components/dashboard/inspectionResults'
import { queueGroup, dispatchLink, localTime } from './work'
import type { HistoryEntry, Queue } from './types'

const props = defineProps<{queue: Queue; history: HistoryEntry[]}>()
const router = useRouter(), today = useInspectionDay()
const due = computed(() => props.queue.items.filter(i => !i.dispatch && i.reviewDate && i.reviewDate <= today.value))
const count = computed(() => new Set(due.value.map(i => i.facility).filter(Boolean)).size)
const groups = computed(() => ['逾期','今日','已安排','未来','未预约'].map(group =>
  [group, props.queue.items.filter(i => queueGroup(i, today.value) === group)] as const))
const base = ref(due.value.find(i => i.facility)?.originRun || props.history[0]?.id || '')
function start() {
  if (base.value && count.value) void router.push({ name:'map-analysis', query:{ queue:base.value } })
}
</script>
