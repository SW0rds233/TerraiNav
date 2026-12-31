<template>
  <section class="field-history">
    <p v-if="error" role="alert">{{ error }} <button @click="load">重试</button></p>
    <p v-else-if="loading" role="status">正在读取巡查记录…</p>
    <TodayQueue v-else-if="queue" :history="history" :queue="queue" />
    <template v-else>
      <div class="field-filters">
        <label>任务名称<input type="search" v-model.trim="search" placeholder="按名称筛选"></label>
        <label>保存日期（北京时间）<input type="date" v-model="date"></label>
        <button v-if="search || date" @click="date = search = ''">清除</button>
      </div>
      <p class="field-note" v-if="!history.length">还没有保存的巡查任务。<router-link to="/dashboard/map-analysis">新建巡查</router-link></p>
      <p v-else-if="!shown.length" class="field-note">没有符合条件的任务。</p>
      <article v-for="r in shown" :key="r.id" class="field-entry">
        <div>
          <strong>{{ r.name }}</strong>
          <small v-if="r.execution"> · {{ phases[r.execution] }}</small>
          <p v-if="r.summary">{{ r.summary.points }} 站 · 本次已填 {{ r.summary.filled }}/{{ r.summary.items }} 项 · 未结异常 {{ r.summary.anomalies }} · 当前到期 {{ r.summary.due }}</p>
          <p v-else>旧记录 · 打开后可开启逐项核验</p>
          <small>{{ localTime(r.created) }}</small>
        </div>
        <div class="field-links">
          <router-link :to="{ name:'map-analysis', query:{ run:r.id } }">回看与核验 →</router-link>
          <router-link :to="{ name:'map-analysis', query:{ copy:r.id } }">复制并调整</router-link>
        </div>
      </article>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, computed, ref } from 'vue'
import { runs, requestError } from '@/components/dashboard/inspectionHistory'
import { phases } from './execution'
import { dayOf, localTime } from './work'
import type { HistoryEntry, Queue } from './types'
import TodayQueue from './TodayQueue.vue'

const props = defineProps<{ showQueue: boolean }>()
const history = ref<HistoryEntry[]>([]), queue = ref<Queue>()
const search = ref(''), date = ref(''), loading = ref(true), error = ref('')
const shown = computed(() => history.value.filter(r =>
  r.name.toLowerCase().includes(search.value.toLowerCase()) && (!date.value || dayOf(r.created) === date.value)))
async function load() {
  error.value = ''
  loading.value = true
  try {
    const [rows, field] = await Promise.all([
      runs.get<HistoryEntry[]>(''), props.showQueue ? runs.get<Queue>('field/queue') : undefined,
    ])
    history.value = rows.data
    queue.value = field?.data
  } catch (e) { error.value = requestError(e) }
  finally { loading.value = false }
}
onMounted(load)
</script>
