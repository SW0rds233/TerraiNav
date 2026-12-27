<template>
  <header class="tn-section tn-stack">
    <div class="tn-line">
      <h2>格 {{ code(selected.id) }} · {{ selected.cover || '待核查' }}</h2>
      <span class="tn-muted">第 {{ selected.row + 1 }} 行 {{ selected.col + 1 }} 列</span>
    </div>
    <div class="tn-line tn-muted">
      <span><DeskIcon name="layers" />{{ result.rows }} 行 × {{ result.cols }} 列</span>
      <span>{{ selected.id === start ? '起点' : reason ? '候选巡查点' : '区域判读' }}</span>
    </div>
  </header>
  <div class="tn-scroll">
    <section class="tn-section tn-stack">
      <div class="tn-cell-summary">
        <div class="tn-crop" :style="cropStyle" role="img" aria-label="本格原始影像裁切" />
        <div>
          <small>待核查分</small>
          <div><b class="tn-score">{{ score(selected) }}</b><small v-if="!selected.missing"> / 100</small></div>
          <span :class="selected.missing ? 'tn-amber' : 'tn-mint'">
            {{ selected.missing || '判读有效' }}
          </span>
        </div>
      </div>
      <div class="tn-line"><strong>格心高程</strong><span>{{ selected.elevation_m == null ? '未取得' : selected.elevation_m.toFixed(1) + ' m' }}</span></div>
      <p v-if="reason" class="tn-muted">{{ reason }}</p>
      <p v-else class="tn-muted">{{ selected.missing ? '不参与插值、排名和路径选点。' : '分数用于安排核查顺序，放大只查看已有影像。' }}</p>
      <div class="tn-coords">{{ selected.center[0].toFixed(6) }}, {{ selected.center[1].toFixed(6) }}</div>
      <div class="tn-pair">
        <button class="tn-outline" @click="emit('focus', selected)"><DeskIcon name="search" />放大查看</button>
        <button class="tn-outline" @click="emit('home')"><DeskIcon name="area" />返回全局</button>
      </div>
    </section>
    <section>
      <div class="tn-line tn-section">
        <h3>分块清单 · {{ entries.length }}</h3>
        <button @click="onlyKeys = !onlyKeys">{{ onlyKeys ? '查看全部' : '只看候选点' }}</button>
      </div>
      <p class="tn-section tn-muted" v-if="!entries.length">本次没有可用的候选点。</p>
      <ul class="tn-list">
        <li v-for="cell in entries" :key="cell.id">
          <button :aria-pressed="cell.id === selected.id" @click="emit('select', cell)">
            <span class="tn-order">{{ code(cell.id) }}</span>
            <span class="tn-identity">
              <strong>{{ cell.cover || cell.missing || '未分类' }}</strong>
              <small>{{ cell.id === start ? '起点' : keys.has(cell.id) ? '候选巡查点' : '第 ' + (cell.row + 1) + ' 行 ' + (cell.col + 1) + ' 列' }}</small>
            </span>
            <strong :class="{ 'tn-amber': cell.missing }">{{ score(cell) }}</strong>
          </button>
        </li>
      </ul>
    </section>
  </div>
  <footer class="tn-section tn-stack">
    <p class="tn-muted">候选巡查点 {{ keys.size }} 处 · {{ saved }}</p>
    <button class="tn-primary" @click="emit('route')"><DeskIcon name="route" />查看路线与导出</button>
  </footer>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import DeskIcon from './DeskIcon.vue'
import type { TerrainCell, TerrainResult } from './terrainGrid'
import { service } from './terrainService'
const props = defineProps<{ result: TerrainResult; selected: TerrainCell; start: number; saved: string }>()
const emit = defineEmits<{ select: [cell: TerrainCell]; focus: [cell: TerrainCell]; home: []; route: [] }>()
const code = (id: number) => String(id).padStart(2, '0')
const score = (cell: TerrainCell) => cell.score?.toFixed(1).replace(/\.0$/, '') ?? '—'
const onlyKeys = ref(false)
const keys = computed(() => new Set(props.result.patrol_points.map(p => p.cell_id)))
const reason = computed(() => props.result.patrol_points.find(p => p.cell_id === props.selected.id)?.threat_reason)
const entries = computed(() => props.result.cells.filter(c => !onlyKeys.value || keys.value.has(c.id))
  .sort((a, b) => (b.score ?? -1) - (a.score ?? -1)))
const cropStyle = computed(() => {
  const { rows, cols, image_size: [w, h] } = props.result
  const { row, col } = props.selected
  return { backgroundImage: 'url("' + service + props.result.upload_url + '")',
    backgroundSize: cols * 100 + '% ' + rows * 100 + '%',
    backgroundPosition: col * 100 / Math.max(1, cols - 1) + '% ' + row * 100 / Math.max(1, rows - 1) + '%',
    aspectRatio: String(w * rows / (h * cols)) }
})
</script>
