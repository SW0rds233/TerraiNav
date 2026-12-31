<template>
  <RegionSketch v-if="local.sketch" :key="local.sketch" :shape="local.sketch" :map="map" :bounds="result.bounds" />
  <div v-else-if="local.picking" class="tn-float region-hint">
    点格增减 · 保留 {{ local.region.kept.length }}/{{ local.region.hit?.matches.length }} 格
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watchEffect } from 'vue'
import L from 'leaflet'
import type { TerrainResult } from '../../components/dashboard/terrainGrid'
import { badge } from '../../components/dashboard/mapLayers'
import { coverage } from './drawing'
import { localWorkspace } from './localContext'
import RegionSketch from './RegionSketch.vue'

const props = defineProps<{ map: L.Map; result: TerrainResult; grid: boolean; preview: boolean; selecting: boolean }>()
const emit = defineEmits<{ select: [id: number] }>()
const local = localWorkspace()
const zoom = ref(props.map.getZoom())
const update = () => { zoom.value = props.map.getZoom() }
props.map.on('zoomend', update)
onBeforeUnmount(() => { props.map.off('zoomend', update) })

watchEffect(cleanup => {
  if (props.preview || !local.photo || local.study?.mode !== 'higher' || !local.active) return
  const cell = props.result.cells[local.study.parent_id-1]!
  const raster = L.imageOverlay(local.photo, [cell.nw, cell.se], { zIndex: 1 }).addTo(props.map)
  cleanup(() => raster.remove())
})

watchEffect(cleanup => {
  const group = L.layerGroup().addTo(props.map)
  cleanup(() => group.remove())
  const hit = local.picking ? local.region.hit : undefined
  for (const region of props.result.local?.regions ?? []) {
    const color = region.category === 'must' ? '#ffbd69' : '#5be1ff'
    for (const m of region.matches) {
      for (const part of m.parts) L.polygon(part, {
        color, weight: 1.5, fillOpacity: hit ? .04 : .16, interactive: false,
      }).addTo(group)
    }
    // The original outline remains visible, but excluded areas receive no fill.
    L.polygon(region.geometry.vertices, { color, fill: false, weight: 1.5, interactive: false, dashArray: '4 5' }).addTo(group)
  }
  if (!hit) return
  L.polygon(hit.geometry.vertices, { color: '#f8fcff', weight: 2, dashArray: '5 5', fill: false, interactive: false }).addTo(group)
  for (const item of hit.matches) {
    const omit = local.region.excluded.includes(item.cell_id)
    const cell = props.result.cells[item.cell_id-1]!
    const color = omit ? '#9badc5' : '#60f1d5'
    const toggle = () => local.region.toggle(item.cell_id)
    L.rectangle([cell.nw, cell.se], { color, weight: 2, dashArray: omit ? '6 6' : undefined,
      fillOpacity: .04, bubblingMouseEvents: false }).on('click', toggle).addTo(group)
    for (const part of item.parts) L.polygon(part, { color, weight: 1, fillOpacity: omit ? .02 : .36,
      interactive: false }).addTo(group)
    badge(group, cell.center, omit ? '已排除' : coverage(item.fraction), omit ? 'muted' : 'active', toggle)
  }
})

watchEffect(cleanup => {
  const group = L.layerGroup().addTo(props.map)
  cleanup(() => group.remove())
  if (local.picking || local.sketch) return
  const studies = { ...props.result.local?.layers }
  if (local.draft) studies[local.draft.parent_id] = local.draft
  for (const layer of Object.values(studies)) {
    const parent = props.result.cells[layer.parent_id-1]!
    const width = props.map.project(parent.se, zoom.value).x - props.map.project(parent.nw, zoom.value).x
    const draft = layer.id === local.draft?.id
    const tone = draft ? '#ffc374' : '#75ebdc'
    for (const child of layer.children) {
      const selected = local.active && local.parent === parent.id && local.child === child.id
      const choose = () => {
        if (props.selecting || !local.mapSelect(parent.id, child.id)) emit('select', parent.id)
      }
      const score = child.score == null ? (child.facts ? '—' : '…') : String(child.score)
      const candidate = props.result.patrol_points.some(p => p.path === child.path)
      const label = document.createElement('span')
      label.textContent = child.path + ' · ' + (child.missing || score + (child.score != null ? ' 分' : ''))
      L.rectangle([child.nw, child.se], {
        weight: selected ? 2.6 : 1, stroke: props.grid || selected || draft, opacity: selected ? 1 : .75,
        color: selected ? '#fff' : tone, dashArray: draft ? '4 4' : undefined,
        fill: true, fillOpacity: selected ? .17 : 0, bubblingMouseEvents: false,
      }).bindTooltip(label, { sticky: true }).on('click', choose).addTo(group)
      if (width / layer.size >= 43 || selected) {
        badge(group, child.center, score, selected ? 'active' : draft ? 'due' : candidate ? 'hot' : 'index', choose)
      }
    }
    if (width / layer.size < 43) {
      const choose = () => { if (props.selecting || !local.mapSelect(parent.id, 1)) emit('select', parent.id) }
      badge(group, parent.center, String(parent.id).padStart(2,'0') + ' · ' + layer.size + '×' + layer.size,
        draft ? 'due' : 'detail', choose)
    }
  }
})
</script>
