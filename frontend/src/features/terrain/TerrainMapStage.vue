<template>
  <TerrainMap ref="map" :archive-only="archiveOnly" :tile-source="tileSource" :region="region" :cells="cells" :result="result"
    :original="original" :start="start" :selected="selected" :before="before"
    :marked="marked" :must="must"
    v-bind="layers" @bounds="emit('bounds', $event)" @select="emit('select', $event)" />
  <div class="tn-float tn-tools" v-if="result" role="group" aria-label="热图显示">
    <button v-for="view in modes" :key="view.id" :aria-pressed="layers.heat && layers.mode === view.id"
      @click="layers.mode = view.id; layers.heat = true">{{ view.label }}</button>
  </div>
  <div v-else class="tn-float tn-tools"><DeskIcon name="grid" />{{ rows }} 行 × {{ cols }} 列</div>
  <div class="tn-map-actions">
    <button class="tn-float" v-if="result && !before" :aria-pressed="layers.compare" @click="layers.compare = !layers.compare; layers.heat = true">
      <DeskIcon name="split" />底图对照
    </button>
    <LayerPicker>
      <label><input type="checkbox" v-model="layers.grid" />分块网格</label>
      <template v-if="result">
        <label><input type="checkbox" :disabled="!!before" v-model="layers.heat" />{{ layers.mode === 'quality' ? '不确定性' : '态势热图' }}</label>
        <label v-if="layers.heat">不透明度 {{ layers.opacity }}%
          <input aria-label="热图不透明度" v-model.number="layers.opacity" type="range" min="0" max="100" />
        </label>
        <label v-if="layers.mode !== 'quality'">色带<select v-model="layers.palette"><option value="field">蓝绿黄红</option><option value="classic">经典绿黄红</option></select></label>
        <label><input type="checkbox" v-model="layers.path" :disabled="!result.path_coords?.length && !before?.path_coords?.length" />规划路线</label>
        <label v-if="layers.path">路线不透明度 {{ layers.pathOpacity }}%<input type="range" min="0" max="100" v-model.number="layers.pathOpacity" /></label>
      </template>
      <button class="tn-outline" :disabled="contourBusy || !bounds" @click="toggleContour">{{ contourBusy ? '正在取高程…' : layers.contour ? '隐藏等高线' : '叠加地形等高线' }}</button>
      <label v-if="layers.contour">等高线不透明度 {{ layers.contourOpacity }}%<input type="range" min="0" max="100" v-model.number="layers.contourOpacity" /></label>
    </LayerPicker>
  </div>
  <div class="tn-float tn-legend quality-legend" v-if="result && layers.heat && layers.mode === 'quality'">
    <strong>判读状态</strong>
    <span v-for="q in qualityTypes" :key="q.label"><i :style="{ backgroundColor: q.color }" />{{ q.label }}</span>
  </div>
  <div class="tn-float tn-legend" v-else-if="result && layers.heat">
    <div><strong>待核查分</strong><small>{{ layers.mode === 'raw' ? '原始分值' : layers.mode === 'lines' ? '每 10 分一线' : '趋势示意' }}</small></div>
    <div><div class="tn-band" :style="{ background: 'linear-gradient(90deg,' + bands[layers.palette].join(',') + ')' }"></div>
      <div class="tn-ticks"><span v-for="v in [0,20,40,60,80,100]" :key="v">{{ v }}</span></div>
    </div>
    <span><i class="tn-hatch"></i>无分</span>
    <small v-if="before">数值为采用版 → 预览版<span v-if="layers.path"> · 虚线原路线，实线预览路线</span></small>
  </div>
  <div v-else class="tn-float tn-legend">
    <DeskIcon name="pin" />{{ region ? '固定选区 · 起点格 ' + start : '拖动地图选区，点击格子设置起点' }}
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import DeskIcon from '@/components/dashboard/DeskIcon.vue'
import LayerPicker from '@/components/dashboard/LayerPicker.vue'
import TerrainMap from '@/components/dashboard/TerrainMap.vue'
import type { Bounds } from '@/components/dashboard/facilities'
import { qualityTypes, type TerrainCell, type TerrainResult, type Viewport } from '@/components/dashboard/terrainGrid'
import { bands } from '@/components/dashboard/terrainSurface'
import { loadContour } from '@/components/dashboard/terrainService'
import { failure } from '@/shared/http/client'
import { useTerrainLayers } from './useTerrainLayers'

const props = defineProps<{
  original: string
  before?: TerrainResult
  marked?: number[]
  must?: number[]
  archiveOnly?: boolean
  tileSource: string
  region?: Bounds
  bounds: Viewport | null
  cells: TerrainCell[]
  rows: number
  cols: number
  result: TerrainResult | null
  start: number
  selected?: number
}>()
const emit = defineEmits<{
  bounds: [value: Viewport]
  select: [cell: TerrainCell]
  error: [message: string]
}>()
const map = ref<InstanceType<typeof TerrainMap> | null>(null)
const { layers, contourBusy, toggleContour: toggle } = useTerrainLayers(() => props.before ?? props.result, loadContour)
let display: { heat: boolean; compare: boolean } | undefined
watch(() => props.before, before => {
  if (before) {
    display = { heat: layers.heat, compare: layers.compare }
    layers.heat = true
    layers.compare = false
    if (!before.path_coords?.length && props.result?.path_coords?.length) layers.path = true
  } else if (display) {
    Object.assign(layers, display)
    if (!props.result?.path_coords?.length) layers.path = false
    display = undefined
  }
})
const modes = [
  { id: 'continuous', label: '连续热图' }, { id: 'raw', label: '原始分块' },
  { id: 'lines', label: '等值线' }, { id: 'quality', label: '不确定性' },
] as const

async function toggleContour() {
  if (!props.bounds) return
  if (!layers.contour) emit('error', '')
  try { await toggle(props.bounds) }
  catch (error) { emit('error', failure(error)) }
}

defineExpose({
  fit: (bounds: Bounds) => map.value?.fit(bounds),
  focus: (cell: TerrainCell) => map.value?.focus(cell),
  showRoute: () => { layers.path = !!props.result?.path_coords?.length },
})
</script>

<style scoped>
.quality-legend span { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.quality-legend i { width: 10px; height: 10px; border-radius: 2px; }
@media (max-width: 1170px) and (min-width: 986px) {
  .tn-tools { left: 50%; }
  .tn-tools button { padding-inline: 6px; }
}
@media (max-width: 580px) {
  .tn-tools button { padding-inline: 5px; }
}
</style>
