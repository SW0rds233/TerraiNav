<template>
  <section class="field-history" aria-label="设施档案">
    <div class="field-filters">
      <label>搜索设施<input v-model.trim="query" type="search" placeholder="名称或 F 编号"></label>
      <label>选择设施
        <select v-model="selected">
          <option disabled :value="0">选择设施</option>
          <option v-for="f in matches" :key="f.id" :value="f.id">F-{{ f.id }} · {{ f.name }}</option>
        </select>
      </label>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="loading" role="status">正在读取设施档案…</p>
    <p v-else-if="!matches.length">未找到设施。</p>
    <template v-else-if="record">
      <header class="field-action">
        <div>
          <h3>F-{{ record.facility.id }} · {{ record.facility.name }}</h3>
          <p>{{ record.facility.items || '暂无固定检查事项' }}</p>
          <small>{{ record.facility.lat.toFixed(6) }}, {{ record.facility.lng.toFixed(6) }}</small>
        </div>
        <div>
          <strong>待办 {{ active }} 项 · 未结异常 {{ anomalies }} 项</strong>
          <p v-if="record.lastPassed">最近完成或解决 · {{ localTime(record.lastPassed.recorded) }} · {{ record.lastPassed.task }}</p>
          <p v-else>暂无可确定时间的完成记录</p>
        </div>
      </header>
      <p v-if="!record.items.length" class="field-note">暂无逐项核验记录。</p>
      <article class="field-entry" v-for="item in ordered" :key="item.id">
        <div>
          <strong>{{ item.anomaly || '事项 #' + item.id }} · {{ item.status }} · {{ item.task }}</strong>
          <p>{{ item.label }}</p>
          <p v-if="item.note">{{ item.note }}</p>
          <small>{{ item.reviewDate ? '复查 ' + item.reviewDate + ' · ' : '' }}对照判读 {{ item.verdict }} · v{{ item.revision }}</small>
          <ItemHistory :item="item" />
        </div>
        <div class="field-links">
          <router-link v-if="item.evidence" :to="evidenceLink(item)!">原判读</router-link>
          <router-link v-if="item.dispatch" :to="dispatchLink(item)">执行任务</router-link>
          <router-link :to="issueLink(item)">原任务 →</router-link>
        </div>
      </article>
      <div v-if="record.legacy.length" class="field-group">
        <strong>尚未开启逐项核验的旧任务</strong>
        <p v-for="r in record.legacy" :key="r.run">
          <router-link :to="{ name:'map-analysis', query:{ run:r.run, point:record.facility.id } }">{{ r.task }}</router-link>
        </p>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { runs, requestError } from '@/components/dashboard/inspectionHistory'
import type { Facility } from '@/components/dashboard/facilities'
import ItemHistory from './ItemHistory.vue'
import { evidenceLink, issueLink, dispatchLink, localTime } from './work'
import type { FacilityArchive } from './types'

const initial = Number(useRoute().query.facility)
const list = ref<Facility[]>([]), selected = ref(0), query = ref('')
const record = ref<FacilityArchive>(), error = ref(''), loading = ref(true)
const matches = computed(() => list.value.filter(f => ('F-' + f.id + ' ' + f.name).toLowerCase().includes(query.value.toLowerCase())))
const ordered = computed(() => [...record.value?.items ?? []].sort((a,b) => Number(b.active) - Number(a.active)))
const active = computed(() => ordered.value.filter(i => i.active).length)
const anomalies = computed(() => ordered.value.filter(i => i.active && i.anomaly).length)
onMounted(async () => {
  try { list.value = (await runs.get<Facility[]>('facilities')).data }
  catch (e) { error.value = requestError(e) }
  finally { loading.value = false }
})
watch(matches, rows => {
  if (!rows.some(f => f.id === selected.value)) {
    selected.value = rows.find(f => f.id === initial)?.id ?? rows[0]?.id ?? 0
  }
})
watch(selected, async (id, _, cleanup) => {
  record.value = undefined
  error.value = ''
  loading.value = !!id
  if (!id) return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  try {
    const { data } = await runs.get<FacilityArchive>('facilities/' + id + '/archive', { signal:controller.signal })
    if (!controller.signal.aborted) record.value = data
  } catch (e) { if (!controller.signal.aborted) error.value = requestError(e) }
  finally { if (!controller.signal.aborted) loading.value = false }
})
</script>
