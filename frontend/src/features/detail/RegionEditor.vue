<template>
  <div class="tn-stack">
    <template v-if="review.editable">
      <div class="tn-line">
        <strong>圈选地理范围</strong>
        <button v-if="region.hit || region.drawing" @click="region.reset()">清空选择</button>
      </div>
      <div class="tn-segments detail-shapes" role="group" aria-label="选择圈选方式">
        <button v-for="tool in tools" :key="tool.key" :aria-pressed="region.drawing === tool.key"
          :disabled="region.loading" @click="region.draw(tool.key)">{{ tool.name }}</button>
      </div>
      <small>按实际覆盖面积记录意见。未覆盖的部分保留原判，区域必查不改分。</small>
      <p v-if="region.loading" role="status">正在匹配地理边界…</p>
      <p v-if="region.error" class="tn-amber" role="alert">{{ region.error }}</p>
      <form v-if="hit" class="tn-stack" @submit.prevent="submit">
        <div class="detail-metric">
          <div class="tn-line"><strong>{{ area(region.keptArea) }}</strong><span>保留 {{ region.kept.length }}/{{ hit.matches.length }} 格</span></div>
          <small v-if="hit.previous_grid">原 {{ hit.previous_grid.join('×') }} · 格 {{ ids(hit.previous_cells ?? []) }}
            · {{ area(hit.previous_area_m2!) }} → 当前 {{ hit.grid.join('×') }}</small>
          <small v-else>格内覆盖率 · 点地图或下方格号排除，边缘小于 5% 单独标出</small>
        </div>
        <div class="detail-hits">
          <button type="button" v-for="item in hit.matches" :key="item.cell_id"
            :aria-pressed="!region.excluded.includes(item.cell_id)" @click="region.toggle(item.cell_id)">
            <span>{{ code(item.cell_id) }}</span>
            <span :class="{ 'tn-amber': item.fraction < .05 }">{{ coverage(item.fraction) }}</span>
          </button>
        </div>
        <div v-if="hit.reference" class="review-entry">
          <strong>{{ categories[hit.category!] }} · {{ hit.origin }}</strong>
          <p>{{ hit.reason }}</p>
          <small>{{ period(hit) }}</small>
          <small>只沿用原标注中保留的范围。请核对适用日期和这次选区。</small>
        </div>
        <template v-else>
          <label>区域用途<select v-model="category">
            <option v-for="(name, key) in categories" :key="key" :value="key">{{ name }}</option>
          </select></label>
          <label>具体意见<textarea required v-model.trim="reason" rows="2" maxlength="600" placeholder="例如，仅沿岸施工带需要到场核实" /></label>
          <label>资料来源<input required v-model.trim="origin" maxlength="100" placeholder="现场巡查、值班记录等" /></label>
          <details>
            <summary>有效日期 · 可选</summary>
            <div class="tn-stack">
              <label>起始日<input type="date" v-model="start" /></label>
              <label>结束日<input type="date" v-model="end" :min="start" /></label>
            </div>
          </details>
        </template>
        <button class="tn-primary" :disabled="review.busy || !region.kept.length || (!hit.reference && (!reason || !origin))">
          {{ hit.reference ? '预览换网格后的标注' : '预览区域意见' }}
        </button>
      </form>
      <template v-else-if="!region.drawing">
        <button class="tn-outline" :disabled="region.loading" @click="region.match()">从其他副本按坐标重新匹配</button>
        <div v-if="region.sources.length" class="detail-sources">
          <button v-for="s in region.sources" :key="s.reference.branch_id + s.reference.region_id" class="review-entry"
            @click="region.match({ reference: s.reference })">
            <strong>{{ s.name }} · {{ s.grid.join('×') }} · v{{ s.reference.revision }}</strong>
            <span>{{ categories[s.category] }} · {{ s.reason }}</span>
            <small>{{ area(s.area_m2) }} · 原格 {{ ids(s.cells) }}</small>
          </button>
        </div>
      </template>
    </template>
    <template v-if="!region.hit && !region.drawing">
      <h3>本版标注 · {{ saved.length }}</h3>
      <small v-if="!saved.length">尚未采纳标注。可在地图圈选，也可沿用已有边界。</small>
      <article v-for="item in saved" :key="item.id" class="review-entry">
        <div class="tn-line"><strong>{{ categories[item.category] }} · {{ area(item.area_m2) }}</strong>
          <button v-if="review.editable" :disabled="review.busy" @click="local.preview({ kind: 'remove_region', region_id: item.id })">预览移除</button>
        </div>
        <p>{{ item.reason }}</p>
        <small>{{ item.origin }} · {{ period(item) }} · v{{ item.revision }}</small>
        <span class="tn-muted">点格放大，可转入单格精查</span>
        <div class="detail-hits">
          <button v-for="m in item.matches" :key="m.cell_id" :aria-pressed="m.cell_id === local.parent"
            @click="local.focus(m.cell_id)">{{ code(m.cell_id) }} · {{ coverage(m.fraction) }}</button>
        </div>
        <button v-if="item.matches.some(m => m.cell_id === local.parent)" class="tn-outline" @click="local.open('refine')">
          精查格 {{ code(local.parent) }}
        </button>
      </article>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, toRefs } from 'vue'
import type { Review } from '../review/useReview'
import { ids, code } from '../review/reviewFormat'
import { area, categories, coverage } from './drawing'
import { localWorkspace } from './localContext'
import type { Match } from './localTypes'

defineProps<{ review: Review }>()
const local = localWorkspace()
const region = local.region
const tools = [{ key: 'rectangle', name: '矩形' }, { key: 'polygon', name: '多边形' }, { key: 'freehand', name: '手绘' }] as const
const hit = computed(() => region.hit)
const saved = computed(() => local.data?.regions ?? [])
const { category, reason, origin, start, end } = toRefs(region.form)
const period = (m: Match) => m.valid_from || m.valid_to ? (m.valid_from || '不限') + ' 至 ' + (m.valid_to || '不限') : '日期未指定'
function submit() {
  region.submit({ category: category.value, reason: reason.value, origin: origin.value,
    valid_from: start.value || null, valid_to: end.value || null })
}
</script>
