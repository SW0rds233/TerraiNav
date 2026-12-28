<template>
  <WorkbenchShell ref="shell" v-model:expanded="expanded" toggle="策略对比" panel-label="巡查任务" @keydown.esc.capture="handleEscape">
    <template #title>
      <strong v-if="locked" :title="taskName">{{ taskName }}</strong>
      <input v-else v-model.trim="taskName" aria-label="任务名称" maxlength="200" placeholder="输入任务名称" />
    </template>
    <template #actions>
      <span class="tn-status">{{ locked ? '历史记录' : busy ? '正在处理' : data ? '已固定选区' : '选区预览' }}</span>
      <router-link v-if="locked" class="tn-primary" :to="{ name: 'map-analysis', query: { copy: runId } }">
        <DeskIcon name="plus" />复制并调整
      </router-link>
      <button v-else class="tn-primary" :disabled="!taskName || !start || !validParams || !ids.length || busy" @click="save">
        <DeskIcon name="save" />保存任务
      </button>
    </template>
    <template #rail>
      <button v-if="!locked" :aria-pressed="configuring" @click="configure"><DeskIcon name="area" />选区</button>
      <button v-if="version === 2" :disabled="!data || busy" :aria-pressed="!!picker" @click="showLibrary">
        <DeskIcon name="pin" />设施库
      </button>
      <button :aria-pressed="expanded" @click="expanded = !expanded"><DeskIcon name="timer" />策略</button>
    </template>

    <template #map>
      <InspectionMap ref="selector" :snapshot="data" :viewport="pendingBounds ?? bounds" :rows="rows" :cols="cols"
        :grid="grid" :imagery="imagery" :start="start?.id ?? null" :active="activePoint" :legacy="version === 1"
        :selected-cells="selectedCells" :due-cells="dueCells" :facilities="visibleFacilities"
        :selected="ids" :due="reviewPoints" :visits="visits" :deferred="deferred" :routes="routes"
        @bounds="bounds = $event" @cell="select" @facility="selectMarker" />
      <div v-if="data && !locked" class="tn-float tn-tools" role="group" aria-label="地图操作">
        <button v-for="mode in mapTools" :key="mode.value" :aria-pressed="tool === mode.value"
          :disabled="busy" :title="mode.hint" @click="chooseTool(mode.value)">{{ mode.label }}</button>
      </div>
      <div v-else class="tn-float tn-tools"><DeskIcon name="grid" />{{ rows }} 行 × {{ cols }} 列</div>
      <div class="tn-map-actions">
        <button v-if="data" class="tn-float" @click="selector?.fit(data.bounds)"><DeskIcon name="focus" />选区</button>
        <LayerPicker>
          <label><input type="checkbox" v-model="grid" />分块网格</label>
          <label><input type="checkbox" v-model="imagery" :disabled="!data" />快照影像</label>
          <label><input type="checkbox" v-model="showRoute" />巡查路线</label>
          <label><input type="checkbox" v-model="both" :disabled="!showRoute" />叠加两条路线</label>
        </LayerPicker>
      </div>
      <div class="tn-float tn-legend">
        <template v-if="data">
          <span><i class="tn-dot white"></i>起点 {{ start?.id ?? '待选' }}</span>
          <span v-if="showRoute"><i class="tn-dot"></i>{{ both ? '例行巡查' : current?.name }}</span>
          <span v-if="both && showRoute" class="tn-amber">┄ 到期复查</span>
          <span v-if="deferred.length" class="tn-amber">顺延 {{ deferred.length }}</span>
          <span v-if="available.length < data.cells.length">缺失 {{ data.cells.length - available.length }}</span>
        </template>
        <template v-else><DeskIcon name="area" />{{ busy ? '正在获取固定选区' : '拖动和缩放地图确定选区' }}</template>
      </div>
    </template>

    <template #summary>
      <DeskIcon name="route" />
      <strong>{{ current?.review ? reviewLabel : '例行巡查' }}</strong>
      <template v-if="current?.result && ids.length">
        <span>覆盖 {{ visits.length }}/{{ current.review ? reviewPoints.length : ids.length }}</span>
        <span>{{ current.result.minutes.toFixed(1) }} min</span>
        <span class="tn-amber" v-if="deferred.length">顺延 {{ deferred.length }} 处</span>
      </template>
      <span v-else>{{ !data ? '待固定选区' : !start ? '待设置起点' : !ids.length ? '待添加检查点' : '请检查速度和时限' }}</span>
    </template>
    <template #fold>
      <div class="tn-fold-body">
        <div class="tn-line">
          <strong>到期复查 · 策略对比</strong>
          <span class="tn-muted">每处 1 min · 含返程</span>
        </div>
        <div class="tn-pair">
          <label>速度 km/h<input type="number" v-model.number="speed" min="0.1" step="0.1" :disabled="locked" /></label>
          <label>时限 min<input type="number" v-model.number="budget" min="1" :disabled="locked" /></label>
        </div>
        <p v-if="!validParams" class="tn-amber">请填写大于零的速度和时限。</p>
        <template v-else-if="comparisons">
          <button class="tn-strategy" v-for="item in comparisons" :key="item.order"
            :aria-pressed="reviewOrder === item.order" :disabled="locked && item.order !== reviewOrder"
            @click="reviewOrder = item.order; routine = false">
            <span>{{ item.label }}</span><span>覆盖 {{ item.result.visited.length }}/{{ reviewPoints.length }}</span>
            <span>{{ item.result.distance.toFixed(0) }} m</span><span>{{ item.result.minutes.toFixed(1) }} min</span>
            <span class="tn-amber">顺延 {{ item.result.deferred.length }} 处</span>
          </button>
        </template>
        <p v-else class="tn-muted">设置起点并标记到期检查点后可对比方案。</p>
      </div>
    </template>

    <header class="tn-section">
      <div class="tn-line">
        <h2>{{ configuring ? '巡查选区' : version === 2 ? '设施清单' : '检查点清单' }}</h2>
        <button v-if="data && configuring" @click="configuring = false">返回清单</button>
        <button v-else-if="data && version === 2" @click="showLibrary">选区设施 {{ visibleFacilities.length }}</button>
      </div>
      <p v-if="data" class="tn-muted">{{ data.rows }} 行 × {{ data.cols }} 列 · 可用 {{ available.length }}/{{ data.cells.length }} 格 ·
        {{ capturedClassification ? '地表识别' : '卫星影像' }}</p>
    </header>
    <p v-if="error" class="tn-error" role="alert">{{ error }}</p>
    <div class="tn-scroll">
      <form v-if="configuring" class="tn-section tn-stack" @submit.prevent="capture(false)">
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
        <p class="tn-muted" v-if="data">{{ version === 2 ? '保留新范围内可用的原设施，移除范围外与缺失格内的检查点。' : '重新取图将切换到设施模式，清空旧格心检查点。' }}</p>
        <div v-if="bounds" class="tn-coords">
          <span>西北　{{ bounds.north.toFixed(6) }}, {{ bounds.west.toFixed(6) }}</span>
          <span>东南　{{ bounds.south.toFixed(6) }}, {{ bounds.east.toFixed(6) }}</span>
        </div>
      </form>
      <template v-else-if="data">
        <div class="tn-section tn-stack">
          <div class="tn-segments">
            <button :aria-pressed="!current?.review" @click="routine = true">例行巡查 {{ ids.length }}</button>
            <button :aria-pressed="!!current?.review" @click="routine = false" :disabled="!reviewPoints.length">到期复查 {{ reviewPoints.length }}</button>
          </div>
          <div class="tn-line"><strong>{{ start ? '起点 · 格 ' + start.id : '起点待选' }}</strong>
            <button @click="expanded = true">{{ speed }} km/h · {{ budget }} min</button>
          </div>
          <p v-if="!locked" class="tn-muted">{{ toolHint }}</p>
          <p v-else class="tn-muted">查看检查点可回填结果。到期清单随复查日期更新。</p>
        </div>
        <ul ref="pointList" class="tn-list">
          <li v-for="id in displayIds" :key="id">
            <button :data-point="id" :disabled="busy || savingResult" :aria-pressed="activePoint === id"
              :aria-label="'查看' + pointLabel(id) + (version === 2 ? ' F-' + id : '')" @click="inspect(id)">
              <span class="tn-order" :class="{ later: deferred.includes(id) }">{{ visits.includes(id) ? visits.indexOf(id) + 1 : deferred.includes(id) ? '延' : '·' }}</span>
              <span class="tn-identity">
                <strong>{{ pointInfo[id]?.name || (version === 2 ? '设施 F-' + id : '检查点 ' + id) }}</strong>
                <small>{{ version === 2 ? 'F-' + id + ' · ' : '' }}格 {{ gridOf(id) }} {{ results[id]?.status || '' }}</small>
              </span>
              <small :class="{ 'tn-amber': deferred.includes(id) }">{{ deferred.includes(id) ? '时限顺延' : reviewPoints.includes(id) ? '到期' : '例行' }}</small>
            </button>
          </li>
        </ul>
        <p class="tn-section tn-muted" v-if="!ids.length">{{ version === 2 ? '从设施库复用已有设施，或在地图上点击位置登记。' : '点击格子加入检查点。' }}</p>
      </template>
      <p class="tn-section tn-muted" v-else-if="busy">正在恢复任务…</p>
    </div>

    <div class="tn-drawer" v-show="picker || activeInfo">
        <FacilityPicker v-if="picker" :facilities="pickerFacilities" :selected-ids="ids"
          :cell-id="picker.cell" :position="picker.position" :readonly="locked" :busy="busy"
          :error="pickerError" @create="registerFacility" @add="addFacility" @view="openDetails"
          @close="picker = null" @show-all="showLibrary" />
        <header v-if="activePoint && activeInfo">
          <h3 ref="detailHeading" tabindex="-1">{{ version === 2 ? '设施 F-' + activePoint : '检查点' }} · {{ gridOf(activePoint) }} 号格</h3>
          <button type="button" class="close-detail" aria-label="关闭检查点详情"
            @click="closeDetails">收起</button>
        </header>
        <template v-if="activeInfo && locked">
          <strong>{{ activeInfo.name || '未命名检查点' }}</strong>
          <h4>检查事项</h4><p class="notes">{{ activeInfo.items || '尚未填写' }}</p>
        </template>
        <KeepAlive v-if="locked">
          <PointResultForm v-if="activePoint && activeInfo" :key="activePoint" :point="activePoint" :saved="results[activePoint]"
            :saving="savingResult" :error="resultError" @submit="saveResult" />
        </KeepAlive>
        <template v-if="activePoint && activeInfo && !locked">
          <label>{{ version === 2 ? '本次任务显示名' : '检查点名称' }}<input v-model="activeInfo.name" maxlength="60" placeholder="例如：东门照明" /></label>
          <label>{{ version === 2 ? '本次检查事项' : '检查事项' }}<textarea v-model="activeInfo.items" rows="3" maxlength="2000"
            placeholder="可逐行填写检查内容"></textarea></label>
          <button v-if="version === 2" type="button" @click="toggleDue(activePoint)">
            {{ due.includes(activePoint) ? '取消此设施到期标记' : '标记此设施到期' }}
          </button>
          <button type="button" class="remove" @click="removePoint(activePoint)">从本次任务移除</button>
          <small>保存任务后可回填巡查结果。</small>
        </template>
    </div>
    <footer v-if="data" class="tn-section tn-stack">
      <p v-if="feedback" role="status" class="tn-muted">{{ feedback }}</p>
      <div class="tn-line" v-if="current?.result && ids.length">
        <strong>{{ current.result.distance.toFixed(0) }} m · {{ current.result.minutes.toFixed(1) }} min</strong>
        <button @click="expanded = !expanded">策略对比 <DeskIcon name="up" /></button>
      </div>
      <router-link v-if="locked" class="tn-outline" to="/dashboard/history">返回历史记录</router-link>
      <button v-else-if="!configuring && version === 2" class="tn-outline" :disabled="busy" @click="showLibrary">
        <DeskIcon name="plus" />从设施库添加
      </button>
    </footer>
  </WorkbenchShell>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { runs, requestError } from './inspectionHistory'
import PointResultForm from './PointResultForm.vue'
import { useInspectionDay, type PointResult } from './inspectionResults'
import axios from 'axios'
import WorkbenchShell from './WorkbenchShell.vue'
import DeskIcon from './DeskIcon.vue'
import LayerPicker from './LayerPicker.vue'
import { accountHeaders } from './terrainService'
import InspectionMap from './InspectionMap.vue'
import FacilityPicker from './FacilityPicker.vue'
import { containingCell, facilityStop, locateFacilities, type Facility, type Bounds, type Snapshot, type LocatedFacility } from './facilities'
import { plan, type Cell, type Position, type ReviewOrder } from './inspectionPlan'

interface PointInfo { name: string; items: string }
interface SavedRun {
  version: 1 | 2; name: string; snapshot: Snapshot; start: number; points: number[]
  facilities?: Facility[]
  due: number[]; speed: number; budget: number; classified: boolean
  pointInfo?: Record<number, PointInfo>
  reviewOrder?: ReviewOrder
}
const route = useRoute(), router = useRouter()
const runId = String(route.query.run || route.query.copy || '')
const locked = Boolean(route.query.run)
const taskName = ref('双任务巡查')
const shell = ref<InstanceType<typeof WorkbenchShell> | null>(null)
const expanded = ref(false), configuring = ref(!runId), routine = ref(false)
const grid = ref(true), showRoute = ref(true), both = ref(false), imagery = ref(true)
const pendingBounds = ref<Bounds | null>(null)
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
let saveId = crypto.randomUUID()
const selector = ref<InstanceType<typeof InspectionMap> | null>(null)
const bounds = ref<(Bounds & { zoom: number }) | null>(null)
const rows = ref(3), cols = ref(5), speed = ref(4), budget = ref(20)
const classify = ref(false), busy = ref(false), error = ref(''), feedback = ref('')
const data = shallowRef<Snapshot | null>(null)
const version = ref<1 | 2>(2)
const facilities = shallowRef<Facility[]>([])
const located = computed(() => locateFacilities(facilities.value, data.value))
const visibleFacilities = computed(() => [...located.value.values()].filter(entry => !entry.cell.missing))
const picker = ref<{ cell: number | null; position: Position | null } | null>(null)
const pickerError = ref('')
const pickerFacilities = computed(() => visibleFacilities.value
  .filter(entry => !picker.value?.cell || entry.cell.id === picker.value.cell).map(entry => entry.facility))
function gridOf(id: number) { return version.value === 1 ? id : located.value.get(id)?.cell.id }
function stopOf(id: number) {
  return version.value === 1 ? data.value!.cells[id - 1]! : facilityStop(located.value.get(id)!.facility)
}
function showLibrary() {
  configuring.value = false
  shell.value?.showPanel()
  pickerError.value = ''
  activePoint.value = null
  picker.value = { cell: null, position: null }
}
const mapTools = [
  { value: 'start', label: '设置起点', hint: '点击可用格设置共同起点。' },
  { value: 'point', label: '添加检查点', hint: '点击空格添加检查点，点击已有点查看详情。' },
  { value: 'due', label: '标记到期', hint: '点格子标记到期，再点取消；新格子会加入检查点。' },
] as const
type MapTool = typeof mapTools[number]['value']
const tool = ref<MapTool>('start')
const toolHint = computed(() => {
  if (version.value === 2 && tool.value === 'point') return '点设施查看详情，点地图位置登记或选择同格设施。'
  if (version.value === 2 && tool.value === 'due') return '点设施标记到期；同格多处可在详情中分别标记。'
  return mapTools.find(mode => mode.value === tool.value)?.hint
})
function chooseTool(mode: MapTool) {
  configuring.value = false
  tool.value = mode
  activePoint.value = null
  picker.value = null
  feedback.value = ''
}
const start = shallowRef<Cell | null>(null)
const ids = ref<number[]>([]), due = ref<number[]>([])
const reviewOrder = ref<ReviewOrder>('entered')
const results = ref<Record<number, PointResult>>({})
const savingResult = ref(false), resultError = ref('')
const today = useInspectionDay()
const reviewPoints = computed(() => ids.value.filter(id => {
  const r = results.value[id]
  return r ? Boolean(r.reviewDate && r.reviewDate <= today.value) : due.value.includes(id)
}))
async function saveResult(value: PointResult) {
  if (!locked || savingResult.value) return
  savingResult.value = true
  resultError.value = ''
  try {
    const { data: result } = await runs.put<PointResult>(runId + '/results/' + value.point, value)
    results.value[result.point] = result
  } catch (err) { resultError.value = requestError(err) }
  finally { savingResult.value = false }
}
const pointInfo = ref<Record<number, PointInfo>>({})
const activePoint = ref<number | null>(null)
const activeInfo = computed(() => activePoint.value === null ? undefined : pointInfo.value[activePoint.value])
const detailHeading = ref<HTMLElement | null>(null)
const pointList = ref<HTMLUListElement | null>(null)
function openDetails(id: number) {
  configuring.value = false
  shell.value?.showPanel()
  picker.value = null
  activePoint.value = id
  resultError.value = ''
  nextTick(() => detailHeading.value?.focus({ preventScroll: true }))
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
function pointLabel(id: number) {
  const name = pointInfo.value[id]?.name.trim() || (version.value === 2 ? located.value.get(id)?.facility.name : '')
  const cell = gridOf(id)
  return name ? name + '（' + cell + '号格）' : cell + '号格'
}
function removePoint(id: number) {
  ids.value = ids.value.filter(point => point !== id)
  due.value = due.value.filter(point => point !== id)
  delete pointInfo.value[id]
  activePoint.value = null
}
const available = computed(() => data.value?.cells.filter(c => !c.missing) ?? [])
const validSpeed = computed(() => Number.isFinite(speed.value) && speed.value > 0)
const validParams = computed(() => validSpeed.value &&
  Number.isFinite(budget.value) && budget.value > 0)
const reviewChoices = [
  { order: 'entered', label: '按录入顺序' },
  { order: 'nearest', label: '就近巡查' },
] as const
const comparisons = computed(() => {
  const origin = start.value, snap = data.value
  if (!origin || !snap || !validParams.value) return null
  const stops = reviewPoints.value.map(stopOf)
  return reviewChoices.map(choice => ({
    ...choice, result: plan(origin, stops, speed.value, budget.value, choice.order),
  }))
})
const plans = computed(() => {
  if (!start.value || !data.value) return []
  const ordered = ids.value.map(stopOf)
  return [
    { name: '例行巡查', description: '按录入顺序访问全部检查点', color: '#54ead6', review: false,
      result: validSpeed.value ? plan(start.value, ordered, speed.value) : null },
    { name: '到期复查', description: '按所选策略，在时限内复查到期点', color: both.value ? '#ffbc63' : '#54ead6', review: true,
      result: comparisons.value?.find(entry => entry.order === reviewOrder.value)?.result ?? null },
  ]
})
const selectedCells = computed(() => new Set(ids.value.map(gridOf).filter((n): n is number => n !== undefined)))
const dueCells = computed(() => new Set(reviewPoints.value.map(gridOf).filter((n): n is number => n !== undefined)))
const current = computed(() => plans.value[reviewPoints.value.length && !routine.value ? 1 : 0])
const reviewLabel = computed(() => reviewChoices.find(c => c.order === reviewOrder.value)?.label)
const visits = computed(() => current.value?.result?.visited.map(p => p.id) ?? [])
const deferred = computed(() => current.value?.result?.deferred.map(p => p.id) ?? [])
const displayIds = computed(() => [...new Set([...visits.value, ...deferred.value, ...ids.value])])
const routes = computed(() => !showRoute.value ? [] : plans.value.flatMap(p =>
  (both.value || p === current.value) && p.result?.visited.length
    ? [{ route: p.result.route, color: p.color, review: p.review }] : []))
let controller: AbortController | undefined
onMounted(async () => {
  if (!runId) return
  busy.value = true
  controller = new AbortController()
  try {
    const options = { signal: controller.signal }
    const [{ data: r }, { data: savedResults }] = await Promise.all([
      runs.get<SavedRun>(runId, options), runs.get<PointResult[]>(runId + '/results', options),
    ])
    if (r.version !== 1 && r.version !== 2) throw new Error('未知任务版本')
    version.value = r.version
    facilities.value = r.version === 2 && !locked ? (await runs.get<Facility[]>('facilities', options)).data : r.facilities ?? []
    rows.value = r.snapshot.rows
    cols.value = r.snapshot.cols
    data.value = r.snapshot
    start.value = r.snapshot.cells[r.start - 1]!
    ids.value = r.points
    pointInfo.value = Object.fromEntries(r.points.map(id => {
      const f = located.value.get(id)?.facility
      return [id, r.pointInfo?.[id] ?? { name: f?.name ?? '', items: f?.items ?? '' }]
    }))
    due.value = r.due
    results.value = Object.fromEntries(savedResults.map(item => [item.point, item]))
    if (!locked) {
      due.value = [...reviewPoints.value]
      results.value = {}
    }
    speed.value = r.speed
    budget.value = r.budget
    reviewOrder.value = r.reviewOrder ?? 'entered'
    classify.value = r.classified
    capturedClassification.value = r.classified
    taskName.value = locked ? r.name : r.name.slice(0, 195) + '（副本）'
    feedback.value = locked ? '已恢复保存时的地图和任务参数。' : '副本可调整，保存后将新增一条记录。'
    tool.value = 'point'
    const focusPoint = Number(route.query.point)
    if (locked && ids.value.includes(focusPoint)) activePoint.value = focusPoint
    const b = r.snapshot.bounds
    selector.value?.fit(b)
  } catch (err) { error.value = requestError(err) }
  finally { busy.value = false }
})

async function save() {
  if (!data.value || !start.value || busy.value || locked || !validParams.value || !ids.value.length) return
  busy.value = true
  error.value = ''
  const record: SavedRun = { version: version.value, name: taskName.value, snapshot: data.value,
    facilities: version.value === 2 ? ids.value.map(id => located.value.get(id)!.facility) : undefined,
    start: start.value.id, points: ids.value, due: due.value, speed: speed.value,
    budget: budget.value, reviewOrder: reviewOrder.value,
    classified: capturedClassification.value, pointInfo: pointInfo.value }
  try {
    await runs.post('', { id: saveId, name: taskName.value, record })
    await router.replace({ name: 'map-analysis', query: { run: saveId } })
  } catch (err) {
    if (axios.isAxiosError(err) && err.response?.status === 409) saveId = crypto.randomUUID()
    error.value = requestError(err)
  } finally { busy.value = false }
}
const capturedClassification = ref(false)
async function capture(sameRegion: boolean) {
  if (!bounds.value || busy.value || locked) return
  if (![rows.value, cols.value].every(n => Number.isInteger(n) && n >= 1 && n <= 24)) {
    error.value = '行列数须为 1 至 24 的整数。'
    return
  }
  const request = { ...bounds.value, rows: rows.value, cols: cols.value, classify: classify.value }
  if (sameRegion && data.value) Object.assign(request, data.value.bounds, { zoom: data.value.zoom ?? request.zoom })
  pendingBounds.value = request
  busy.value = true
  error.value = ''
  controller = new AbortController()
  try {
    const base = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000'
    const [result, registry] = await Promise.all([
      axios.post<Snapshot>(base + '/api/inspection_snapshot', request, {
        signal: controller.signal, timeout: 480000,
        headers: { ...accountHeaders(), 'X-Session-Token': localStorage.getItem('terrainav_session_token') || '' },
      }),
      runs.get<Facility[]>('facilities', { signal: controller.signal }),
    ])
    const next = { ...result.data, zoom: request.zoom }
    const nextLocations = locateFacilities(registry.data, next)
    const keep = version.value === 2 ? ids.value.filter(id => {
      const entry = nextLocations.get(id)
      return entry && !entry.cell.missing
    }) : []
    const origin = start.value ? containingCell(next.cells, ...start.value.center) : null
    start.value = origin && !origin.missing ? origin : null
    pointInfo.value = Object.fromEntries(keep.map(id => [id, pointInfo.value[id]!]))
    due.value = due.value.filter(id => keep.includes(id))
    ids.value = keep
    activePoint.value = null
    picker.value = null
    version.value = 2
    facilities.value = registry.data
    tool.value = start.value ? 'point' : 'start'
    feedback.value = ''
    data.value = next
    configuring.value = false
    selector.value?.fit(next.bounds)
    shell.value?.hidePanel()
    capturedClassification.value = request.classify
  } catch (err) {
    error.value = axios.isAxiosError(err) ? err.response?.data?.error || err.message : '获取选区失败'
  } finally { busy.value = false; pendingBounds.value = null }
}

function addFacility(id: number) {
  const entry = located.value.get(id)
  if (locked || !entry || entry.cell.missing) return
  if (!ids.value.includes(id)) {
    ids.value.push(id)
    pointInfo.value[id] = { name: entry.facility.name, items: entry.facility.items }
  }
  openDetails(id)
}

let lastRegistration = { signature: '', key: '' }
async function registerFacility(name: string, items: string) {
  const position = picker.value?.position
  if (!position || busy.value || locked) return
  const payload = { name, items, lat: position[0], lng: position[1] }
  const signature = JSON.stringify(payload)
  if (lastRegistration.signature !== signature) lastRegistration = { signature, key: crypto.randomUUID() }
  busy.value = true
  pickerError.value = ''
  try {
    const { data: f } = await runs.post<Facility>('facilities', { ...payload, requestId: lastRegistration.key })
    facilities.value = [...facilities.value.filter(old => old.id !== f.id), f]
    addFacility(f.id)
    lastRegistration.signature = ''
  } catch (err) { pickerError.value = requestError(err) }
  finally { busy.value = false }
}

function toggleDue(id: number) {
  due.value = due.value.includes(id) ? due.value.filter(point => point !== id) : [...due.value, id]
  feedback.value = pointLabel(id) + (due.value.includes(id) ? '已标记到期。' : '已取消到期标记。')
}
function selectMarker(entry: LocatedFacility) {
  if (busy.value || savingResult.value) return
  const { facility: f, cell } = entry
  if (!locked && tool.value === 'start') return select(cell, [f.lat, f.lng])
  if (ids.value.includes(f.id)) {
    openDetails(f.id)
    if (!locked && tool.value === 'due') toggleDue(f.id)
  } else select(cell, [f.lat, f.lng])
}
function select(cell: Cell, position: Position) {
  if (busy.value || savingResult.value) return
  if (version.value === 2 && data.value) cell = containingCell(data.value.cells, ...position) ?? cell
  resultError.value = ''
  feedback.value = '格 ' + cell.id + ' · ' + (cell.cover ?? '无地表分类') + ' · ' +
    (cell.elevation_m === null ? '高程缺失' : cell.elevation_m + ' m')
  if (cell.missing) { feedback.value += ' · ' + cell.missing; return }
  if (version.value === 2 && (locked || tool.value !== 'start')) {
    activePoint.value = null
    pickerError.value = ''
    configuring.value = false
    shell.value?.showPanel()
    picker.value = { cell: cell.id, position: locked ? null : position }
    return
  }
  if (locked) {
    if (ids.value.includes(cell.id)) openDetails(cell.id)
  } else if (tool.value === 'start') {
    start.value = cell
    tool.value = 'point'
    feedback.value = cell.id + ' 号格已设为共同起点。'
  } else {
    if (!ids.value.includes(cell.id)) ids.value.push(cell.id)
    pointInfo.value[cell.id] ??= { name: '', items: '' }
    if (tool.value === 'due') {
      due.value = due.value.includes(cell.id) ? due.value.filter(id => id !== cell.id) : [...due.value, cell.id]
      activePoint.value = null
      feedback.value = pointLabel(cell.id) + (due.value.includes(cell.id) ? '已标记到期。' : '已取消到期标记。')
    } else openDetails(cell.id)
  }
}

onBeforeUnmount(() => controller?.abort())
</script>
