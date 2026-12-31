<template>
  <details :open="focus" class="field-check">
    <summary>
      <strong>{{ item.anomaly || '事项 #' + item.id }} · {{ item.status }}</strong>
      <small v-if="!done" class="tn-amber"> · 本次未填</small>
      <small v-else> · 已回填</small>
      <p>{{ item.task }} · {{ item.label }}</p>
    </summary>
    <div class="tn-stack">
      <small v-if="item.reviewDate" class="tn-amber">预约 {{ item.reviewDate }}</small>
      <router-link v-if="origin && item.evidence" :to="origin">
        核对来源 · {{ item.evidence.item.key }} · {{ item.evidence.source.branch_id ? '复核' : '初查' }}
        v{{ item.evidence.source.revision ?? item.evidence.source.source_revision }} →
      </router-link>
      <p v-if="item.note" class="notes">v{{ item.revision }} · {{ item.verdict }} · {{ item.note }}</p>
      <ItemHistory :item="item" />
      <div v-if="state.conflict" class="tn-stack" role="alert">
        <strong class="tn-amber">服务器已更新至 v{{ state.conflict.revision }}</strong>
        <p>{{ state.conflict.status }} · {{ state.conflict.verdict }} · {{ state.conflict.reviewDate || '无预约' }}</p>
        <p class="notes">{{ state.conflict.note || '无备注' }}</p>
        <p>下方保留的是你的 v{{ state.draft.revision }} 输入。</p>
        <button class="tn-outline" @click="field.reconcile(item.id, false)">采用服务器版本</button>
        <button class="tn-outline" @click="field.reconcile(item.id, true)">保留我的输入，重新核对</button>
      </div>
      <p v-else-if="state.error" class="tn-amber" role="alert">{{ state.error }}</p>
      <p v-else-if="state.message && !dirty" role="status" class="tn-mint">{{ state.message }}</p>
      <small v-else-if="dirty" class="tn-amber">有未提交的修改</small>
      <small v-if="canAmend && field.progress.view.state === 'cancelled'" class="tn-muted">任务已取消，仅可修订原有核验记录和复查日期。</small>
      <router-link v-if="item.dispatch && item.dispatch.run !== field.run" :to="dispatchLink(item)">
        本项已安排，前往「{{ item.dispatch.task }}」核验 →
      </router-link>
      <small v-else-if="blocked" class="tn-amber">该任务已取消或本站已跳过。已保存的记录保留，待复查预约可在任务结束后另排。</small>
      <PointResultForm v-else :previous="item" v-model="state.draft" :disabled="field.saving || !!state.conflict"
        :anomaly="!!item.anomaly" :ready="dirty || !done" @submit="field.submit(item)" />
      <button v-if="dirty && !state.conflict" class="tn-outline" :disabled="field.saving"
        @click="state.draft = newDraft(item); state.error = state.message = ''">放弃此项修改</button>
    </div>
  </details>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import PointResultForm from '@/components/dashboard/PointResultForm.vue'
import ItemHistory from './ItemHistory.vue'
import { useChecks } from './context'
import { changed, newDraft } from './drafts'
import { evidenceLink, dispatchLink } from './work'
import type { Assigned } from './types'

const props = defineProps<{ item: Assigned; focus: boolean }>()
const field = useChecks(), state = field.edit(props.item)
const dirty = computed(() => changed(state.draft, props.item))
const origin = computed(() => evidenceLink(props.item))
const done = computed(() => props.item.events.some(e => e.run === field.run))
const canAmend = computed(() => props.item.originRun === field.run && done.value)
const blocked = computed(() => field.progress.view.skipped.includes(props.item.point) ||
  (field.progress.view.state === 'cancelled' && !canAmend.value))
</script>

<style scoped>
.field-check { padding: 10px 0; border-top: 1px solid var(--rule); overflow-wrap: anywhere; }
.field-check summary { cursor: pointer; }
.field-check summary p { color: var(--text); margin-top: 4px; }
</style>
