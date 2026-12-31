<template>
  <article class="tn-section dispatch-row" :class="{ 'is-active': active }">
    <button class="dispatch-title" :aria-expanded="active" @click="emit('choose')">
      <strong>{{ title(item) }}</strong>
      <span :class="locked ? 'tn-amber' : choice?.ids.length ? 'tn-mint' : 'tn-muted'">{{ state }}</span>
    </button>
    <p class="dispatch-meta">
      <span v-if="item.rank">建议 #{{ item.rank }} · </span>
      {{ item.area_m2 ? Math.round(item.area_m2).toLocaleString() + ' m²' : score(item.score) }}
      · {{ item.origin }}{{ period ? ' · ' + period : '' }}
    </p>
    <template v-if="active">
      <p>{{ item.reason }}</p>
      <p v-if="choice?.reason" class="tn-amber">决定依据 · {{ choice.reason }}</p>
      <div class="dispatch-choices">
        <div v-for="f in options" :key="f.id" class="dispatch-facility">
          <label>
            <input type="checkbox" :checked="choice?.ids.includes(f.id) ?? false"
              :disabled="board.busy || choice?.must.includes(f.id)" @change="board.toggle(item,f.id)" />
            <span><strong>{{ f.name }}</strong><small>F-{{ f.id }} · 格 {{ code(f.cell_id) }}</small></span>
          </label>
          <button v-if="choice?.ids.includes(f.id)" :aria-pressed="choice.must.includes(f.id)"
            :disabled="board.busy" @click="lock(f.id)">{{ choice.must.includes(f.id) ? '解除必查' : '设为必查' }}</button>
        </div>
      </div>
      <small v-if="item.blocked.length" class="tn-amber">缺图待补 · {{ item.blocked.map(n => 'F-' + n).join('、') }}</small>
      <small v-if="!options.length" class="tn-muted">没有可选设施，保留事项。可在编排中登记设施，再回到这里刷新并关联。</small>
      <div v-if="item.kind !== 'manual'" class="dispatch-actions">
        <button v-if="choice && !locked" @click="board.disposition(item,'reset')">撤回选择</button>
        <button :disabled="board.busy || locked" @click="set('defer')">稍后处理</button>
        <button :disabled="board.busy || locked" @click="set('exclude')">排除</button>
        <button class="tn-mint" @click="emit('locate')">地图定位</button>
      </div>
    </template>
  </article>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { candidateBoard } from './candidateContext'
import { title, dates } from './format'
import { code, score } from '../review/reviewFormat'
import type { Suggestion, CandidateBoard } from './types'
const props = defineProps<{ item: Suggestion; active: boolean; registry: Map<number,CandidateBoard['facilities'][number]> }>()
const emit = defineEmits<{ choose: []; locate: [] }>()
const board = candidateBoard()
const options = computed(() => props.item.options.map(id => props.registry.get(id)!))
const choice = computed(() => board.selected.get(props.item.key))
const locked = computed(() => !!choice.value?.must.length)
const period = computed(() => dates(props.item))
const state = computed(() => {
  if (choice.value?.action === 'exclude') return '已排除'
  if (choice.value?.action === 'defer' || (!choice.value && props.item.kind === 'defer')) return '暂缓'
  if (choice.value?.ids.length) return '已选 ' + choice.value.ids.length + (locked.value ? ' · 必查 ' + choice.value.must.length : ' 处')
  return options.value.length ? options.value.length + ' 处可选' : props.item.blocked.length ? '待补图' : '待定位'
})
function lock(id: number) {
  const reason = choice.value?.must.includes(id) ? window.prompt('解除 F-' + id + ' 在本事项的必查要求，请填写理由。原始意见保留。') : ''
  if (reason != null) board.requireVisit(props.item, id, reason)
}
function set(state: 'exclude' | 'defer') {
  const note = window.prompt(state === 'exclude' ? '请填写排除理由。' : '请填写稍后处理的理由。')
  if (note !== null) board.disposition(props.item, state, note)
}
</script>
