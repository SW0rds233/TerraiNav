<template>
  <div ref="container" class="tn-leaflet"></div>
  <form v-if="!archiveOnly" class="tn-float tn-search" role="search" @submit.prevent="doSearch">
    <button aria-label="搜索位置"><DeskIcon name="pin" /></button>
    <input v-model="searchText" placeholder="地名或纬度,经度" aria-label="定位到地名或纬度,经度" />
  </form>
  <div class="tn-float tn-zoom">
    <button aria-label="放大地图" @click="zoom(1)"><DeskIcon name="plus" /></button>
    <button aria-label="回到选区" title="回到选区" @click="home"><DeskIcon name="focus" /></button>
    <button aria-label="缩小地图" @click="zoom(-1)">−</button>
  </div>
  <div class="tn-north" aria-hidden="true">N<svg viewBox="0 0 22 24"><path d="M11 0 21 23 11 18 1 23z" fill="white"/><path d="M11 0 21 23 11 18z" fill="#88adc4"/></svg></div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, onActivated, ref, watch } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import DeskIcon from './DeskIcon.vue'
import type { Bounds } from './facilities'
import { extent } from './mapLayers'

const props = withDefaults(defineProps<{ tileSource?: string; region?: Bounds; archiveOnly?: boolean }>(), { tileSource: 'esri' })
const emit = defineEmits<{ 'update:bounds': [bounds: Bounds & {zoom: number}] }>()
const container = ref<HTMLDivElement | null>(null)
const initial: L.LatLngTuple = [30.273, 120.132]
let mapInstance: L.Map | undefined
let tileLayer: L.TileLayer | undefined
let observer: ResizeObserver | undefined

const searchText = ref('')

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000'

// ========== 搜索定位 ==========
async function doSearch() {
  const q = searchText.value.trim()
  if (!q || !mapInstance) return

  // 尝试解析为经纬度 (例如: 39.9,116.4 或 39.9 116.4)
  const coordMatch = q.match(/^(-?\d+\.?\d*)\s*[,，\s]\s*(-?\d+\.?\d*)$/)
  if (coordMatch) {
    const lat = parseFloat(coordMatch[1]!)
    const lon = parseFloat(coordMatch[2]!)
    if (lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180) {
      mapInstance.setView([lat, lon], 14)
      return
    }
  }

  // 通过后端代理地理编码
  try {
    const resp = await fetch(`${API_BASE_URL}/api/geocode?q=${encodeURIComponent(q)}`)
    const json = await resp.json() as { success: boolean; results?: Array<{ lat: number; lon: number; display_name: string }>; error?: string }
    if (json.success && json.results && json.results.length > 0) {
      const r = json.results[0]!
      mapInstance?.setView([r.lat, r.lon], 14)
      searchText.value = r.display_name.split(',')[0] ?? q
    } else {
      const hint = json.error || '搜索失败'
      const msg = hint.includes('经纬度') ? hint : `${hint}。请尝试直接输入经纬度，如 39.9,116.4`
      alert(msg)
    }
  } catch {
    alert('搜索失败，请检查网络后重试。\n或直接输入经纬度，如 39.9,116.4')
  }
}

// ========== 瓦片图层切换 ==========
function getTileUrl(source: string): string {
  if (source === 'demcontour') {
    return `${API_BASE_URL}/api/tile/demcontour/{z}/{x}/{y}.png`
  }
  return 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
}

function swapTileLayer(source: string) {
  if (!mapInstance) return
  if (tileLayer) mapInstance.removeLayer(tileLayer)
  if (props.archiveOnly) return
  tileLayer = L.tileLayer(getTileUrl(source), {
    attribution: source === 'demcontour'
      ? '© Open-Meteo DEM | TerraiNav'
      : '© Esri, Maxar, Earthstar Geographics',
    maxZoom: 22, maxNativeZoom: 19, noWrap: true,
  }).addTo(mapInstance)
}

function emitBounds() {
  if (!mapInstance || !container.value?.clientWidth || !container.value.clientHeight) return
  const b = mapInstance.getBounds()
  emit('update:bounds', {
    north: b.getNorth(), south: b.getSouth(), west: b.getWest(), east: b.getEast(),
    zoom: Math.min(19, Math.round(mapInstance.getZoom())),
  })
}

function fit(b: Bounds, padding = 64) {
  if (!mapInstance) return
  const { x, y } = mapInstance.getSize()
  if (!x || !y) return
  // Leave room for the toolbar and legend without losing a full zoom level.
  mapInstance.fitBounds(extent(b), {
    padding: [Math.min(32, x / 10), Math.min(padding, y / 5)], animate: false, maxZoom: 22,
  })
}
function home() {
  if (props.region) fit(props.region)
  else mapInstance?.setView(initial, 16)
}
function zoom(delta: number) { mapInstance?.zoomIn(delta) }
function resize() {
  if (!container.value?.clientWidth || !container.value.clientHeight) return
  mapInstance?.invalidateSize({ pan: true, animate: false })
  emitBounds()
}
onMounted(() => {
  mapInstance = L.map(container.value!, {
    zoomControl: false, zoomSnap: 0.25, minZoom: 2, maxZoom: 22,
    maxBounds: [[-85.0511,-180], [85.0511,180]], maxBoundsViscosity: 1,
  }).setView(initial, 16)
  mapInstance.attributionControl.setPrefix(false)
  L.control.scale({ imperial: false, position: 'bottomright' }).addTo(mapInstance)
  swapTileLayer(props.tileSource)
  mapInstance.on('moveend', emitBounds)
  observer = new ResizeObserver(resize)
  observer.observe(container.value!)
  emitBounds()
})
onActivated(resize)
watch(() => [props.tileSource, props.archiveOnly], () => swapTileLayer(props.tileSource))
onBeforeUnmount(() => {
  observer?.disconnect()
  mapInstance?.remove()
  mapInstance = undefined
})
defineExpose({ getMap: () => mapInstance, fit })
</script>
