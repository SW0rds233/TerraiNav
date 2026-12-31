<template>
  <div ref="surface" class="detail-sketch" tabindex="0" role="application" :aria-label="tip"
    @pointerdown="begin" @pointermove="move" @pointerup="finish" @pointercancel="cancelStroke"
    @dblclick.prevent="completePolygon" @contextmenu.prevent="undo" @keydown.esc.prevent="cancel"
    @keydown.enter.prevent="completePolygon" @keydown.backspace.prevent="undo">
    <svg aria-hidden="true" width="100%" height="100%">
      <polygon v-if="vertices.length > 1" :points="vertices.map(p => p.join(',')).join(' ')" />
      <circle v-for="([x,y],i) in vertices" :key="i" :cx="x" :cy="y" :r="shape === 'freehand' ? 1 : 3" />
    </svg>
    <div class="tn-float sketch-bar" @pointerdown.stop @pointerup.stop @dblclick.stop>
      <span>{{ tip }}</span>
      <template v-if="shape === 'polygon'">
        <button :disabled="!vertices.length" @click="undo">撤回</button>
        <button class="tn-mint" :disabled="vertices.length < 3" @click="completePolygon">完成</button>
      </template>
      <button @click="cancel">取消</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type L from 'leaflet'
import type { Position } from '../../components/dashboard/inspectionPlan'
import type { Bounds } from '../../components/dashboard/facilities'
import type { Shape } from './localTypes'
import { geometry, rectangle, simplify } from './drawing'
import { localWorkspace } from './localContext'

const props = defineProps<{ map: L.Map; bounds: Bounds; shape: Shape }>()
const { region } = localWorkspace()
const surface = ref<HTMLElement>()
const vertices = ref<Position[]>([])
const tip = computed(() => ({ rectangle: '按住拖出矩形', freehand: '沿边界拖动，松开闭合', polygon: '点选顶点后完成' })[props.shape])
let start: Position | undefined, pointer: number | undefined
const point = (e: PointerEvent): Position => {
  const box = props.map.getContainer().getBoundingClientRect()
  return [e.clientX - box.left, e.clientY - box.top]
}
const geographic = (pixel: Position): Position => {
  const { lat, lng } = props.map.containerPointToLatLng(pixel)
  const b = props.bounds
  return [Math.max(b.south, Math.min(b.north, lat)), Math.max(b.west, Math.min(b.east, lng))]
}
const distance = (a: Position, b: Position) => Math.hypot(a[0]-b[0], a[1]-b[1])
function begin(e: PointerEvent) {
  if (e.button || !e.isPrimary) return
  const xy = point(e)
  if (props.shape === 'polygon') {
    if (vertices.value.length >= 3 && distance(xy, vertices.value[0]!) < 7) return completePolygon()
    if (vertices.value.length < 128 && (!vertices.value.length || distance(xy, vertices.value.at(-1)!) > 3)) {
      vertices.value.push(xy)
    }
    return
  }
  pointer = e.pointerId
  surface.value?.setPointerCapture(pointer)
  start = xy
  vertices.value = [xy]
}
function move(e: PointerEvent) {
  if (pointer !== e.pointerId || !start) return
  const xy = point(e)
  if (props.shape === 'rectangle') vertices.value = rectangle(start, xy)
  else if (vertices.value.length < 4096 && distance(xy, vertices.value.at(-1)!) > 2) vertices.value.push(xy)
}
function finish(e: PointerEvent) {
  if (pointer !== e.pointerId || !start) return
  move(e)
  pointer = undefined
  const points = props.shape === 'rectangle'
    ? rectangle(geographic(start), geographic(point(e)))
    : simplify(vertices.value, 2).map(geographic)
  if (points.length > 2 && distance(vertices.value[0]!, vertices.value.at(-1)!) < 1 && props.shape === 'freehand') points.pop()
  start = undefined
  if (points.length < 3) return cancelStroke()
  void region.match({ geometry: geometry(props.shape, points) })
}
function cancelStroke() { start = pointer = undefined; vertices.value = [] }
function undo() { if (props.shape === 'polygon') vertices.value.pop() }
function cancel() { region.reset() }
function completePolygon() {
  if (props.shape === 'polygon' && vertices.value.length >= 3) {
    void region.match({ geometry: geometry('polygon', vertices.value.map(geographic)) })
  }
}
onMounted(() => surface.value?.focus({ preventScroll: true }))
</script>
