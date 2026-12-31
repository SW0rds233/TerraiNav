<template>
  <header class="tn-section tn-stack dispatch-heading">
    <div class="tn-line">
      <h2>审阅候选</h2><button :disabled="board.busy" @click="emit('close')">返回依据</button>
    </div>
    <div class="tn-line">
      <small>{{ board.data ? version(board.data.source) : '地形分析' }}</small>
      <button :disabled="board.busy" @click="board.open(true)">刷新设施</button>
    </div>
    <div class="tn-segments" role="group" aria-label="筛选核查事项">
      <button v-for="f in filters" :key="f" :aria-pressed="filter === f" @click="filter = f">
        {{ f === '本格' ? '格 ' + code(cell) : f }}
      </button>
    </div>
  </header>
  <p v-if="board.error" role="alert" class="tn-error">{{ board.error }}</p>
  <div ref="scroll" class="tn-scroll">
    <p v-if="!board.data && board.busy" class="tn-section tn-muted" role="status">正在按坐标匹配设施…</p>
    <template v-else-if="board.data">
      <p class="tn-section tn-muted">
        {{ board.data.previous && !board.dirty ? '已载入本版带入记录。' : '' }}勾选设施确认到访。同一设施只走一次，事项分别保留。点地图可按格补选。
      </p>
      <p v-if="!rows.length" class="tn-section tn-muted">{{ empty }}</p>
      <AssignmentRow v-for="item in rows" :key="item.key" :item="item" :registry="registry"
        :active="board.focus === item.key" :data-active="board.focus === item.key"
        @choose="focus(item)" @locate="emit('locate',item.cells[0]!)" />
    </template>
  </div>
  <footer class="tn-section tn-stack dispatch-footer">
    <div class="tn-line">
      <strong>{{ summary.points.length }} 处设施 · 必查 {{ summary.must.length }}</strong>
      <button :disabled="board.busy || !board.history.length" @click="board.undo()">撤销上一步</button>
    </div>
    <small>待处理 {{ summary.pending }} 项，含待定位或补图 {{ summary.unlocated }} 项 · 已排除 {{ summary.excluded }}</small>
    <small v-if="unassigned" class="tn-amber">{{ unassigned }} 项必查尚未关联设施，将保留在清单中。</small>
    <button class="tn-primary" :disabled="board.busy || !canSend" @click="board.send()">
      {{ board.busy ? '核对中…' : summary.points.length ? '带入巡查编排' : '仅带入事项，暂不派点' }}
    </button>
    <small>沿用原图和网格，创建独立草稿。带入后原报告将保留。</small>
  </footer>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AssignmentRow from './AssignmentRow.vue'
import { code } from '../review/reviewFormat'
import { version } from './format'
import { candidateBoard } from './candidateContext'
import type { Suggestion } from './types'
import './handoff.css'

const props = defineProps<{ cell: number }>()
const emit = defineEmits<{ close: []; select: [id: number]; locate: [id: number] }>()
const board = candidateBoard()
const scroll = ref<HTMLElement>()
const summary = computed(() => board.summary)
const registry = computed(() => new Map(board.data?.facilities.map(f => [f.id,f])))
const filters = ['全部', '人工', '待处理', '本格'] as const
const filter = ref<typeof filters[number]>('全部')
const items = computed(() => board.data?.items ?? [])
const unassigned = computed(() => items.value.filter(i => i.kind === 'must' && !board.selected.has(i.key)).length)
const canSend = computed(() => items.value.some(i => i.kind !== 'manual' || board.selected.has(i.key)))
const rows = computed(() => items.value.filter(i => {
  if (filter.value === '本格') return i.cells.includes(props.cell)
  if (i.kind === 'manual') return filter.value === '全部' && board.selected.has(i.key)
  if (filter.value === '人工') return i.kind !== 'auto'
  if (filter.value === '待处理') return !board.selected.has(i.key) && i.kind !== 'defer'
  return true
}))
const empty = computed(() => filter.value === '本格' ? '本格暂无核查事项或已登记设施。可返回依据添加人工意见。' :
  filter.value === '全部' ? '暂无符合条件的候选。可点格子从设施库补选，或返回登记线索。' : '当前筛选下没有事项。')
function focus(item: Suggestion) {
  board.focus = item.key
  if (!item.cells.includes(props.cell)) emit('select',item.cells[0]!)
}
function pickCell(id: number) {
  filter.value = '本格'
  board.focus = items.value.find(i => i.cells.includes(id))?.key ?? ''
}
defineExpose({ pickCell })
watch(rows, next => {
  if (!next.some(i => i.key === board.focus)) board.focus = next[0]?.key ?? ''
})
watch(() => board.focus, () => {
  scroll.value?.querySelector('[data-active="true"]')?.scrollIntoView({ block:'nearest' })
}, { flush: 'post' })
</script>
