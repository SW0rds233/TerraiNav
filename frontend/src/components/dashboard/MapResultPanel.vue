<template>
  <header class="tn-section tn-stack">
    <div class="tn-line">
      <h2>{{ result.local?.layers[selected.id] ? '父格' : '格' }} {{ code(selected.id) }} · {{ selected.cover || (relief ? '坡度' : '待核查') }}</h2>
      <span class="tn-muted">{{ copyLabel || meta.label }}</span>
    </div>
    <div class="tn-segments review-tabs" role="group" aria-label="分块与判读依据">
      <button :aria-pressed="tab === 'detail'" @click="tab = 'detail'">本格依据</button>
      <button :aria-pressed="tab === 'queue'" @click="tab = 'queue'">{{ result.local?.stats ? '父格补查' : '补查' }} {{ queue.length }}</button>
      <button :aria-pressed="tab === 'all'" @click="tab = 'all'">{{ result.local?.stats ? '父格清单' : '清单' }} {{ result.cells.length }}</button>
    </div>
  </header>
  <div v-if="reviewing" v-show="tab === 'detail'" class="tn-review-host"><slot /></div>
  <div ref="scroll" v-show="!reviewing || tab !== 'detail'" class="tn-scroll">
    <template v-if="tab === 'detail'">
      <section class="tn-section tn-stack">
        <div class="tn-cell-summary">
          <div v-if="selected.image_digest" class="tn-crop" :style="cropStyle" role="img" aria-label="本格原图裁切" />
          <div v-else class="tn-crop no-image">缺图</div>
          <div>
            <small>待核查分 · {{ selected.id === start ? '起点' : reason ? '候选点' : '格 ' + code(selected.id) }}</small>
            <div><b class="tn-score">{{ score(selected) }}</b><small v-if="selected.score != null"> / 100</small></div>
            <strong :style="{ color: qualityTypes[selected.quality].color }">{{ qualityTypes[selected.quality].label }}</strong>
          </div>
        </div>
        <p :class="selected.score == null ? 'tn-amber' : 'tn-muted'">{{ selected.recommendation }}</p>
        <button class="tn-outline" :disabled="saving || retrying !== null" @click="emit('review')">
          {{ result.local?.layers[selected.id] ? '已采用子格 · ' : '' }}{{ copyLabel ? copyLabel + ' · 继续复核' : '人工复核' }}
        </button>
        <template v-if="!archived && actions.length">
          <small v-if="actions.includes('model')" class="tn-muted">重试将发送本格完整裁图，只更新失败字段，保留原判读和拒判。</small>
          <small v-if="actions.includes('dem')" class="tn-muted">补高程不调用模型。</small>
          <button v-for="action in actions" :key="action" class="tn-primary"
            :disabled="retrying !== null || saving" @click="emit('retry', selected, action)">
            {{ retryLabels[action] }}
          </button>
        </template>
        <div class="tn-pair">
          <button class="tn-outline" @click="emit('focus', selected)"><DeskIcon name="search" />放大查看</button>
          <button class="tn-outline" @click="emit('home')"><DeskIcon name="area" />返回全局</button>
        </div>
      </section>
      <EvidenceChecks v-if="!reviewing" :cell="selected.id" />
      <section class="tn-section tn-stack">
        <div class="tn-line"><h3>分项依据</h3><small>{{ selected.score == null ? '未评分，不参与选点' : '候选门槛 ≥ ' + meta.threshold + ' 分' }}</small></div>
        <div class="fact" v-for="f in facts" :key="f.key">
          <div class="tn-line">
            <span>{{ f.label }}{{ f.locked ? ' · 已锁' : '' }}</span>
            <strong :class="{ 'tn-amber': f.status !== 'success' }">{{ value(f) }}
              <span class="tn-mint" v-if="f.points != null"> +{{ f.points }} / {{ f.maximum }}</span>
            </strong>
          </div>
          <p class="tn-muted">{{ f.reason || f.evidence }}</p>
          <small v-if="f.review">{{ f.source }} · {{ f.review.origin }} · v{{ f.review.revision }}</small>
          <small v-if="f.samples_m">西 {{ f.samples_m.west }} · 东 {{ f.samples_m.east }} · 北 {{ f.samples_m.north }} · 南 {{ f.samples_m.south }} m</small>
        </div>
        <p class="tn-muted">{{ relief ? '坡度按 40° 折算为 100 分，超过 40° 封顶。' : '主类与两项线索均须有依据。高程和坡度仅供参考。' }}分值仅用于初查排序。</p>
        <p v-if="reason" class="tn-mint">{{ reason }}</p>
      </section>
      <details class="tn-section" :key="selected.id">
        <summary>原始判读 v{{ result.revision }}{{ copyLabel ? ' · ' + copyLabel : '' }}</summary>
        <div class="tn-stack tn-muted">
          <div>
            <p>{{ meta.source }} · z{{ meta.zoom }}</p>
            <p>格心 {{ selected.center[0].toFixed(6) }}, {{ selected.center[1].toFixed(6) }}</p>
            <p>像素窗口 {{ selected.pixel_window.join(' / ') }}</p>
            <p>取图时间 {{ new Date(selected.captured_at).toLocaleString() }}</p>
            <p v-if="!relief">影像拍摄时间 {{ meta.imagery_date || '未知' }}</p>
            <p v-if="selected.image_digest">图像指纹 {{ selected.image_digest.slice(0, 16) }}…</p>
          </div>
          <div>
            <p>高程来源 {{ meta.dem_source }} · {{ meta.dem_sample_m }} m</p>
            <p v-if="!relief">{{ meta.model }} · {{ meta.prompt_version }}</p>
            <p>{{ relief ? '仅计算高程，未调用视觉模型。' : '全区模型判读有效 ' + meta.model_counts.success + ' 格，拒判 ' + meta.model_counts.abstained + ' 格，失败 ' + meta.model_counts.failed + ' 格，未请求 ' + meta.model_counts.not_requested + ' 格。' }}</p>
            <p>{{ meta.version }} · 本格更新于 v{{ selected.observation_revision }}</p>
          </div>
        </div>
      </details>
    </template>
    <template v-else>
      <div v-if="tab === 'all'" class="tn-line tn-section">
        <h3>{{ result.local?.stats ? '父格依据 · 子格另列' : '按核查分排序' }}</h3>
        <button @click="onlyKeys = !onlyKeys">{{ onlyKeys ? '查看全部' : '只看候选点' }}</button>
      </div>
      <p v-else class="tn-section tn-muted">{{ queue.length ? '先列出未评分分块，再列出辅助资料不全的分块。' : '当前没有需要补查的分块。' }}</p>
      <p class="tn-section tn-muted" v-if="tab === 'all' && !entries.length">本次没有达到条件的候选点。</p>
      <ul class="tn-list">
        <li v-for="cell in entries" :key="cell.id">
          <button :aria-pressed="cell.id === selected.id" @click="tab = 'detail'; emit('select', cell)">
            <span class="tn-order">{{ code(cell.id) }}</span>
            <span class="tn-identity">
              <strong>{{ result.local?.layers[cell.id] ? '已细分 · ' : '' }}{{ cell.cover || (relief ? '坡度' : '未分类') }} · {{ qualityTypes[cell.quality].label }}</strong>
              <small>{{ must.includes(cell.id) ? '必查 · ' : '' }}{{ unresolved.includes(cell.id) ? '待核实 · ' : '' }}{{ tab === 'queue' ? cell.facts.find(f => f.status === 'failed' || f.status === 'abstained')?.reason || cell.missing
                : cell.id === start ? '起点' : keys.has(cell.id) ? '候选巡查点' : '第 ' + (cell.row + 1) + ' 行 ' + (cell.col + 1) + ' 列' }}</small>
            </span>
            <strong :class="{ 'tn-amber': cell.missing }">{{ score(cell) }}</strong>
          </button>
        </li>
      </ul>
    </template>
  </div>
  <footer v-show="!reviewing || tab !== 'detail'" class="tn-section tn-stack">
    <p class="tn-muted" role="status">候选 {{ keys.size }} 处 · {{ retrying ? '正在补查格 ' + code(retrying) : saved }}</p>
    <button v-if="archiveFailed" class="tn-outline" :disabled="saving || retrying !== null" @click="emit('archive')">重新保存本版</button>
    <div class="tn-pair">
      <button class="tn-outline" @click="emit('route')">路线与导出</button>
      <button class="tn-primary" :disabled="!canReview" @click="emit('candidates')">审阅候选</button>
    </div>
  </footer>
</template>

<script setup lang="ts">
import EvidenceChecks from '@/features/field/EvidenceChecks.vue'
import { computed, ref, watch } from 'vue'
import DeskIcon from './DeskIcon.vue'
import { reviewQueue, retryActions, qualityTypes, type Retry, type AnalyzedCell, type Fact, type TerrainResult } from './terrainGrid'
const props = defineProps<{
  original: string; result: TerrainResult; selected: AnalyzedCell; start: number; saved: string
  canReview: boolean; reviewing: boolean; copyLabel: string; must: number[]; unresolved: number[]
  archived: boolean; archiveFailed: boolean; retrying: number | null; saving: boolean
}>()
const emit = defineEmits<{
  select: [cell: AnalyzedCell]; focus: [cell: AnalyzedCell]; retry: [cell: AnalyzedCell, action: Retry]; home: []; route: []; archive: []; review: []; candidates: []
}>()
const code = (id: number) => String(id).padStart(2, '0')
const score = (cell: AnalyzedCell) => cell.score?.toFixed(1).replace(/\.0$/, '') ?? '—'
const actions = computed(() => retryActions(props.selected))
const retryLabels = { image: '补取本格影像并判读', model: '重试本格判读', dem: '补取本格高程' }
const tab = ref<'detail' | 'all' | 'queue'>('detail')
const scroll = ref<HTMLElement>()
function showDetail() {
  tab.value = 'detail'
  scroll.value?.scrollTo(0, 0)
}
defineExpose({ showDetail })
watch(tab, () => scroll.value?.scrollTo(0, 0))
const meta = computed(() => props.result.evidence)
const relief = computed(() => meta.value.profile === 'relief')
const facts = computed(() => props.selected.facts.filter(f => !relief.value || f.key === 'elevation' || f.key === 'slope'))
const queue = computed(() => reviewQueue(props.result))
const onlyKeys = ref(false)
const keys = computed(() => new Set(props.result.patrol_points.map(p => p.cell_id)))
const reason = computed(() => props.result.patrol_points.find(p => p.cell_id === props.selected.id)?.threat_reason)
const entries = computed(() => tab.value === 'queue' ? queue.value : props.result.cells
  .filter(c => !onlyKeys.value || keys.value.has(c.id)).sort((a, b) => (b.score ?? -1) - (a.score ?? -1)))
function value(f: Fact) {
  if (f.status !== 'success') return { abstained: '拒判', not_requested: '未请求', failed: '失败' }[f.status]
  if (typeof f.value === 'number') return f.value.toFixed(1) + (f.key === 'slope' ? '°' : ' m')
  return f.secondary ? f.value + ' / ' + f.secondary : f.value
}
const cropStyle = computed(() => {
  const { rows, cols, image_size: [w, h] } = props.result
  const { row, col } = props.selected
  return { backgroundImage: props.original ? 'url("' + props.original + '")' : 'none',
    backgroundSize: cols * 100 + '% ' + rows * 100 + '%',
    backgroundPosition: col * 100 / Math.max(1, cols - 1) + '% ' + row * 100 / Math.max(1, rows - 1) + '%',
    aspectRatio: String(w * rows / (h * cols)) }
})
</script>


<style scoped>
.review-tabs button { padding-inline: 4px; font-size: 12px; }
.no-image { display: grid; place-items: center; height: 76px; background: var(--raised); color: var(--muted); }
.fact .tn-muted { margin-top: 2px; }
.fact strong { font-weight: 550; }
.fact .tn-mint { display: inline-block; min-width: 58px; text-align: right; }
</style>
