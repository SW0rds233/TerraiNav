<template>
  <MapSelector ref="selector" :archive-only="archiveOnly" :region="snapshot?.bounds" @update:bounds="emit('bounds', $event)" />
</template>

<script setup lang="ts">
import { ref, watchEffect, onMounted, onBeforeUnmount, shallowRef } from 'vue'
import L from 'leaflet'
import MapSelector from './MapSelector.vue'
import { badge, extent, gridCell, routeLine } from './mapLayers'
import { regionCells } from './terrainGrid'
import type { Bounds, Snapshot, LocatedFacility } from './facilities'
import { tag } from '@/features/planning/stops'
import type { Cell, Position } from './inspectionPlan'

const props = defineProps<{
  archiveOnly?: boolean
  snapshot: Snapshot | null
  viewport: Bounds | null
  rows: number
  cols: number
  grid: boolean
  imagery: boolean
  start: number | null
  active: number | null
  selectedCells: Set<number>
  dueCells: Set<number>
  facilities: LocatedFacility[]
  required: number[]
  selected: number[]
  due: number[]
  visits: number[]
  deferred: number[]
  legacy: boolean
  routes: { route: Position[]; color: string; review: boolean }[]
}>()
const emit = defineEmits<{
  bounds: [bounds: Bounds & { zoom: number }]
  cell: [cell: Cell, position: Position]
  facility: [entry: LocatedFacility]
}>()
const selector = ref<InstanceType<typeof MapSelector> | null>(null)
const map = shallowRef<L.Map>()
onMounted(() => { map.value = selector.value?.getMap() })
onBeforeUnmount(() => { map.value = undefined })

function fit(b: Bounds) { selector.value?.fit(b) }
function focus(position: Position) {
  // Keep the other stops in view when the chosen facility is already visible.
  map.value?.panInside(position, { padding: [48, 75], animate: false })
}
defineExpose({ fit, focus })

watchEffect(cleanup => {
  const m = map.value, snap = props.snapshot
  if (!m || !snap?.image || !props.imagery) return
  const image = L.imageOverlay(snap.image, extent(snap.bounds)).addTo(m)
  cleanup(() => image.remove())
})

watchEffect(cleanup => {
  const m = map.value
  if (!m) return
  const layer = L.layerGroup().addTo(m)
  cleanup(() => layer.remove())
  const snap = props.snapshot
  if (!snap) {
    if (props.grid && props.viewport) {
      for (const cell of regionCells(props.viewport, props.rows, props.cols)) {
        L.rectangle([cell.nw, cell.se], { color: '#ffffff', opacity: 0.42, weight: 1,
          fill: false, interactive: false }).addTo(layer)
        if (props.rows * props.cols <= 60) badge(layer, cell.center, String(cell.id), 'index')
      }
    }
    return
  }

  const drawStop = (id: number, position: Position, title: string, choose: () => void) => {
    const index = props.visits.indexOf(id)
    const later = props.deferred.includes(id)
    const selected = props.selected.includes(id)
    const style = later ? 'later' : index >= 0 ? 'visited' : props.due.includes(id) ? 'due' :
      selected ? 'selected' : 'available'
    const required = props.required.includes(id)
    if (required) title += ' · 必查'
    badge(layer, position, index >= 0 ? String(index + 1) : later ? '延' : selected ? '•' : '+',
      'stop ' + style + (id < 0 ? ' temporary' : '') + (required ? ' must-visit' : '') + (props.active === id ? ' active' : ''), choose, title)
  }
  for (const cell of snap.cells) {
    const select = (position: Position) => emit('cell', cell, position)
    gridCell(layer, cell, props.grid, props.legacy && props.active === cell.id,
      props.selectedCells.has(cell.id), select)
    if (cell.missing) continue
    if (props.start === cell.id) badge(layer, cell.center, '起', 'stop origin', () => select(cell.center))
    else if (props.legacy && props.selectedCells.has(cell.id)) {
      drawStop(cell.id, cell.center, '检查点 ' + cell.id, () => select(cell.center))
    } else if (props.grid && snap.cells.length <= 60) {
      badge(layer, cell.center, String(cell.id), props.dueCells.has(cell.id) ? 'index due' : 'index')
    }
  }
  for (const p of props.routes) routeLine(layer, p.route, p.color, true)
  for (const entry of props.facilities) {
    const f = entry.facility
    drawStop(f.id, [f.lat, f.lng], f.name + ' · ' + tag(f.id), () => emit('facility', entry))
  }
})
</script>

<style>
.tn-badge.stop.temporary span { border-radius: 5px; }
.tn-badge.stop.must-visit span { border-color: var(--amber); box-shadow: 0 0 0 2px #50320b; }
</style>
