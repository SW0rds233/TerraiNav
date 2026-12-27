<template>
  <MapSelector ref="selector" :grid-rows="0" :grid-cols="0" :editable="false"
    @update:bounds="emit('bounds', $event)" />
</template>

<script setup lang="ts">
import { ref, watch, onBeforeUnmount } from 'vue'
import L from 'leaflet'
import MapSelector from './MapSelector.vue'
import type { Bounds, Snapshot, LocatedFacility } from './facilities'
import type { Cell, Position } from './inspectionPlan'

const props = defineProps<{
  snapshot: Snapshot | null
  start: number | null
  selectedCells: Set<number>
  dueCells: Set<number>
  facilities: LocatedFacility[]
  selected: number[]
  due: number[]
  routes: { route: Position[]; color: string; review: boolean }[]
}>()
const emit = defineEmits<{
  bounds: [bounds: Bounds & {zoom:number}]
  cell: [cell: Cell, position: Position]
  facility: [entry: LocatedFacility]
}>()
const selector = ref<InstanceType<typeof MapSelector> | null>(null)
let image: L.ImageOverlay | undefined
let overlay: L.LayerGroup | undefined

function fit(b: Bounds) {
  selector.value?.getMap()?.fitBounds([[b.south, b.west], [b.north, b.east]], { animate: false })
}
defineExpose({ fit })

watch(() => props.snapshot, snap => {
  const map = selector.value?.getMap()
  image?.remove()
  if (!map || !snap) return
  const b = snap.bounds
  image = L.imageOverlay(snap.image, [[b.south, b.west], [b.north, b.east]]).addTo(map)
})
watch(() => [props.snapshot, props.start, props.selectedCells, props.dueCells, props.facilities,
  props.selected.slice(), props.due.slice(), props.routes], () => {
  const map = selector.value?.getMap()
  overlay?.remove()
  if (!map || !props.snapshot) return
  overlay = L.layerGroup().addTo(map)
  for (const cell of props.snapshot.cells) {
    const selected = props.selectedCells.has(cell.id)
    const rect = L.rectangle([cell.nw, cell.se], { color: cell.missing ? '#525252' : '#1e6294',
      weight: 1, fillOpacity: cell.missing ? 0.85 : selected ? 0.35 : 0.04 }).addTo(overlay)
    const label = props.start === cell.id ? '起点 ' : props.dueCells.has(cell.id) ? '复查 ' : selected ? '巡查 ' : ''
    rect.bindTooltip(label + cell.id + (cell.missing ? ' 缺失' : ''), { permanent: true, direction: 'center' })
    rect.on('click', (event: L.LeafletMouseEvent) => emit('cell', cell, [event.latlng.lat, event.latlng.lng]))
  }
  for (const p of props.routes) {
    L.polyline(p.route, { color: p.color, weight: p.review ? 3 : 5,
      dashArray: p.review ? '7 6' : undefined, interactive: false }).addTo(overlay)
  }
  for (const entry of props.facilities) {
    const f = entry.facility
    const selected = props.selected.includes(f.id)
    const dot = L.circleMarker([f.lat, f.lng], { radius: selected ? 7 : 5,
      color: '#fff', weight: 2, fillOpacity: 1, bubblingMouseEvents: false,
      fillColor: props.due.includes(f.id) ? '#a74800' : selected ? '#075e99' : '#34685b',
    }).addTo(overlay)
    const text = document.createElement('span')
    text.textContent = f.name + ' · F-' + f.id
    dot.bindTooltip(text)
    dot.on('click', () => emit('facility', entry))
  }
})
onBeforeUnmount(() => { overlay?.remove(); image?.remove() })
</script>
