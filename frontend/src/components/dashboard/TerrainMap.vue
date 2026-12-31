<template>
  <MapSelector ref="selector" :archive-only="archiveOnly" :tile-source="tileSource" :region="region" @update:bounds="emit('bounds', $event)" />
  <CandidateMap v-if="map && result && board.visible" :map="map" :result="result" />
  <LocalMap v-if="map && result" :map="map" :result="result" :grid="grid" :preview="!!before" :selecting="board.visible"
    @select="id => emit('select', cells[id-1]!)" />
  <div v-if="(compare || before) && heat" class="tn-divider" :style="{ left: split + '%' }">
    <span>{{ before ? '当前采用' : '底图' }}</span><span>{{ before ? '修改预览' : mode === 'quality' ? '不确定性' : '热图' }}</span>
    <input type="range" min="1" max="99" v-model.number="split" :aria-label="before ? '采用版与预览版分界线' : '底图与热图分界线'"
      :style="{ width: mapWidth + 'px', left: -split * mapWidth / 100 + 'px' }" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount, shallowRef, watchEffect } from 'vue'
import L from 'leaflet'
import CandidateMap from '@/features/handoff/CandidateMap.vue'
import { candidateBoard } from '@/features/handoff/candidateContext'
import LocalMap from '@/features/detail/LocalMap.vue'
import { localWorkspace } from '@/features/detail/localContext'
import MapSelector from './MapSelector.vue'
import { badge, extent, gridCell, routeLine } from './mapLayers'
import { qualityTypes, routeCells, type TerrainCell, type TerrainResult, type Viewport } from './terrainGrid'
import { qualityImage, surfaceImage, type Palette, type Surface } from './terrainSurface'
import type { Bounds } from './facilities'
import { changeLabel, comparisonClips } from '@/features/review/reviewMap'

const props = defineProps<{
  archiveOnly?: boolean
  tileSource: string
  region?: Bounds
  result: TerrainResult | null
  original: string
  before?: TerrainResult
  marked?: number[]
  must?: number[]
  cells: TerrainCell[]
  start: number
  selected?: number
  mode: Surface
  palette: Palette
  grid: boolean
  heat: boolean
  path: boolean
  opacity: number
  pathOpacity: number
  compare: boolean
  contour: { url: string; bounds: Bounds } | null
  contourOpacity: number
}>()
const emit = defineEmits<{ bounds: [value: Viewport]; select: [cell: TerrainCell] }>()
const local = localWorkspace()
const board = candidateBoard()
const selector = ref<InstanceType<typeof MapSelector> | null>(null)
const map = shallowRef<L.Map>()
const split = ref(50), mapWidth = ref(0)
function render(result: TerrainResult) {
  return props.mode === 'quality' ? qualityImage(result)
    : surfaceImage(result.threat_matrix, props.mode, props.palette, result.image_size, !!props.before || !!result.local?.stats, result.local)
}
const image = computed(() => props.result ? render(props.result) : '')
const beforeImage = computed(() => props.before ? render(props.before) : '')
const earlier = shallowRef<L.ImageOverlay>()
const overlay = shallowRef<L.ImageOverlay>()

function updateDivider() {
  const m = map.value, layer = overlay.value, b = props.result?.bounds
  if (!m || !b || !layer) return
  const el = layer.getElement()
  if (!el) return
  mapWidth.value = m.getSize().x
  const left = m.latLngToContainerPoint([b.north, b.west]).x
  const right = m.latLngToContainerPoint([b.north, b.east]).x
  const clips = comparisonClips(mapWidth.value, split.value, left, right)
  const old = earlier.value?.getElement()
  if (old) old.style.clipPath = clips.before
  el.style.clipPath = (props.compare || props.before) ? clips.after : ''
}
onMounted(() => {
  map.value = selector.value?.getMap()
  map.value?.on('move resize zoomend', updateDivider)
})
onBeforeUnmount(() => { map.value?.off('move resize zoomend', updateDivider) })

function fit(bounds: Bounds) { selector.value?.fit(bounds) }
function focus(cell: TerrainCell) {
  selector.value?.fit({ north: cell.nw[0], west: cell.nw[1], south: cell.se[0], east: cell.se[1] }, 42)
}
defineExpose({ fit, focus })

watchEffect(cleanup => {
  const m = map.value
  if (!m || !props.result || !props.original) return
  const layer = L.imageOverlay(props.original, extent(props.result.bounds)).addTo(m)
  cleanup(() => layer.remove())
})
watchEffect(cleanup => {
  const m = map.value
  if (!m || !props.contour) return
  const layer = L.imageOverlay(props.contour.url, extent(props.contour.bounds), {
    zIndex: 3, opacity: props.contourOpacity / 100,
  }).addTo(m)
  cleanup(() => layer.remove())
})
watchEffect(cleanup => {
  if (!map.value || !props.result || !props.heat) return
  const layer = L.imageOverlay(image.value, extent(props.result.bounds), { zIndex: 2 }).addTo(map.value)
  overlay.value = layer
  cleanup(() => { layer.remove(); overlay.value = undefined })
})
watchEffect(cleanup => {
  if (!map.value || !props.before || !props.heat) return
  const layer = L.imageOverlay(beforeImage.value, extent(props.before.bounds), { zIndex: 2 }).addTo(map.value)
  earlier.value = layer
  cleanup(() => { layer.remove(); earlier.value = undefined })
})
watchEffect(() => {
  earlier.value?.setOpacity(props.opacity / 100)
  overlay.value?.setOpacity(props.opacity / 100)
  updateDivider()
})

watchEffect(cleanup => {
  const m = map.value
  if (!m) return
  const group = L.layerGroup().addTo(m)
  cleanup(() => group.remove())
  const keys = new Set(props.result?.patrol_points.map(p => p.cell_id))
  const quality = props.heat && props.mode === 'quality'
  const masked = local.picking ? new Set(local.region.hit?.matches.map(m => m.cell_id)) : undefined
  for (const cell of props.cells) {
    if (masked?.has(cell.id) || (!local.picking && !local.sketch &&
        (props.result?.local?.layers[cell.id] || local.draft?.parent_id === cell.id))) continue
    const active = cell.id === props.selected
    const choose = () => emit('select', cell)
    const marked = props.marked?.includes(cell.id) ?? false
    const must = props.must?.includes(cell.id)
    const rect = gridCell(group, cell, props.grid, active, marked, choose, !quality && !props.before && !props.result?.local?.stats && !local.picking, !must)
    if (marked) rect.setStyle({ stroke: true, color: '#58e6d4', opacity: 1, weight: 3, fillOpacity: 0.18 })
    const title = document.createElement('span')
    const code = '格 ' + String(cell.id).padStart(2, '0')
    const observation = props.result?.cells[cell.id - 1]
    const prior = props.before?.cells[cell.id - 1]
    const change = prior ? changeLabel(prior.score, cell.score) : ''
    if (change || must) {
      const label = [must ? '必查' : '', change || (cell.score ?? cell.missing ?? '未评分')].filter(v => v !== '').join(' · ')
      title.textContent = code + ' · ' + label
      rect.bindTooltip(title, { sticky: true, direction: 'top' })
      badge(group, cell.center, label, must ? 'due' : 'active', choose)
      continue
    }
    if (quality && observation) {
      const label = qualityTypes[observation.quality].label
      title.textContent = code + ' · ' + label + ' · ' + observation.recommendation
      rect.bindTooltip(title, { sticky: true, direction: 'top' })
      if (active || (props.cells.length <= 60 && observation.quality !== 'complete')) {
        badge(group, cell.center, active ? code + '  |  ' + label : label, active ? 'active' : 'muted', choose)
      } else if (props.grid && props.cells.length <= 30) {
        badge(group, cell.center, String(cell.id), 'index')
      }
      continue
    }
    title.textContent = code + (cell.missing ? ' · ' + cell.missing :
      cell.score != null ? ' · ' + cell.score.toFixed(1) + ' 分' : ' · 设为起点')
    rect.bindTooltip(title, { sticky: true, direction: 'top' })
    if (cell.missing) {
      if (props.before) badge(group, cell.center, code + ' · 未评分', 'muted', choose)
      continue
    }
    if (!props.result) {
      if (props.start === cell.id) badge(group, cell.center, '起 ' + cell.id, 'origin', choose)
      else if (props.grid && props.cells.length <= 60) badge(group, cell.center, String(cell.id), 'index')
      continue
    }
    const score = cell.score?.toFixed(1).replace(/\.0$/, '') ?? '—'
    const start = props.start === cell.id
    if (active) badge(group, cell.center, code + '  |  ' + score, 'active', choose)
    else if (start) badge(group, cell.center, '起 ' + score, 'origin', choose)
    else if (keys.has(cell.id) || (props.mode === 'raw' && props.cells.length <= 100)) {
      badge(group, cell.center, score, keys.has(cell.id) ? 'hot' : 'index', choose)
    }
  }
})
watchEffect(cleanup => {
  if (!map.value || !props.result || !props.path || board.visible) return
  const group = L.layerGroup().addTo(map.value)
  const next = routeCells(props.result).map(c => c.center)
  if (props.before) {
    const old = routeCells(props.before).map(c => c.center)
    if (old.length !== next.length || old.some(([lat, lon], i) => lat !== next[i]![0] || lon !== next[i]![1])) {
      routeLine(group, old, '#ffbd69', true, props.pathOpacity / 100)
    }
  }
  routeLine(group, next, '#66ffea', false, props.pathOpacity / 100)
  cleanup(() => group.remove())
})
</script>
