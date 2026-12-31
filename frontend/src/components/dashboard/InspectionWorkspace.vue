<template>
  <WorkbenchShell ref="shell" v-model:expanded="expanded" toggle="策略对比" panel-label="巡查任务" @keydown.esc.capture="handleEscape">
    <template #title>
      <strong v-if="locked || sample" :title="taskName">{{ taskName }}</strong>
      <input v-else v-model.trim="taskName" aria-label="任务名称" maxlength="200" placeholder="输入任务名称" />
    </template>
    <template #actions>
      <span class="tn-status">{{ sample ? '杭州基准' : locked ? version === 3 ? '已冻结' : '历史记录' : busy ? '正在处理' : data ? '已固定选区' : '选区预览' }}</span>
      <router-link v-if="locked" class="tn-primary" :to="{ name: 'map-analysis', query: { copy: runId } }">
        <DeskIcon name="plus" />复制并调整
      </router-link>
      <router-link v-else-if="sample" class="tn-primary" :to="{ name: 'map-analysis' }">退出试算</router-link>
      <button v-else class="tn-primary" :disabled="!taskName || !planner.canFreeze || busy || (!!queueId && !batch?.refs.length)" @click="save">
        <DeskIcon name="save" />冻结并保存
      </button>
    </template>
    <template #rail>
      <button v-if="!locked && !sample && !queueId" :disabled="!!handoffId && !data" :aria-pressed="configuring" @click="configure"><DeskIcon name="area" />选区</button>
      <button v-if="version !== 1 && !sample" :disabled="!data || busy" :aria-pressed="!!picker" @click="showLibrary">
        <DeskIcon name="pin" />设施库
      </button>
      <button :aria-pressed="expanded" @click="expanded = !expanded"><DeskIcon name="timer" />策略</button>
    </template>

    <template #map>
      <InspectionMap ref="selector" :archive-only="locked || !!queueId" :snapshot="data" :viewport="pendingBounds ?? bounds" :rows="rows" :cols="cols"
        :grid="grid" :imagery="imagery" :start="start?.id ?? null" :active="activePoint" :legacy="version === 1"
        :selected-cells="selectedCells" :due-cells="dueCells" :facilities="markers"
        :selected="ids" :required="required" :due="reviewPoints" :visits="visits" :deferred="deferred" :routes="routes"
        @bounds="bounds = $event" @cell="select" @facility="selectMarker" />
      <div v-if="data && !locked && !sample" class="tn-float tn-tools" role="group" aria-label="地图操作">
        <button v-for="mode in mapTools" :key="mode.value" :aria-pressed="tool === mode.value"
          :disabled="busy" :title="mode.hint" @click="chooseTool(mode.value)">{{ mode.label }}</button>
      </div>
      <div v-else class="tn-float tn-tools"><DeskIcon name="grid" />{{ rows }} 行 × {{ cols }} 列</div>
      <div class="tn-map-actions">
        <button v-if="data" class="tn-float" @click="selector?.fit(data.bounds)"><DeskIcon name="focus" />选区</button>
        <LayerPicker>
          <label><input type="checkbox" v-model="grid" />分块网格</label>
          <label><input type="checkbox" v-model="imagery" :disabled="!data?.image" />快照影像</label>
          <label><input type="checkbox" v-model="strategy.showRoute" />巡查路线</label>
          <label v-if="version !== 3"><input type="checkbox" v-model="strategy.both" :disabled="!strategy.showRoute" />叠加两条路线</label>
        </LayerPicker>
      </div>
      <div class="tn-float tn-legend">
        <template v-if="data">
          <span v-if="locked || queueId">归档快照</span>
          <span><i class="tn-dot white"></i>起点 {{ start?.id ?? '待选' }}</span>
          <span v-if="strategy.showRoute && routes.length"><i class="tn-dot"></i>{{ version === 3 ? '直连估算' : strategy.both ? '例行巡查' : current?.name }}</span>
          <span v-if="strategy.both && strategy.showRoute" class="tn-amber">┄ 到期复查</span>
          <span v-if="deferred.length" class="tn-amber">顺延 {{ deferred.length }}</span>
          <span v-if="available.length < data.cells.length">缺失 {{ data.cells.length - available.length }}</span>
        </template>
        <template v-else><DeskIcon name="area" />{{ busy ? '正在获取固定选区' : '拖动和缩放地图确定选区' }}</template>
      </div>
    </template>

    <template #summary>
      <DeskIcon name="route" />
      <PlanSummary v-if="version === 3" />
      <template v-else>
        <strong>{{ current?.review ? reviewLabel : '例行巡查' }}</strong>
        <span class="tn-amber" v-if="required.length">必查 {{ required.length }}</span>
        <template v-if="current?.result && ids.length">
          <span>覆盖 {{ visits.length }}/{{ current.review ? reviewPoints.length : ids.length }}</span>
          <span>{{ current.result.minutes.toFixed(1) }} min</span>
          <span class="tn-amber" v-if="deferred.length">顺延 {{ deferred.length }} 处</span>
        </template>
        <span v-else>{{ !data ? '待固定选区' : !start ? '待设置起点' : !ids.length ? '待添加检查点' : '请检查速度和时限' }}</span>
      </template>
    </template>
    <template #fold>
      <BudgetPanel v-if="version === 3" />
      <InspectionStrategyPanel v-else v-model:speed="strategy.speed" v-model:budget="strategy.budget"
        :locked="locked" :valid-params="validParams" :comparisons="comparisons"
        :due-count="reviewPoints.length" :review-order="strategy.order" @choose="selectOrder" />
    </template>

    <header class="tn-section">
      <div class="tn-line">
        <h2>{{ configuring ? '巡查选区' : '检查点清单 · ' + ids.length }}</h2>
        <button v-if="data && configuring" @click="configuring = false">返回清单</button>
        <button v-else-if="data && version !== 1 && !sample" @click="showLibrary">选区设施 {{ visibleFacilities.length }}</button>
      </div>
      <p v-if="data" class="tn-muted">{{ data.rows }} 行 × {{ data.cols }} 列 · 可用 {{ available.length }}/{{ data.cells.length }} 格 ·
        {{ sample ? '格心基准' : data.terrainProfile ? (data.terrainProfile === 'relief' ? '归档高程图' : '归档影像') : classificationFailures ? `地表识别失败 ${classificationFailures} 格，仍可巡查` : capturedClassification ? '地表识别' : '卫星影像' }}</p>
    </header>
    <p v-if="error" class="tn-error" role="alert">{{ error }}</p>
    <div class="tn-scroll">
      <FieldSummary v-if="locked && data" :visits="visits" :frozen="version === 3" @inspect="inspect" />
      <TodayDraft v-if="batch || frozen.length" :batch="batch" :frozen="frozen" />
      <TransferItems v-if="brief" :brief="brief" :planning="version === 3" :points="data ? ids : brief.points" :required="data ? required : brief.must" />
      <p v-if="(handoffId || queueId || locked) && !data && !busy" class="tn-section tn-muted">无法恢复对应快照，未自动替换为新选区。<router-link to="/dashboard/history">查看历史</router-link></p>
      <form v-else-if="configuring && (!handoffId || data)" class="tn-section tn-stack" @submit.prevent="capture(false)">
        <p>调整地图视野后固定范围，后续缩放不会移动检查点。</p>
        <div class="tn-pair">
          <label>行<input type="number" v-model.number="rows" min="1" max="24" required :disabled="busy" /></label>
          <label>列<input type="number" v-model.number="cols" min="1" max="24" required :disabled="busy" /></label>
        </div>
        <label><input type="checkbox" v-model="classify" :disabled="busy" />地表识别（使用已连接模型）</label>
        <router-link v-if="classify" to="/dashboard/terrain-analysis">前往地形分析配置模型 →</router-link>
        <button class="tn-primary" :disabled="busy || !bounds">{{ busy ? '正在获取选区…' : '固定当前视野' }}</button>
        <button v-if="data && (rows !== data.rows || cols !== data.cols)" type="button" class="tn-outline"
          :disabled="busy || !bounds" @click="capture(true)">重新划分原选区</button>
        <router-link v-if="!data && !busy" class="tn-outline" :to="{ name: 'map-analysis', query: { sample: 'hangzhou' } }">用杭州五点试算</router-link>
        <p class="tn-muted" v-if="data">按坐标保留可用的设施和临时点。必查点不在新选区内时会保留原方案。</p>
        <div v-if="bounds" class="tn-coords">
          <span>西北　{{ bounds.north.toFixed(6) }}, {{ bounds.west.toFixed(6) }}</span>
          <span>东南　{{ bounds.south.toFixed(6) }}, {{ bounds.east.toFixed(6) }}</span>
        </div>
      </form>
      <template v-else-if="data">
        <PlanMode v-if="version === 3" :start="start?.id" :hint="toolHint" :due="reviewPoints.length" @expand="expanded = true" />
        <div v-else class="tn-section tn-stack">
          <div class="tn-segments">
            <button :aria-pressed="!current?.review" @click="strategy.routine = true">例行巡查 {{ ids.length }}</button>
            <button :aria-pressed="!!current?.review" @click="strategy.routine = false" :disabled="!reviewPoints.length">到期复查 {{ reviewPoints.length }}</button>
          </div>
          <div class="tn-line"><strong>{{ start ? '起点 · 格 ' + start.id : '起点待选' }}</strong>
            <button @click="expanded = true">{{ strategy.speed }} km/h · {{ strategy.budget }} min</button>
          </div>
          <p v-if="current?.review && required.length" class="tn-amber">到期复查仅按到期清单比较。切回例行巡查查看全部必查设施。</p>
          <p v-if="!locked" class="tn-muted">{{ toolHint }}</p>
          <p v-else class="tn-muted">查看检查点可回填结果。到期清单随复查日期更新。</p>
        </div>
        <ul ref="pointList" class="tn-list">
          <li v-for="id in displayIds" :key="id">
            <button :data-point="id" :disabled="busy || savingResult" :aria-pressed="activePoint === id"
              :aria-label="'查看' + pointLabel(id) + (version === 1 ? '' : ' ' + tag(id))" @click="inspect(id)">
              <span class="tn-order" :class="{ later: deferred.includes(id) }">{{ visits.includes(id) ? visits.indexOf(id) + 1 : deferred.includes(id) ? '延' : '·' }}</span>
              <span class="tn-identity">
                <strong>{{ pointInfo[id]?.name || (version === 1 ? '检查点 ' + id : tag(id)) }}</strong>
                <small><span v-if="required.includes(id)" class="tn-amber">必查 · </span>{{ version === 1 ? '' : tag(id) + ' · ' }}格 {{ gridOf(id) }} {{ results[id]?.status || '' }}</small>
              </span>
              <small v-if="locked && execution.skipped.includes(id)" class="tn-amber">已跳过</small>
              <small v-else-if="locked && execution.finished.includes(id)" class="tn-mint">已离站</small>
              <small v-else-if="locked && execution.current === id && execution.state !== 'cancelled'" class="tn-mint">在站</small>
              <small v-else :class="{ 'tn-amber': deferred.includes(id) }">{{ deferred.includes(id) ? '顺延' : reviewPoints.includes(id) ? '到期' : version === 3 ? planner.draft.settings.dwell[id] + ' 秒' : '例行' }}</small>
            </button>
          </li>
        </ul>
        <p class="tn-section tn-muted" v-if="!ids.length">从设施库选择，或切换地图工具「临时点」并点击实际位置。</p>
      </template>
      <p class="tn-section tn-muted" v-else-if="busy">正在恢复任务…</p>
    </div>

    <div class="tn-drawer" v-show="picker || activeInfo">
        <FacilityPicker v-if="picker" :facilities="pickerFacilities" :selected-ids="ids"
          :cell-id="picker.cell" :position="picker.position" :readonly="locked" :busy="busy"
          :error="pickerError" @create="registerFacility" @add="addFacility" @view="openDetails"
          @close="picker = null" @show-all="showLibrary" />
        <PointDetails ref="details" :brief="brief" :required="!!activePoint && required.includes(activePoint)" :points="ids"
          :sample="sample" :visitable="version !== 3 || !activePoint || visits.includes(activePoint)"
          @release="release" @relock="run.relock" :active-point="activePoint" :active-info="activeInfo" :locked="locked"
          :cell="activePoint ? gridOf(activePoint) : undefined" :version="version"
          :due="activePoint !== null && due.includes(activePoint)"
          :linked="!!activePoint && fieldRefs.some(i => i.point === activePoint)" @close="closeDetails"
          @toggle-due="toggleDue" @remove="removePoint" />
    </div>
    <footer v-if="data" class="tn-section tn-stack">
      <p v-if="feedback" role="status" class="tn-muted">{{ feedback }}</p>
      <div class="tn-line" v-if="shown && ids.length">
        <strong>{{ shown.distance.toFixed(0) }} m · {{ shown.minutes.toFixed(2) }} min</strong>
        <button @click="expanded = !expanded">策略对比 <DeskIcon name="up" /></button>
      </div>
      <router-link v-if="locked" class="tn-outline" to="/dashboard/history?tab=runs">返回巡查任务</router-link>
      <button v-else-if="!configuring && !sample && version !== 1" class="tn-outline" :disabled="busy" @click="showLibrary">
        <DeskIcon name="plus" />从设施库添加
      </button>
    </footer>
  </WorkbenchShell>
</template>

<script setup lang="ts">
import { computed, provide, ref, nextTick, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import WorkbenchShell from './WorkbenchShell.vue'
import DeskIcon from './DeskIcon.vue'
import LayerPicker from './LayerPicker.vue'
import InspectionMap from './InspectionMap.vue'
import FacilityPicker from './FacilityPicker.vue'
import InspectionStrategyPanel from '@/features/inspection/InspectionStrategyPanel.vue'
import PointDetails from '@/features/inspection/PointDetails.vue'
import { fieldKey } from '@/features/field/context'
import FieldSummary from '@/features/field/FieldSummary.vue'
import TodayDraft from '@/features/field/TodayDraft.vue'
import TransferItems from '@/features/handoff/TransferItems.vue'
import BudgetPanel from '@/features/planning/BudgetPanel.vue'
import PlanSummary from '@/features/planning/PlanSummary.vue'
import PlanMode from '@/features/planning/PlanMode.vue'
import { tag } from '@/features/planning/stops'
import { planningKey } from '@/features/planning/context'
import { projectBrief } from '@/features/planning/view'
import { useInspectionRun } from '@/features/inspection/useInspectionRun'
import { useFacilitySelection } from '@/features/inspection/useFacilitySelection'

const route = useRoute(), router = useRouter()
const runId = String(route.query.run || route.query.copy || '')
const locked = Boolean(route.query.run)
const shell = ref<InstanceType<typeof WorkbenchShell> | null>(null)
const expanded = ref(false)
const grid = ref(true), imagery = ref(true)
const selector = ref<InstanceType<typeof InspectionMap> | null>(null)
const details = ref<InstanceType<typeof PointDetails> | null>(null)
const pointList = ref<HTMLUListElement | null>(null)
const handoffId = runId ? '' : String(route.query.handoff || '')
const queueId = runId || handoffId ? '' : String(route.query.queue || '')
const sample = !runId && !handoffId && !queueId && route.query.sample === 'hangzhou'
const run = useInspectionRun(runId, locked, handoffId, sample, queueId)
const { batch, frozen, fieldRefs } = run.queue
provide(fieldKey, run.field)
const execution = computed(() => run.field.progress.view)
const { planner, markers } = run
provide(planningKey, planner)
const brief = computed(() => projectBrief(run.brief.value, planner.draft))
const {
  required, taskName, pendingBounds, bounds, rows, cols, classify, busy, error, feedback, data, version, visibleFacilities,
  gridOf, stopOf, start, ids, due, results, savingResult, reviewPoints, pointInfo,
  pointLabel, available, strategy, validParams, comparisons, current, reviewLabel, visits, deferred, routes,
  selectOrder, selectedCells, dueCells, displayIds, capturedClassification, classificationFailures,
} = run
const shown = computed(() => version.value === 3 ? planner.view : current.value?.result)
const {
  configuring, picker, pickerFacilities, pickerError, mapTools, tool, toolHint, activePoint, activeInfo,
  showLibrary, chooseTool, openDetails, removePoint, addFacility, registerFacility, toggleDue, selectMarker, select,
} = useFacilitySelection(run, () => shell.value?.showPanel(), () => nextTick(() => details.value?.focus()))

function configure() {
  configuring.value = true
  picker.value = null
  activePoint.value = null
  shell.value?.showPanel()
}
function inspect(id: number) {
  openDetails(id)
  selector.value?.focus(stopOf(id).center)
}
function release(id: number, note: string) {
  try { run.release(id, note); error.value = '' }
  catch (e) { error.value = (e as Error).message }
}
function closeDetails() {
  const id = activePoint.value
  activePoint.value = null
  nextTick(() => pointList.value?.querySelector<HTMLButtonElement>(`[data-point="${id}"]`)?.focus({ preventScroll: true }))
}
function handleEscape(event: KeyboardEvent) {
  if (activePoint.value && !event.isComposing) {
    event.preventDefault()
    closeDetails()
  }
}

onMounted(async () => {
  await run.restore()
  if (!data.value) return
  configuring.value = false
  tool.value = start.value ? 'point' : 'start'
  if (sample) expanded.value = true
  const focusPoint = Number(route.query.point)
  selector.value?.fit(data.value.bounds)
  if (locked && ids.value.includes(focusPoint)) inspect(focusPoint)
})

async function save() {
  const savedId = await run.save()
  if (savedId) await router.replace({ name: 'map-analysis', query: { run: savedId } })
}

async function capture(sameRegion: boolean) {
  const next = await run.capture(sameRegion, labels =>
    window.confirm('继续后将从本次草稿移出以下位置，设施库保持不变。\n' + labels.join('\n')))
  if (!next) return
  chooseTool(start.value ? 'point' : 'start')
  selector.value?.fit(next)
  shell.value?.hidePanel()
}
</script>
