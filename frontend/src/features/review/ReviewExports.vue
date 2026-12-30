<template>
  <button type="button" @click="download('heat')">复核热图</button>
  <button type="button" v-if="view.result.path_coords?.length" @click="download('path')">复核路线</button>
</template>

<script setup lang="ts">
import { surfaceImage } from '@/components/dashboard/terrainSurface'
import type { TerrainResult } from '@/components/dashboard/terrainGrid'
import type { ReviewView } from './reviewTypes'

const props = defineProps<{ view: ReviewView }>()

// Both transparent exports use the same pixel extent as the displayed surface.
function routeImage(result: TerrainResult, [width, height]: [number, number]) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')!
  const points = result.local?.route?.map(({ position: [r,c] }) => ({
    x: c * width / result.cols, y: r * height / result.rows,
  })) ?? (result.path_coords ?? []).map(([r, c]) => ({
    x: (c + .5) * width / result.cols, y: (r + .5) * height / result.rows,
  }))
  ctx.lineJoin = ctx.lineCap = 'round'
  const weight = Math.max(2, Math.min(width / result.cols, height / result.rows) / 20)
  ctx.beginPath()
  points.forEach(({ x, y }, i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))
  ctx.strokeStyle = '#06182e'
  ctx.lineWidth = weight * 1.75
  ctx.stroke()
  ctx.strokeStyle = '#66ffea'
  ctx.lineWidth = weight
  ctx.stroke()
  points.forEach(({ x, y }, i) => {
    ctx.beginPath()
    ctx.arc(x, y, weight * 1.35, 0, Math.PI * 2)
    ctx.fillStyle = i ? '#66ffea' : '#ffbd69'
    ctx.fill()
    ctx.lineWidth = weight / 2
    ctx.strokeStyle = '#06182e'
    ctx.stroke()
  })
  return canvas.toDataURL()
}
function download(layer: 'heat' | 'path') {
  const { result, branch_id, revision } = props.view
  const [w, h] = result.image_size
  const factor = Math.min(1, 1600 / Math.max(w, h))
  const size: [number, number] = [Math.max(1, Math.round(w * factor)), Math.max(1, Math.round(h * factor))]
  const link = document.createElement('a')
  link.href = layer === 'heat' ? surfaceImage(result.threat_matrix, 'continuous', 'classic', size, false, result.local) : routeImage(result, size)
  link.download = '复核-' + branch_id.slice(0, 6) + '-v' + revision + (layer === 'heat' ? '-热图.png' : '-路线.png')
  link.click()
}
</script>
