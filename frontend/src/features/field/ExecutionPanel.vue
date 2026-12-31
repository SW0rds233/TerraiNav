<template>
  <div class="execution tn-stack">
    <div class="tn-line" role="status">
      <strong :class="view.state === 'paused' || view.state === 'cancelled' ? 'tn-amber' : 'tn-mint'">
        {{ phases[view.state] }}
      </strong>
      <small>已离站 {{ view.finished.length }}/{{ visits.length }} · 跳过 {{ view.skipped.length }}</small>
    </div>
    <progress aria-label="已登记离站或跳过的站数" :value="view.finished.length + view.skipped.length" :max="visits.length" />
    <div v-if="point !== null" class="tn-line">
      <strong>{{ view.current === null ? '下一站' : '本站' }} · {{ tag(point) }} {{ field.at(point)[0]?.name }}</strong>
      <button @click="$emit('inspect', point)">{{ pending ? '待填 ' + pending + ' 项' : '查看本站' }} →</button>
    </div>
    <StepEntry v-if="progress.command" />
    <template v-else-if="next">
      <p v-if="manualDirty" class="tn-amber">请先保存或放弃整程补录。</p>
      <p v-else-if="field.dirty" class="tn-amber">离站、跳站和结束任务前，请先处理核验草稿。</p>
      <div :class="{ 'tn-pair': view.state === 'running' }">
        <button class="tn-primary" :disabled="busy || (field.dirty && ['finish','return'].includes(next))"
          @click="progress.open(next, visits)">{{ verbs[next] }}</button>
        <button v-if="view.state === 'running'" class="tn-outline" :disabled="busy"
          @click="progress.open('pause', visits)">暂停</button>
      </div>
      <div class="tn-line">
        <button v-if="next === 'arrive' && !hasFeedback" :disabled="busy || field.dirty"
          @click="progress.open('skip', visits)">跳过本站</button>
        <small v-else class="tn-muted">{{ view.events.length ? '已保存 ' + view.events.length + ' 步' : '按冻结点序逐站登记' }}</small>
        <button :disabled="busy || field.dirty" @click="progress.open('cancel', visits)">取消任务</button>
      </div>
    </template>
    <small v-else class="tn-muted">已结束。未结的到期事项可从今日队列重新安排。</small>
    <StepLog v-if="view.events.length && !view.manual" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { tag } from '../planning/stops'
import { useChecks } from './context'
import { phases, station, nextAction, verbs } from './execution'
import StepEntry from './StepEntry.vue'
import StepLog from './StepLog.vue'

const props = defineProps<{ visits: number[]; manualDirty: boolean }>()
defineEmits<{ inspect: [id: number] }>()
const field = useChecks(), progress = field.progress
const view = computed(() => progress.view)
const busy = computed(() => field.saving || props.manualDirty)
const next = computed(() => nextAction(view.value, props.visits))
const point = computed(() => station(view.value, props.visits))
const checks = computed(() => point.value === null ? [] : field.at(point.value))
const pending = computed(() => checks.value.filter(i => !i.events.some(e => e.run === field.run)).length)
const hasFeedback = computed(() => pending.value < checks.value.length)
</script>

<style scoped>
.execution { gap: 9px; padding-top: 12px; border-top: 1px solid var(--rule); font-variant-numeric: tabular-nums; }
.execution progress { height: 5px; accent-color: var(--mint); }
.execution .tn-primary { width: 100%; }
</style>
