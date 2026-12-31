<template>
  <article class="tn-stack" v-if="layer">
    <div class="tn-line">
      <strong>{{ local.draft ? '临时子格' : '当前采用' }} · {{ known }}/{{ layer.children.length }} 已评分</strong>
      <button @click="local.focus(layer.parent_id)">放大</button>
    </div>
    <div class="child-tiles" :style="{ gridTemplateColumns: 'repeat(' + layer.size + ',1fr)', aspectRatio: layer.image_size.join('/') }"
      aria-label="子格与原图">
      <button v-for="c in layer.children" :key="c.path" :aria-pressed="local.child === c.id"
        :class="{ 'child-missing': c.score == null }" :style="crop(c)" :aria-label="c.path + ' ' + state(c)"
        @click="local.child = c.id"><span>{{ state(c) }}</span></button>
    </div>
    <small v-if="local.photoError" class="tn-amber">{{ local.photoError }}</small>
    <div v-if="selected" class="review-entry">
      <div class="tn-line"><strong>{{ selected.path }} · {{ state(selected) }}</strong><span>{{ area(selected.area_m2) }}</span></div>
      <small>像素窗 {{ selected.pixel_window.join(' / ') }}</small>
      <small>{{ selected.center.map(v => v.toFixed(6)).join(', ') }} · {{ selected.image_digest?.slice(0, 12) || '无影像指纹' }}</small>
      <p v-if="selected.recommendation" :class="{ 'tn-amber': selected.score == null }">{{ selected.recommendation }}</p>
      <details v-for="f in selected.facts" :key="f.key">
        <summary>{{ f.label }} · {{ describe(f) }}</summary>
        <p>{{ f.source }} · {{ f.reason || f.evidence }}</p>
      </details>
      <div v-for="m in notes" :key="m.region.id" class="detail-metric">
        <small>{{ categories[m.region.category] }} · 覆盖本格 {{ coverage(m.fraction) }}</small>
        <p>{{ m.region.reason }}</p>
        <small>{{ m.region.origin }} · {{ m.region.valid_from || '未指定' }} 至 {{ m.region.valid_to || '未指定' }}</small>
      </div>
    </div>
    <small v-else>选择小格查看影像位置、分项依据和相交标注。横线代表未评分。</small>
    <details>
      <summary>来源与版本 · {{ layer.mode === 'higher' ? '提高一级' : '原始采样' }} · z{{ layer.zoom }}</summary>
      <p>{{ layer.source }} · {{ layer.image_size.join(' × ') }} px</p>
      <p>基于副本 v{{ layer.base_revision }} · {{ layer.rule_version }} · {{ layer.model || '仅高程' }}</p>
      <p>获取 {{ layer.captured_at ? new Date(layer.captured_at).toLocaleString() : '未知' }} · 影像日期 {{ layer.imagery_date || '未知' }}</p>
      <p>精查目的 · {{ layer.reason }}</p>
    </details>
  </article>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { describe } from '../review/reviewFormat'
import { area, categories, coverage } from './drawing'
import { localWorkspace } from './localContext'
import type { Patch } from './localTypes'

const local = localWorkspace()
const layer = computed(() => local.study)
const selected = computed(() => local.selected)
const known = computed(() => layer.value?.children.filter(c => c.score != null).length ?? 0)
const state = (c: Patch) => c.score != null ? String(c.score) : c.status === 'failed' ? '失败' : c.facts ? '—' : '…'
const notes = computed(() => (selected.value?.annotations ?? []).flatMap(m => {
  const region = local.data?.regions.find(r => r.id === m.region_id)
  return region ? [{ region, fraction: m.fraction }] : []
}))
function crop(cell: Patch) {
  if (!local.photo || !layer.value) return {}
  const [w,h] = layer.value.image_size
  const [x,y,xx,yy] = cell.pixel_window
  return { backgroundImage: 'url("' + local.photo + '")', backgroundSize: w*100/(xx-x) + '% ' + h*100/(yy-y) + '%',
    backgroundPosition: x*100/(w-xx+x) + '% ' + y*100/(h-yy+y) + '%' }
}
</script>
