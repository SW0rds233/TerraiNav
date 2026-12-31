<template>
  <section v-if="board.source" class="tn-section tn-stack">
    <div class="tn-line">
      <strong>本格现场反馈</strong>
      <button :disabled="loading" @click="load">{{ loading ? '读取中…' : loaded ? '刷新' : '查看核验' }}</button>
    </div>
    <p v-if="error" class="tn-amber" role="alert">{{ error }}</p>
    <template v-if="loaded">
      <small v-if="!visible.length" class="tn-muted">这份判读的当前版本在本格暂无关联核验。</small>
      <article class="tn-stack" v-for="i in visible" :key="i.id">
        <small class="tn-muted">{{ i.evidence?.item.key }} · {{ i.anomaly || '#' + i.id }} · {{ i.name }}</small>
        <strong>{{ i.status }} · {{ i.verdict }}</strong>
        <p>{{ i.label }}</p>
        <p v-if="i.note">{{ i.note }}</p>
        <ItemHistory :item="i" />
        <router-link :to="issueLink(i)">{{ i.task }} · 查看现场记录 →</router-link>
      </article>
      <small class="tn-muted" v-if="visible.length">逐项展示现场记录。原判读与分值保持不变。</small>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch, onScopeDispose } from 'vue'
import { requestError, runs } from '@/components/dashboard/inspectionHistory'
import { candidateBoard } from '../handoff/candidateContext'
import type { FieldItem } from './types'
import { evidenceItems, issueLink } from './work'
import ItemHistory from './ItemHistory.vue'

const props = defineProps<{cell: number}>()
const board = candidateBoard()
const items = ref<FieldItem[]>([]), loading = ref(false), loaded = ref(false), error = ref('')
const visible = computed(() => board.source ? evidenceItems(items.value, board.source, props.cell) : [])
let controller: AbortController | undefined
watch(() => board.source?.history_id, () => {
  controller?.abort()
  items.value = []
  loaded.value = loading.value = false
  error.value = ''
})
onScopeDispose(() => controller?.abort())
async function load() {
  if (!board.source || loading.value) return
  controller = new AbortController()
  const { signal } = controller
  error.value = ''
  loading.value = true
  try {
    const path = 'field/evidence/' + board.source.history_id
    const { data } = await runs.get<{items:FieldItem[]}>(path, { signal })
    if (!signal.aborted) { items.value = data.items; loaded.value = true }
  } catch (e) { if (!signal.aborted) error.value = requestError(e) }
  finally { if (!signal.aborted) loading.value = false }
}
</script>

<style scoped>
article { border-top: 1px solid var(--rule); padding-top: 8px; overflow-wrap: anywhere; gap: 6px; }
</style>
