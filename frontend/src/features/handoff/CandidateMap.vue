<script setup lang="ts">
import { watchEffect } from 'vue'
import L from 'leaflet'
import { badge } from '../../components/dashboard/mapLayers'
import { candidateBoard } from './candidateContext'
import type { TerrainResult } from '../../components/dashboard/terrainGrid'

const props = defineProps<{ map: L.Map; result: TerrainResult }>()
const board = candidateBoard()
watchEffect(cleanup => {
  const group = L.layerGroup().addTo(props.map)
  cleanup(() => group.remove())
  const item = board.active
  if (!item || !board.data) return
  const shape = { color: '#b1fbf1', fillColor: '#52e4cf', weight: 2, fillOpacity: .10, interactive: false }
  const area = props.result.local?.regions.find(r => 'region:' + r.id === item.key)
  if (area) {
    for (const match of area.matches) for (const part of match.parts) L.polygon(part, shape).addTo(group)
  } else {
    const cell = props.result.cells[item.cells[0]!-1]!
    const patch = props.result.local?.layers[cell.id]?.children.find(c => c.path === item.path)
    const box = patch ?? cell
    L.rectangle([box.nw,box.se], shape).addTo(group)
  }
  const ids = new Set(board.summary.points), must = new Set(board.summary.must)
  for (const f of board.data.facilities) {
    const selectable = item.options.includes(f.id)
    if (!selectable && !ids.has(f.id)) continue
    const position: [number,number] = [f.lat,f.lng]
    const locked = must.has(f.id)
    const own = board.selected.get(item.key)?.ids.includes(f.id)
    const style = locked ? 'required' : ids.has(f.id) ? 'confirmed' : 'offered'
    const choose = selectable && !board.busy ? () => board.toggle(item, f.id) : undefined
    const label = (locked ? '必 ' : own ? '✓ ' : selectable ? '+ ' : '') + 'F-' + f.id
    badge(group,position,label,'assignment ' + style,choose,f.name + ' · ' + (own ? '本项已选' : selectable ? '本项可选' : '其他事项'))
  }
})
</script>

<template><span hidden /></template>
