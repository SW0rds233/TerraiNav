<template>
  <div v-if="region" class="detail-metric">
    <strong>{{ removed ? '移除区域' : categories[region.category] }} · {{ area(region.area_m2) }}</strong>
    <p>{{ region.reason }}</p>
    <small>覆盖格 {{ ids(region.matches.map(m => m.cell_id)) }} · 已排除 {{ ids(region.excluded) }}</small>
    <small>作用范围限于保留的地理交集。判读分和自动候选保持不变。</small>
  </div>
  <div v-if="affected.length" class="detail-metric">
    <strong>采用层级变化 · {{ before.local?.stats?.leaves ?? before.cells.length }} → {{ after.local?.stats?.leaves ?? after.cells.length }} 格</strong>
    <p v-for="id in affected" :key="id">格 {{ code(id) }} · {{ label(before,id) }} → {{ label(after,id) }}</p>
    <p v-if="after.local?.stats">已评分 {{ after.local.stats.scored }} 格 · 有分面积 {{ coverage(after.local.stats.coverage) }}</p>
    <small>子格取代父格参与统计。用有效面积均分筛选，每个父格至多保留一个实际子格点，最高分达到 70 时补入。</small>
  </div>
  <div v-if="(before.local?.stats || after.local?.stats) && (affected.length || added.length || removedPoints.length)" class="review-entry">
    <p>新增点 {{ added.join('、') || '无' }}</p>
    <p>移出点 {{ removedPoints.join('、') || '无' }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { TerrainResult } from '../../components/dashboard/terrainGrid'
import type { Preview } from '../review/reviewTypes'
import { code, ids } from '../review/reviewFormat'
import { area, categories, coverage } from './drawing'
const props = defineProps<{ before: TerrainResult; preview: Preview }>()
const after = computed(() => props.preview.result)
const oldAreas = computed(() => props.before.local?.regions ?? [])
const newAreas = computed(() => after.value.local?.regions ?? [])
const removed = computed(() => oldAreas.value.find(a => !newAreas.value.some(b => a.id === b.id)))
const region = computed(() => removed.value ?? newAreas.value.find(a => !oldAreas.value.some(b => a.id === b.id)))
const affected = computed(() => props.before.cells.map(c => c.id)
  .filter(id => props.before.local?.layers[id]?.id !== after.value.local?.layers[id]?.id))
function label(data: TerrainResult, id: number) {
  const layer = data.local?.layers[id]
  return layer ? layer.size + '×' + layer.size + ' 子格' : '父格'
}
const paths = (data: TerrainResult) => data.patrol_points.map(p => p.path ?? code(p.cell_id))
const added = computed(() => paths(after.value).filter(p => !paths(props.before).includes(p)))
const removedPoints = computed(() => paths(props.before).filter(p => !paths(after.value).includes(p)))
</script>
