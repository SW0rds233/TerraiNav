<template>
  <section class="tn-stack">
    <div class="tn-line">
      <h3>待审清单 · {{ selected }} / {{ review.pending.length }}</h3>
      <button :disabled="review.busy || !review.dirty" @click="save">
        {{ review.dirty ? '保存草稿' : review.staleDraft ? '旧草稿未载入' : '已同步' }}
      </button>
    </div>
    <div v-if="review.staleDraft" class="tn-stack">
      <p class="tn-amber">原草稿基于复核 v{{ review.head?.draft?.base_revision }}。请重新核对依据和锁定状态。</p>
      <button class="tn-outline" :disabled="review.busy" @click="restore">载入为未选项</button>
    </div>
    <p class="tn-muted" v-if="!review.pending.length">从判据或重判中加入要核对的事项。草稿和预览不会写入采用结果。</p>
    <p v-else class="tn-muted">只预览勾选项。手动采纳不发送模型请求。相同格号和字段只保留最近加入的一项。</p>
    <article class="review-entry" v-for="(edit, index) in review.pending" :key="edit.cell_id + edit.field">
      <div class="tn-line">
        <label><input type="checkbox" :checked="edit.enabled !== false" @change="edit.enabled = edit.enabled === false"
          :disabled="review.busy" />{{ title(edit) }}</label>
        <button :disabled="review.busy" @click="review.pending.splice(index, 1)">移除</button>
      </div>
      <strong v-if="edit.value != null">{{ edit.value }}{{ edit.unit }} {{ edit.lock ? ' · 采纳后锁定' : '' }}</strong>
      <p>{{ edit.reason }}</p>
      <small>{{ edit.origin }} · {{ edit.observed_at || '观察时间未知' }}{{ edit.due ? ' · 期限 ' + edit.due : '' }}</small>
    </article>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Review } from './useReview'
import { title } from './reviewFormat'
const props = defineProps<{ review: Review }>()
const selected = computed(() => props.review.pending.filter(e => e.enabled !== false).length)
function save() {
  if (!props.review.staleDraft || window.confirm('这会用当前待审项替换旧草稿，是否继续？')) void props.review.saveDraft()
}
function restore() {
  const r = props.review
  const old = r.head?.draft?.edits ?? []
  const extra = old.filter(i => !r.pending.some(e => e.cell_id === i.cell_id && i.field === e.field))
  if (extra.length + r.pending.length > 96) { r.error = '合并后超过 96 项，请先整理待审清单。'; return }
  r.pending.push(...extra.map(e => ({ ...e, enabled: false })))
}
</script>
