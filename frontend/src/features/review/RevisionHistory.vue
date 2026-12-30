<template>
  <section class="tn-stack">
    <div class="tn-line">
      <h3>复核记录</h3>
      <button :disabled="review.busy" @click="refresh">载入最新版</button>
    </div>
    <label>查看采用版本
      <select :value="view.revision" @change="change" :disabled="review.busy">
        <option v-for="n in numbers" :key="n" :value="n">v{{ n }} {{ n === 1 ? '· 原始副本' : '' }}{{ n === view.head ? '· 当前版' : '' }}</option>
      </select>
    </label>
    <p class="tn-muted">{{ new Date(view.created_at).toLocaleString() }} · 来源报告 #{{ view.history_id }} v{{ view.source_revision }}
      <span v-if="view.parent_revision"> · 继承 v{{ view.parent_revision }}</span></p>
    <p>已复核 {{ ids(view.summary.reviewed) }}</p>
    <p>必查 {{ ids(view.summary.must) }} · 待核实 {{ ids(view.summary.pending) }}</p>
    <p v-if="!view.edits.length" class="tn-muted">原始判读副本，尚未采纳人工修订。</p>
    <article v-for="(edit, i) in view.edits" :key="i" class="review-entry">
      <div class="tn-line">
        <button @click="emit('locate', edit.cell_id)">{{ title(edit) }}</button>
        <span v-if="edit.lock" class="tn-amber">已锁</span>
      </div>
      <strong v-if="edit.value != null">{{ edit.value }}{{ edit.unit }}{{ edit.scale_m ? ' · 跨度 ' + edit.scale_m + ' m' : '' }}</strong>
      <p>{{ edit.reason }}</p>
      <small>账户 #{{ edit.actor }} · {{ edit.origin }} · {{ edit.observed_at || '观察时间未知' }}</small>
      <small v-if="edit.due">期限 {{ edit.due }}</small>
      <template v-if="edit.advice">
        <small>{{ edit.advice.model }} · {{ verdict[edit.advice.verdict] }}</small>
        <p>线索 · {{ edit.advice.clue }}</p>
        <p>{{ edit.advice.evidence }}</p>
      </template>
    </article>
    <button v-if="view.revision > 1" class="tn-outline" :disabled="review.busy"
      @click="review.propose(view.revision)">预览撤销 v{{ view.revision }} 的修订</button>
    <small v-if="view.revision > 1">撤销将在最新版上生成新版本。后续已修改同一格时需先解决依赖。</small>
    <button class="tn-outline" :disabled="review.busy" @click="emit('original')">回到原报告与副本列表</button>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Review } from './useReview'
import { ids, title, verdict } from './reviewFormat'
const props = defineProps<{ review: Review }>()
const emit = defineEmits<{ locate: [number]; original: [] }>()
const view = computed(() => props.review.current!)
const numbers = computed(() => Array.from({ length: view.value.head }, (_, i) => view.value.head - i))
function change(event: Event) {
  void props.review.inspect(Number((event.target as HTMLSelectElement).value))
}
function refresh() {
  if (props.review.dirty && !window.confirm('重新读取会替换未保存的待审项。继续吗？')) return
  void props.review.load(view.value.branch_id)
}
</script>
