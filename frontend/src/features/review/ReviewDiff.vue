<template>
  <section class="tn-stack">
    <div class="tn-line"><h3>修改前后 · 暂未采纳</h3><span class="tn-mint">{{ preview.edits.length }} 项可采纳</span></div>
    <p class="tn-muted">基准 v{{ preview.base_revision }} · 拖动地图分隔线对照。仅采用下方通过的项目。</p>
    <LocalDiff :preview="preview" :before="before" />
    <article class="review-change" v-for="row in rows" :key="row.id">
      <div class="tn-line">
        <button @click="emit('locate', row.id)">定位格 {{ code(row.id) }}</button>
        <strong>{{ score(row.old.score) }} → <span class="tn-mint">{{ score(row.next.score) }}</span></strong>
      </div>
      <div v-for="out in row.items" :key="out.index" class="review-entry">
        <div class="tn-line">
          <span>{{ names[out.field] }}</span>
          <small :class="out.status === 'ready' ? 'tn-mint' : 'tn-amber'">{{ outcome[out.status] }}</small>
        </div>
        <template v-if="out.status === 'ready'">
          <template v-if="row.next.facts.some(f => f.key === out.field)">
            <p>{{ describe(row.old.facts.find(f => f.key === out.field)) }} →
              {{ describe(row.next.facts.find(f => f.key === out.field)) }}</p>
          </template>
          <p v-for="item in row.edits.filter(e => e.field === out.field)" :key="item.field">
            {{ actionText[item.action] }}{{ item.lock ? '并锁定' : '' }} · {{ item.reason }}
            <small v-if="item.advice">{{ item.advice.evidence }}</small>
          </p>
        </template>
        <p v-else class="tn-amber">{{ out.detail }}</p>
      </div>
      <div v-if="row.old.score !== row.next.score" class="review-entry">
        <small v-for="fact in row.points" :key="fact.key">
          {{ fact.label }}贡献 · {{ fact.previous ?? '—' }} → {{ fact.next ?? '—' }}
        </small>
      </div>
      <p class="tn-amber" v-if="row.next.score == null">{{ row.next.missing }} · {{ row.next.recommendation }}</p>
    </article>
    <div class="review-entry">
      <h3>全区影响</h3>
      <p v-if="!before.local?.stats && !preview.result.local?.stats">候选新增 {{ ids(preview.added) }} · 移出 {{ ids(preview.removed) }}</p>
      <p>独立必查 {{ ids(preview.summary.must) }} · 待核实 {{ ids(preview.summary.pending) }}</p>
      <p v-if="!preview.route_changed" class="tn-muted">路线保持不变 · {{ before.best_path_length.toFixed(1) }} 格</p>
      <template v-else>
        <p class="tn-muted">原路线 · {{ before.best_path_length.toFixed(1) }} 格</p>
        <p>{{ route(before) }}</p>
        <p class="tn-mint">预览路线 · {{ preview.result.best_path_length.toFixed(1) }} 格</p>
        <p>{{ route(preview.result) }}</p>
      </template>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { TerrainResult } from '@/components/dashboard/terrainGrid'
import type { Preview } from './reviewTypes'
import LocalDiff from '../detail/LocalDiff.vue'
import { actionText, code, describe, ids, names, route, score } from './reviewFormat'

const props = defineProps<{ preview: Preview; before: TerrainResult }>()
const emit = defineEmits<{ locate: [cell: number] }>()
const outcome = { ready: '可采纳', failed: '失败', conflict: '冲突', skipped: '已跳过' }
const rows = computed(() => [...new Set(props.preview.outcomes.filter(item => item.field !== 'region' && item.field !== 'refinement').map(item => item.cell_id))].map(id => ({
  id, old: props.before.cells[id - 1]!, next: props.preview.result.cells[id - 1]!,
  points: props.preview.result.cells[id - 1]!.facts.flatMap((f, i) => {
    const previous = props.before.cells[id - 1]!.facts[i]?.points
    return previous == null && f.points == null ? [] : [{ key: f.key, label: f.label, previous, next: f.points }]
  }),
  items: props.preview.outcomes.filter(r => r.cell_id === id),
  edits: props.preview.edits.filter(r => r.cell_id === id),
})))
</script>
