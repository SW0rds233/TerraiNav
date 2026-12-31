<template>
  <WorkbenchShell ref="shell" class="terrain-desk" v-model:expanded="expanded" toggle="分析详情" panel-label="地形分析">
    <template #title>
      <input v-model.trim="taskName" aria-label="任务名称" maxlength="200" :disabled="!!region || !!reportId" placeholder="输入任务名称" />
    </template>
    <template #actions>
      <span class="tn-status">{{ status }}</span>
      <router-link v-if="reportId" class="tn-primary" to="/dashboard/history?tab=terrain"><DeskIcon name="history" />返回历史</router-link>
      <button v-else-if="result" class="tn-primary" :disabled="saving || retrying !== null || review.busy || local.run.running" @click="restart"><DeskIcon name="area" />重新选区</button>
      <button v-else class="tn-primary" :disabled="busy || !cells.length" @click="canSubmit ? submit() : settings()">
        <DeskIcon name="layers" />{{ busy ? percent + '%' : canSubmit ? '开始分析' : '连接模型' }}
      </button>
    </template>
    <template #rail>
      <button @click="overview"><DeskIcon name="area" />{{ region ? '全局' : '选区' }}</button>
      <button v-if="!region && !reportId && profile !== 'relief'" @click="settings"><DeskIcon name="wave" />模型</button>
      <button v-if="result" :disabled="board.visible || review.busy || !!review.preview || saving || !!retrying || local.run.running"
        :aria-pressed="local.active && local.tab === 'regions'" @click="local.open('regions')"><DeskIcon name="focus" />圈选</button>
      <button v-if="result" :disabled="board.visible || review.busy || !!review.preview || saving || !!retrying"
        :aria-pressed="local.active && local.tab === 'refine'" @click="local.open('refine')"><DeskIcon name="grid" />精查</button>
      <button v-if="result" :disabled="!canReview" :aria-pressed="board.visible" @click="candidates"><DeskIcon name="pin" />选点</button>
      <button :disabled="!result" :aria-pressed="expanded" @click="expanded = !expanded"><DeskIcon name="route" />路线</button>
    </template>

    <template #map>
      <TerrainMapStage ref="map" :archive-only="!!reportId" :original="original" :tile-source="tileSource" :region="region" :bounds="bounds"
        :cells="cells" :result="result" :rows="rows" :cols="cols" :start="start" :selected="selected?.id"
        :before="review.previous" :must="review.summary?.must" :marked="review.visible && review.multiple ? review.selectedIds : undefined"
        @bounds="viewport = $event" @select="choose" @error="error = $event" />
    </template>

    <template #summary>
      <DeskIcon name="grid" />
      <template v-if="board.visible">
        <strong class="tn-mint">已确认 {{ board.summary.points.length }} 处</strong>
        <span>必查 {{ board.summary.must.length }}</span>
        <span class="tn-amber">待处理 {{ board.summary.pending }} 项</span>
      </template>
      <template v-else-if="result">
        <strong :class="counts.success ? 'tn-mint' : 'tn-amber'">已评分 {{ counts.success }}/{{ stats?.leaves ?? cells.length }}</strong>
        <span v-if="stats" class="path-status">有分面积 {{ (stats.coverage * 100).toFixed(1) }}%</span>
        <span v-if="counts.abstained" class="tn-amber">{{ review.current ? '证据不足' : '拒判' }} {{ counts.abstained }}</span>
        <span v-if="counts.failed" class="tn-amber">失败 {{ counts.failed }}</span>
        <span v-if="counts.not_requested" class="tn-amber">缺图 {{ counts.not_requested }}</span>
        <span v-if="route.length" class="path-status">路径 {{ result.best_path_length.toFixed(1) }} 格</span>
        <span v-else class="tn-amber path-status">未生成路线</span>
      </template>
      <template v-else-if="busy"><strong>{{ progress }}</strong><span>{{ percent }}%</span></template>
      <template v-else><strong>选区预览</strong><span>{{ cells.length }} 格</span><span>起点 {{ start }}</span></template>
    </template>
    <template #fold>
      <div class="tn-fold-body">
        <template v-if="result">
          <div class="tn-line">
            <strong>路径顺序</strong>
            <span class="tn-muted">{{ result.image_size.join(' × ') }} px · {{ review.label || '原判读 v' + result.revision }}{{ elapsed ? ' · ' + elapsed + ' s' : '' }}</span>
          </div>
          <p v-if="route.length" class="tn-path">{{ (result.local?.route?.map(p => p.path) ?? route.map(c => c.id)).join(' → ') }}</p>
          <p v-else class="tn-amber">{{ cells[start - 1]?.missing ? '起点没有有效分值，未生成路线。' : '没有可用的候选路线。' }}</p>
          <div class="tn-line">
            <span>最高 {{ stats?.highest ?? highest }} · {{ stats ? '面积均值' : '均值' }} {{ stats?.mean?.toFixed(1) ?? average }}</span>
            <a :href="reportFile(result.upload_url)" :download="result.upload_url.split('/').pop()">原图</a>
            <span v-if="review.preview" class="tn-amber">采纳后可导出</span>
            <ReviewExports v-else-if="review.current" :view="review.current" />
            <a v-else :href="reportFile(result.heatmap_url)" :download="result.heatmap_url.split('/').pop()">经典热图</a>
            <a v-if="!review.current && result.pathmap_url" :href="reportFile(result.pathmap_url)" :download="result.pathmap_url.split('/').pop()">路线图</a>
          </div>
          <small>以网格为单位计算直线距离，未校验现场通行条件。热图和路线分别导出为透明图。</small>
        </template>
        <p v-else>自西北向东逐行编号。提交后固定范围，返回结果只覆盖该次选区。</p>
      </div>
    </template>

    <p v-if="error" role="alert" class="tn-error">{{ error }}</p>
    <CandidatePanel ref="candidatePanel" v-if="board.visible && selected" :cell="selected.id"
      @select="selectParent" @locate="locate" @close="closeCandidates" />
    <MapResultPanel ref="inspector" :original="original" :can-review="canReview" @candidates="candidates" v-else-if="source && result && selected" :result="result" :selected="selected" :start="start" :saved="review.label || saved"
      :reviewing="review.visible" :copy-label="review.label" :must="review.summary?.must ?? []" :unresolved="review.summary?.pending ?? []" @review="review.open()"
      :archived="!!reportId || !!review.current" :archive-failed="archiveFailed" @archive="persist" :retrying="retrying" :saving="saving" @retry="retryOriginal"
      @select="choose" @focus="focus" @home="overview" @route="expanded = true; map?.showRoute(); shell?.hidePanel()">
      <ReviewPanel :can-review="canReview" @candidates="candidates" v-model:session="session" :review="review" :history-id="historyId" :source="source"
        :cell-id="selected.id" :original="original" @focus="zoomTo" @locate="locate" />
    </MapResultPanel>
    <div class="tn-section" v-else-if="reportId">
      <p v-if="!error">正在加载判读记录…</p>
      <router-link v-else to="/dashboard/history">返回历史</router-link>
    </div>
    <TerrainSetupPanel v-else ref="setup" v-model:rows="rows" v-model:cols="cols" v-model:session="session"
      v-model:tile-source="tileSource" v-model:visual-profile="visualProfile" :start="start" :profile="profile"
      :count="cells.length" :bounds="bounds" :busy="busy" :progress="progress" :percent="percent"
      :recent="recent" :can-submit="canSubmit" @submit="submit" @stop="reset" />
  </WorkbenchShell>
</template>

<script setup lang="ts">
import { computed, onMounted, provide, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from 'vue-router'
import { useUserStore } from '../../stores/userStore'
import WorkbenchShell from './WorkbenchShell.vue'
import DeskIcon from './DeskIcon.vue'
import TerrainMapStage from '@/features/terrain/TerrainMapStage.vue'
import TerrainSetupPanel from '@/features/terrain/TerrainSetupPanel.vue'
import { useTerrainTask } from '@/features/terrain/useTerrainTask'
import CandidatePanel from '@/features/handoff/CandidatePanel.vue'
import { provideCandidates } from '@/features/handoff/candidateContext'
import { useLocal } from '@/features/detail/useLocal'
import { localKey } from '@/features/detail/localContext'
import '@/features/detail/local.css'
import { useReview } from '@/features/review/useReview'
import { reviewService } from '@/features/review/reviewService'
import ReviewPanel from '@/features/review/ReviewPanel.vue'
import ReviewExports from '@/features/review/ReviewExports.vue'
import MapResultPanel from './MapResultPanel.vue'
import { routeCells, type Retry, type TerrainCell } from './terrainGrid'
import { useReportMedia } from '@/shared/http/useReportMedia'
import { failure, readReportFile } from '@/shared/http/client'
import * as terrainService from './terrainService'

const entry = useRoute().query
const reportId = String(entry.report || '')
const inspector = ref<InstanceType<typeof MapResultPanel> | null>(null)
const shell = ref<InstanceType<typeof WorkbenchShell> | null>(null)
const map = ref<InstanceType<typeof TerrainMapStage> | null>(null)
const setup = ref<InstanceType<typeof TerrainSetupPanel> | null>(null)
const expanded = ref(false)
const user = useUserStore()
const {
  taskName, session, viewport, region, bounds, rows, cols, start, tileSource, busy, visualProfile,
  profile, canSubmit, retrying, saving, progress, percent, elapsed, error, saved, archiveFailed,
  result: source, selected: sourceSelected, status: sourceStatus, cells: sourceCells, historyId,
  recent, reset, open, submit, retry, persist,
} = useTerrainTask(terrainService, {
  reportId, account: () => user.user.id, failure,
  sessionToken: () => localStorage.getItem('terrainav_session_token') || '',
  forgetSession: () => localStorage.removeItem('terrainav_session_token'),
})
const review = useReview(reviewService, { source: () => source.value, history: () => historyId.value, failure })
const result = computed(() => review.result)
const status = computed(() => review.label || sourceStatus.value)
const cells = computed(() => result.value?.cells ?? sourceCells.value)
const selected = computed(() => result.value?.cells[(sourceSelected.value?.id ?? 1) - 1])
const local = useLocal(review, {
  selected: () => selected.value?.id ?? 1, session: () => session.value,
  select: selectParent,
  zoom: zoomTo, overview, panel: show => {
    if (show) { inspector.value?.showDetail(); shell.value?.showPanel() }
    else shell.value?.hidePanel()
  },
})
provide(localKey, local)
const candidatePanel = ref<InstanceType<typeof CandidatePanel> | null>(null)
const board = provideCandidates(review, () => source.value, () => historyId.value)
const canReview = computed(() => !!historyId.value && !review.busy && !review.preview && !saving.value &&
  !retrying.value && !local.run.running && !local.sketch && !local.region.hit && (!review.current || review.editable))
let returnToReview = false
function selectParent(id: number) { sourceSelected.value = source.value?.cells[id - 1] }
function candidates() {
  if (!canReview.value) return
  shell.value?.showPanel()
  if (board.visible) return
  returnToReview = review.visible
  review.visible = false
  void board.open()
}
function closeCandidates() {
  board.visible = false
  review.visible = returnToReview
}
const stats = computed(() => result.value?.local?.stats)
const counts = computed(() => stats.value?.counts ?? result.value!.evidence.counts)
const reportFile = useReportMedia(() => {
  const data = result.value
  if (!data) return []
  return expanded.value && !review.current ? [data.upload_url, data.heatmap_url, data.pathmap_url] : [data.upload_url]
}, readReportFile, () => { error.value = '部分归档图片不可用，仍可查看分块证据。' })
const original = computed(() => result.value && reportFile(result.value.upload_url) || '')
const valid = computed(() => cells.value.flatMap(c => c.score == null ? [] : [c.score]))
const average = computed(() => valid.value.length ? (valid.value.reduce((a,b) => a+b, 0) / valid.value.length).toFixed(1) : '—')
const highest = computed(() => valid.value.length ? Math.max(...valid.value).toFixed(1) : '—')
const route = computed(() => result.value ? routeCells(result.value) : [])

function allowExit() {
  if (local.run.running) {
    if (!window.confirm('离开将停止本批后续请求，已发送的子格可能计费。继续吗？')) return false
    local.run.stop()
  }
  return !review.busy && ((!board.dirty && !review.dirty && !review.preview && !local.region.hit) || window.confirm('将离开复核，未带入的选点、待审变动、圈选和预览会丢失。继续吗？'))
}
onBeforeRouteLeave(allowExit)
onBeforeRouteUpdate(allowExit)
function restart() { if (allowExit()) reset() }
function retryOriginal(cell: TerrainCell, action: Retry) {
  const originalCell = source.value?.cells[cell.id - 1]
  if (originalCell && !review.current) void retry(originalCell, action)
}
function settings() {
  shell.value?.showPanel()
  setup.value?.settings()
}
function overview() {
  if (region.value) {
    map.value?.fit(region.value)
    shell.value?.hidePanel()
  } else shell.value?.showPanel()
}
function focus(cell: TerrainCell) {
  map.value?.focus(cell)
  shell.value?.hidePanel()
}
function choose(cell: TerrainCell) {
  if (busy.value || (reportId && !result.value)) return
  if (!result.value) { start.value = cell.id; return }
  if (board.visible) {
    selectParent(cell.id)
    candidatePanel.value?.pickCell(cell.id)
    shell.value?.showPanel()
    return
  }
  if (local.mapSelect(cell.id, undefined)) return
  sourceSelected.value = source.value?.cells[cell.id - 1]
  review.choose(cell.id)
  inspector.value?.showDetail()
  shell.value?.showPanel()
}

function zoomTo(id: number) {
  const cell = result.value?.cells[id - 1]
  if (cell) focus(cell)
}
function locate(id: number) {
  sourceSelected.value = source.value?.cells[id - 1]
  zoomTo(id)
}
watch(source, (data, previous) => {
  if (!data) expanded.value = false
  else if (!previous) {
    overview()
    const target = Number(entry.cell)
    if (reportId && Number.isInteger(target) && data.cells[target-1]) {
      selectParent(target)
      inspector.value?.showDetail()
      shell.value?.showPanel()
    }
    if (reportId && (entry.review === '1' || entry.branch)) {
      shell.value?.showPanel()
      if (typeof entry.branch === 'string' && /^[0-9a-f]{32}$/.test(entry.branch)) {
        review.visible = true
        void review.load(entry.branch).then(() => {
          const rev = Number(entry.revision)
          if (review.current && Number.isInteger(rev) && rev > 0 && rev < review.current.head) void review.inspect(rev)
        })
      } else void review.open()
    }
  }
}, { flush: 'post' })
watch(error, value => { if (value) shell.value?.showPanel() })
onMounted(open)
</script>

<style scoped>
@media (max-width: 580px) {
  .path-status { display: none; }
}
</style>
