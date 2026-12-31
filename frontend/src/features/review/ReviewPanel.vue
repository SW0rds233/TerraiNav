<template>
  <div class="tn-review">
    <div class="review-strip tn-line">
      <strong>{{ review.preview ? '影响预览' : view ? '人工复核 · v' + view.revision : '人工复核' }}</strong>
      <button v-if="view && !review.preview && !review.editable" @click="review.inspect(view.head)">回到最新</button>
      <button v-else-if="!review.preview" :disabled="review.busy || local.run.running" @click="review.visible = false">收起复核</button>
      <span v-else class="tn-amber">未采纳</span>
    </div>
    <div ref="scroll" class="tn-scroll">
      <EvidenceChecks v-if="view && !review.preview && !review.busy" :cell="cellId" />
      <section v-if="review.error || review.message" class="tn-section">
        <p v-if="review.error" role="alert" class="tn-amber">{{ review.error }}</p>
        <p v-else role="status" class="tn-mint">{{ review.message }}</p>
        <button v-if="review.error && view" class="tn-outline" :disabled="review.busy" @click="reload">读取当前版本</button>
      </section>
      <section v-if="!view" class="tn-section tn-stack">
        <div class="tn-cell-summary">
          <div v-if="original && first.image_digest" class="tn-crop" :style="crop" role="img" aria-label="本格原图" />
          <div><strong>格 {{ code(cellId) }} · {{ score(first.score) }}</strong><p class="tn-muted">原始模型 {{ modelState[first.model_status] }}</p></div>
        </div>
        <p>从这份判读报告创建复核副本。原报告保留，采纳后可按版本回看和撤销。</p>
        <p v-if="!historyId" class="tn-amber">请先将当前结果保存到历史，再创建复核副本。</p>
        <template v-else>
          <button class="tn-primary" :disabled="review.busy" @click="review.load()">创建复核副本</button>
          <small>副本会引用这份原报告。引用期间不可删除原报告。</small>
          <h3 v-if="review.branches.length">继续已有副本</h3>
          <button v-for="b in review.branches" :key="b.branch_id" class="review-copy tn-line"
            :disabled="review.busy" @click="review.load(b.branch_id)">
            <span>副本 {{ b.branch_id.slice(0, 6) }} · v{{ b.revision }}</span>
            <small>{{ new Date(b.created_at).toLocaleDateString() }} →</small>
          </button>
          <button v-if="review.error" class="tn-outline" @click="review.open()">重读副本列表</button>
        </template>
      </section>
      <section v-else-if="review.preview && review.previous" class="tn-section">
        <ReviewDiff :preview="review.preview" :before="review.previous" @locate="emit('locate', $event)" />
      </section>
      <LocalPanel v-else-if="review.panel === 'local'" v-model:session="session" :review="review" />
      <template v-else-if="view && current">
        <section class="tn-section tn-stack review-overview">
          <div class="tn-line">
            <button class="review-crop" @click="emit('focus', cellId)" aria-label="放大本格原图">
              <span v-if="original && first.image_digest && view.image_available" class="tn-crop" :style="crop" />
              <span v-else>缺图</span>
            </button>
            <div class="review-score">
              <small>初判 → 当前采用</small>
              <strong>{{ score(first.score) }} → {{ score(current.score) }}</strong>
              <small>复核 {{ view.summary.reviewed.length }}/{{ source.cells.length }} 格 · 必查 {{ view.summary.must.length }}</small>
            </div>
          </div>
          <p class="tn-amber" v-if="!view.image_available || !first.image_digest">原图缺失或无法核对。可登记意见和必查，不能以文字替代影像。</p>
          <div class="tn-line">
            <span>{{ review.multiple ? '已选 ' + scope.length + ' 格' : '格 ' + code(cellId) + ' · 初判' + modelState[first.model_status] }}</span>
            <button v-if="review.editable" :aria-pressed="review.multiple" @click="toggleMulti">
              {{ review.multiple ? '退出多选' : '多格共用意见' }}
            </button>
          </div>
          <small v-if="review.multiple">格 {{ ids(scope) }} · 点地图增减，最多 24 格。事实修正需逐格核对。</small>
          <details v-if="notes.length">
            <summary>本格记录 · {{ notes.length }} 项{{ view.summary.must.includes(cellId) ? ' · 必查' : '' }}</summary>
            <div class="review-entry" v-for="item in notes" :key="item.field">
              <strong>{{ title(item) }}</strong>
              <p>{{ item.reason }}</p>
              <small>{{ item.origin }} · {{ item.observed_at || '观察时间未知' }}{{ item.due ? ' · 期限 ' + item.due : '' }}</small>
            </div>
          </details>
          <div class="tn-pair">
            <button class="tn-outline" :disabled="review.busy" @click="local.open('regions')">区域标注 · {{ local.data?.regions.length ?? 0 }}</button>
            <button class="tn-outline" :disabled="review.busy" @click="local.open('refine')">{{ local.adopted ? '查看子格' : '精细分析' }}</button>
          </div>
          <button v-if="review.editable" class="tn-outline" :disabled="!canReview" @click="emit('candidates')">审阅候选 · 使用当前采用版</button>
          <small v-if="local.adopted" class="tn-amber">本格当前按子格统计。此处显示父格依据，修改父格不会覆盖子格。</small>
          <div class="tn-segments review-modes" role="group" aria-label="人工复核操作">
            <button v-for="choice in choices" :key="choice.id" :aria-pressed="review.panel === choice.id"
              :disabled="review.busy" @click="review.panel = choice.id">{{ choice.name }}</button>
          </div>
        </section>
        <section class="tn-section">
          <template v-if="review.editable">
            <ReviewEditor v-show="review.panel === 'edit'" :current="current" :original="first" :multiple="review.multiple"
              :image-available="view.image_available" :scope="scope" :relief="relief" :busy="review.busy" @stage="review.stage" />
            <ModelReview v-if="!relief" v-show="review.panel === 'advice'" v-model:session="session" :scope="scope"
              :view="view" :pending="review.pending" @stage="review.stage" />
            <ReviewSelection v-if="review.panel === 'selection'" :review="review" />
          </template>
          <FieldEvidence v-if="!review.editable" :original="first" :current="current" :relief="relief" />
          <RevisionHistory v-if="review.panel === 'versions' || !review.editable" :review="review"
            @locate="emit('locate', $event)" @original="back" />
        </section>
      </template>
    </div>
    <footer class="tn-section tn-stack" v-if="review.preview || review.busy || (view && review.panel !== 'local')">
      <small v-if="review.busy" role="status">正在核对版本与证据…</small>
      <div class="tn-pair" v-if="review.preview">
        <button class="tn-outline" :disabled="review.busy" @click="review.cancelPreview()">取消预览</button>
        <button class="tn-primary" :disabled="review.busy || !review.preview.edits.length" @click="review.confirm()">
          {{ review.preview.undo_revision ? '确认撤销' : '采纳 ' + review.preview.edits.length + ' 项' }}
        </button>
      </div>
      <div v-else-if="view && review.editable" class="tn-line">
        <button :disabled="review.busy" @click="review.panel = 'selection'">{{ review.dirty ? '待审未保存' : '待审清单' }} · {{ review.pending.length }}</button>
        <button class="tn-primary" :disabled="review.busy || !checked" @click="review.propose()">预览 {{ checked }} 项</button>
      </div>
      <button v-else-if="view" class="tn-outline" @click="review.inspect(view.head)">回到最新版 v{{ view.head }}</button>
    </footer>
  </div>
</template>

<script setup lang="ts">
import EvidenceChecks from '../field/EvidenceChecks.vue'
import { computed, ref, watch } from 'vue'
import type { TerrainResult } from '@/components/dashboard/terrainGrid'
import type { Review } from './useReview'
import LocalPanel from '../detail/LocalPanel.vue'
import { localWorkspace } from '../detail/localContext'
import { code, ids, score, title } from './reviewFormat'
import FieldEvidence from './FieldEvidence.vue'
import ReviewEditor from './ReviewEditor.vue'
import ModelReview from './ModelReview.vue'
import ReviewSelection from './ReviewSelection.vue'
import RevisionHistory from './RevisionHistory.vue'
import ReviewDiff from './ReviewDiff.vue'
import './review.css'

const props = defineProps<{ canReview: boolean; review: Review; cellId: number; original: string; source: TerrainResult; historyId: number | null }>()
const emit = defineEmits<{ candidates: []; locate: [number]; focus: [number] }>()
const session = defineModel<string>('session', { required: true })
const scroll = ref<HTMLElement>()
const review = props.review
const local = localWorkspace()
const view = computed(() => review.current)
const first = computed(() => props.source.cells[props.cellId - 1]!)
const current = computed(() => view.value?.result.cells[props.cellId - 1])
const relief = computed(() => props.source.evidence.profile === 'relief')
const notes = computed(() => Object.values(view.value?.notes[props.cellId] ?? {}))
const scope = computed(() => review.multiple ? review.selectedIds : [props.cellId])
const checked = computed(() => review.pending.filter(i => i.enabled !== false).length)
const modelState = { success: '有效', failed: '失败', not_requested: '未请求', abstained: '拒判' }
const choices = computed(() => ([
  { id: 'edit', name: '判据' }, { id: 'advice', name: '重判' },
  { id: 'selection', name: '待审 ' + review.pending.length }, { id: 'versions', name: '版本' },
] as const).filter(c => (review.editable || c.id === 'versions') && (!relief.value || c.id !== 'advice')))
const crop = computed(() => {
  const { rows, cols, image_size: [w, h] } = props.source
  const { row, col } = first.value
  return { backgroundImage: 'url("' + props.original + '")', backgroundSize: cols * 100 + '% ' + rows * 100 + '%',
    backgroundPosition: col * 100 / Math.max(1, cols - 1) + '% ' + row * 100 / Math.max(1, rows - 1) + '%',
    aspectRatio: String(w * rows / (h * cols)) }
})

watch(() => [review.panel, review.preview, review.current?.revision, review.error, local.tab], () => {
  scroll.value?.scrollTo(0, 0)
}, { flush: 'post' })
function toggleMulti() {
  review.multiple = !review.multiple
  review.selectedIds = review.multiple ? [props.cellId] : []
  if (review.panel !== 'advice') review.panel = 'edit'
}
function discard() {
  return (!review.dirty && !local.region.hit) || window.confirm('继续会放弃尚未保存的待审变动或圈选范围。')
}
function reload() {
  if (discard() && view.value) void review.load(view.value.branch_id)
}
function back() {
  if (!discard()) return
  review.leave()
  void review.open()
}
</script>
