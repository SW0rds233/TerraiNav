<template>
  <details class="time-log">
    <summary>{{ actual ? '整程补录 · ' + minutes(actual.totalSeconds) + ' 分' : '已完成巡查？补录完整行程' }}</summary>
    <form class="tn-stack" @submit.prevent="submit">
      <small class="tn-muted">按冻结顺序填写北京时间，精确到分钟。全部到访并返程后一次保存。</small>
      <template v-if="actual">
        <strong v-if="actual.differenceSeconds != null" :class="actual.overBudget ? 'tn-amber' : 'tn-mint'">
          {{ actual.overBudget ? '超过预算 · ' : '' }}较计划 {{ actual.differenceSeconds > 0 ? '+' : '' }}{{ minutes(actual.differenceSeconds) }} 分
        </strong>
        <small>行进 {{ minutes(actual.travelSeconds) }} 分 · 检查 {{ minutes(actual.staySeconds) }} 分</small>
      </template>
      <label>出发<input type="datetime-local" required v-model="draft.departed"></label>
      <div class="time-stop" v-for="(v,index) in draft.visits" :key="v.point">
        <strong>{{ index + 1 }} · {{ tag(v.point) }}</strong>
        <small v-if="actual">行进 {{ minutes(actual.visits[index]!.travelSeconds) }} 分 · 检查 {{ minutes(actual.visits[index]!.staySeconds) }} 分</small>
        <label>到达<input type="datetime-local" required v-model="v.arrival"></label>
        <label>完成<input type="datetime-local" required v-model="v.finished" :min="v.arrival"></label>
      </div>
      <label>返回起点<input type="datetime-local" required v-model="draft.returned"></label>
      <p v-if="error" class="tn-amber" role="alert">{{ error }}</p>
      <template v-if="conflict">
        <p>服务器 v{{ conflict.revision }} · {{ conflict.departed }} 至 {{ conflict.returned }}</p>
        <small v-for="v in conflict.visits" :key="v.point">{{ tag(v.point) }} · {{ v.arrival }} 至 {{ v.finished }}</small>
        <button type="button" class="tn-outline" @click="reconcile(false)">采用服务器实绩</button>
        <button type="button" class="tn-outline" @click="reconcile(true)">保留输入并重新核对</button>
      </template>
      <button class="tn-primary" :disabled="field.saving || !!conflict || !dirty">保存实绩</button>
      <button type="button" v-if="dirty && !conflict" class="tn-outline" :disabled="field.saving"
        @click="draft = timeDraft(visits,actual); error = ''">放弃补录修改</button>
      <small v-if="actual && !dirty" class="tn-mint" role="status">实绩已保存 · v{{ actual.revision }}</small>
    </form>
  </details>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { minutes, tag } from '../planning/stops'
import { timeDraft } from './drafts'
import { useChecks } from './context'
import { fieldService } from './service'
import type { Timing } from './types'

const props = defineProps<{ visits: number[] }>()
const field = useChecks(), actual = computed(() => field.timing)
const draft = ref(timeDraft(props.visits, actual.value))
const error = ref(''), conflict = ref<Timing>()
const dirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(timeDraft(props.visits, actual.value)))
defineExpose({ dirty })
async function submit() {
  if (field.saving || conflict.value || !dirty.value) return
  error.value = ''
  try {
    await field.saveTime(timeDraft([], draft.value))
    draft.value = timeDraft(props.visits, actual.value)
  } catch (e) {
    error.value = fieldService.failure(e)
    conflict.value = fieldService.conflict(e)
  }
}
function reconcile(keep: boolean) {
  field.progress.manual(conflict.value!)
  draft.value = keep ? { ...draft.value, revision: conflict.value!.revision } : timeDraft([], conflict.value!)
  conflict.value = undefined
  error.value = ''
}
</script>

<style scoped>
.time-stop { display: grid; gap: 6px; border-top: 1px solid var(--rule); padding-top: 8px; }
.time-stop label { grid-template-columns: auto minmax(0, 1fr); align-items: center; }
</style>
