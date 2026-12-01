<template>
  <section class="workspace" @keydown.esc="handleEscape">
    <form v-if="!locked" class="toolbar" @submit.prevent="capture">
      <label>行 <input type="number" v-model.number="rows" min="1" max="24" required></label>
      <label>列 <input type="number" v-model.number="cols" min="1" max="24" required></label>
      <label><input type="checkbox" v-model="classify"> 地表识别（使用已连接模型）</label>
      <button :disabled="busy || !bounds">{{ busy ? '正在获取选区…' : '固定当前视野并分析' }}</button>
      <router-link to="/dashboard/terrain-analysis">原版分析与模型配置</router-link>
    </form>
    <div v-if="locked" class="toolbar">
      <strong>{{ taskName }} · 历史记录</strong>
      <router-link v-if="data" :to="{ name: 'map-analysis', query: { copy: runId } }">复制并调整</router-link>
      <router-link to="/dashboard/history">返回历史记录</router-link>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="!locked" class="map-tools" role="group" aria-label="地图操作">
      <button v-for="mode in mapTools" :key="mode.value" type="button"
        :aria-pressed="tool === mode.value" :disabled="!data || busy"
        @click="chooseTool(mode.value)">{{ mode.label }}</button>
      <span class="mode-hint" role="status">{{ data ? toolHint : '固定当前视野后可操作网格。' }}</span>
    </div>
    <div class="map-workbench">
      <div class="map">
        <MapSelector ref="selector" :grid-rows="0" :grid-cols="0" :editable="false"
          @update:bounds="bounds = $event" />
      </div>
      <aside class="point-sheet" :aria-label="activeInfo ? '检查点详情' : '检查点列表'">
        <header v-if="activePoint && activeInfo">
          <h3 ref="detailHeading" tabindex="-1">检查点 · {{ activePoint }} 号格</h3>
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
          <label>检查点名称<input v-model="activeInfo.name" maxlength="60" placeholder="例如：东门照明" /></label>
          <label>检查事项<textarea v-model="activeInfo.items" rows="3" maxlength="2000"
            placeholder="可逐行填写检查内容"></textarea></label>
          <button type="button" class="remove" @click="removePoint(activePoint)">从本次任务移除</button>
          <small>保存任务后可回填巡查结果。</small>
        </template>
        <template v-if="!activeInfo">
          <header><h3>检查点列表</h3><span>{{ ids.length }} 个</span></header>
          <p v-if="!ids.length" class="empty-points">添加检查点后，可在这里查看名称与事项。</p>
          <ul v-else ref="pointList" class="point-list">
            <li v-for="id in ids" :key="id">
              <button type="button" :data-point="id" :disabled="busy || savingResult"
                :aria-label="'查看' + pointLabel(id)" @click="openDetails(id)">
                <span>{{ pointLabel(id) }}</span><small v-if="reviewPoints.includes(id)">到期</small>
              </button>
            </li>
          </ul>
        </template>
      </aside>
    </div>
    <template v-if="data">
      <p>固定选区 {{ data.rows }} × {{ data.cols }} 格，数据可用 {{ available.length }}/{{ data.cells.length }}，
        高程有效 {{ data.cells.filter(c => c.elevation_m !== null).length }}/{{ data.cells.length }}。
        灰色格表示缺失，可点击查看原因。重新固定视野将重置点位。</p>
      <div class="toolbar">
        <label>巡查速度（km/h）<input type="number" v-model.number="speed" min="0.1" step="0.1" :disabled="locked"></label>
      </div>
      <p v-if="feedback" role="status">{{ feedback }}</p>
      <p>共同起点 {{ start?.id ?? '待选择' }} · 检查点顺序 {{ ids.map(pointLabel).join(' → ') || '待选择' }}</p>
      <p class="due-points">本任务复查清单 · {{ reviewPoints.map(pointLabel).join('、') || '暂无到期点' }}</p>
      <p v-if="!validParams" role="alert">请输入大于零的速度和复查时限。</p>
      <div v-if="plans.length" class="plans">
        <article v-for="p in plans" :key="p.name" :style="{ borderColor: p.color }">
          <h3>{{ p.name }}</h3>
          <p>{{ p.description }}</p>
          <label v-if="p.review" class="budget">复查时限（分钟）
            <input type="number" v-model.number="budget" min="1" :disabled="locked" />
          </label>
          <template v-if="p.review && comparisons">
            <table class="comparison">
              <caption>同一时限下的复查方案</caption>
              <thead><tr><th>访问策略</th><th>计划覆盖</th><th>往返里程</th><th>预计用时</th></tr></thead>
              <tbody><tr v-for="entry in comparisons" :key="entry.order">
                <th scope="row">{{ entry.label }}</th>
                <td>{{ entry.result.visited.length }}/{{ reviewPoints.length }}</td>
                <td>{{ (entry.result.distance / 1000).toFixed(3) }} km</td>
                <td>{{ entry.result.minutes.toFixed(1) }} 分钟</td>
              </tr></tbody>
            </table>
            <label>复查路线策略
              <select v-model="reviewOrder" :disabled="locked">
                <option v-for="entry in comparisons" :key="entry.order" :value="entry.order">{{ entry.label }}</option>
              </select>
            </label>
          </template>
          <template v-if="p.result">
            <dl class="metrics">
              <div><dt>预计用时</dt><dd>{{ p.result.minutes.toFixed(1) }} 分钟</dd></div>
              <div><dt>往返里程</dt><dd>{{ (p.result.distance / 1000).toFixed(3) }} km</dd></div>
            </dl>
            <p>计划覆盖 {{ p.result.visited.length }}/{{ p.result.visited.length + p.result.deferred.length }} 点</p>
            <p>访问顺序 {{ p.result.visited.map(c => pointLabel(c.id)).join(' → ') || '无' }}</p>
            <p v-if="p.result.deferred.length">超时顺延 {{ p.result.deferred.map(c => pointLabel(c.id)).join('、') }}</p>
          </template>
        </article>
      </div>
      <small>里程为相邻格心经纬度间的地表直线距离之和，包含返回起点。时间按匀速及每点停留 1 分钟估算。</small>
      <form v-if="!locked" class="toolbar" @submit.prevent="save">
        <label>任务名称 <input v-model.trim="taskName" required maxlength="200" /></label>
        <button :disabled="busy || !start || !ids.length || !validParams">保存到历史记录</button>
      </form>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { runs, requestError } from './inspectionHistory'
import PointResultForm from './PointResultForm.vue'
import { useInspectionDay, type PointResult } from './inspectionResults'
import L from 'leaflet'
import axios from 'axios'
import MapSelector from './MapSelector.vue'
import { plan, type Cell, type ReviewOrder } from './inspectionPlan'

interface Bounds { north: number; south: number; east: number; west: number }
interface Snapshot { bounds: Bounds; rows: number; cols: number; cells: Cell[]; image: string }
interface PointInfo { name: string; items: string }
interface SavedRun {
  version: 1; name: string; snapshot: Snapshot; start: number; points: number[]
  due: number[]; speed: number; budget: number; classified: boolean
  pointInfo?: Record<number, PointInfo>
  reviewOrder?: ReviewOrder
}
const route = useRoute(), router = useRouter()
const runId = String(route.query.run || route.query.copy || '')
const locked = Boolean(route.query.run)
const taskName = ref('双任务巡查')
let saveId = crypto.randomUUID()
const selector = ref<InstanceType<typeof MapSelector> | null>(null)
const bounds = ref<(Bounds & { zoom: number }) | null>(null)
const rows = ref(4), cols = ref(4), speed = ref(4), budget = ref(20)
const classify = ref(false), busy = ref(false), error = ref(''), feedback = ref('')
const data = shallowRef<Snapshot | null>(null)
const mapTools = [
  { value: 'start', label: '设置起点', hint: '点击可用格设置共同起点。' },
  { value: 'point', label: '添加或查看检查点', hint: '点击空格添加检查点，点击已有点查看详情。' },
  { value: 'due', label: '标记到期', hint: '点格子标记到期，再点取消；新格子会加入检查点。' },
] as const
type MapTool = typeof mapTools[number]['value']
const tool = ref<MapTool>('start')
const toolHint = computed(() => mapTools.find(mode => mode.value === tool.value)?.hint)
function chooseTool(mode: MapTool) {
  tool.value = mode
  activePoint.value = null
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
  const name = pointInfo.value[id]?.name.trim()
  return name ? name + '（' + id + '号格）' : id + '号格'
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
  const stops = reviewPoints.value.map(id => snap.cells[id - 1]!)
  return reviewChoices.map(choice => ({
    ...choice, result: plan(origin, stops, speed.value, budget.value, choice.order),
  }))
})
const plans = computed(() => {
  if (!start.value || !data.value) return []
  const cells = data.value.cells
  const ordered = ids.value.map(id => cells[id - 1]!)
  return [
    { name: '例行巡查', description: '按录入顺序访问全部检查点', color: '#075e99', review: false,
      result: validSpeed.value ? plan(start.value, ordered, speed.value) : null },
    { name: '到期复查', description: '按所选策略，在时限内复查到期点', color: '#a74800', review: true,
      result: comparisons.value?.find(entry => entry.order === reviewOrder.value)?.result ?? null },
  ]
})
let overlay: L.LayerGroup | undefined
let imagery: L.ImageOverlay | undefined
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
    if (r.version !== 1) throw new Error('未知任务版本')
    rows.value = r.snapshot.rows
    cols.value = r.snapshot.cols
    data.value = r.snapshot
    start.value = r.snapshot.cells[r.start - 1]!
    ids.value = r.points
    pointInfo.value = Object.fromEntries(r.points.map(id => [id, r.pointInfo?.[id] ?? { name: '', items: '' }]))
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
    selector.value?.getMap()?.fitBounds([[b.south, b.west], [b.north, b.east]], { animate: false })
  } catch (err) { error.value = requestError(err) }
  finally { busy.value = false }
})

async function save() {
  if (!data.value || !start.value || busy.value || locked || !validParams.value || !ids.value.length) return
  busy.value = true
  error.value = ''
  const record: SavedRun = { version: 1, name: taskName.value, snapshot: data.value,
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
async function capture() {
  if (!bounds.value || busy.value) return
  const request = { ...bounds.value, rows: rows.value, cols: cols.value, classify: classify.value }
  busy.value = true
  error.value = ''
  controller = new AbortController()
  try {
    const base = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000'
    const result = await axios.post<Snapshot>(base + '/api/inspection_snapshot', request, {
      signal: controller.signal, timeout: 480000,
      headers: { 'X-Session-Token': localStorage.getItem('terrainav_session_token') || '' },
    })
    start.value = null
    ids.value = []
    pointInfo.value = {}
    activePoint.value = null
    due.value = []
    tool.value = 'start'
    feedback.value = ''
    data.value = result.data
    capturedClassification.value = request.classify
  } catch (err) {
    error.value = axios.isAxiosError(err) ? err.response?.data?.error || err.message : '获取选区失败'
  } finally { busy.value = false }
}

function select(cell: Cell) {
  if (busy.value || savingResult.value) return
  resultError.value = ''
  feedback.value = '格 ' + cell.id + ' · ' + (cell.cover ?? '无地表分类') + ' · ' +
    (cell.elevation_m === null ? '高程缺失' : cell.elevation_m + ' m')
  if (cell.missing) { feedback.value += ' · ' + cell.missing; return }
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

watch(data, snap => {
  const map = selector.value?.getMap()
  if (!map || !snap) return
  imagery?.remove()
  const b = snap.bounds
  imagery = L.imageOverlay(snap.image, [[b.south, b.west], [b.north, b.east]]).addTo(map)
})

watch([data, plans, ids, due, start], () => {
  const map = selector.value?.getMap()
  const snap = data.value
  if (!map || !snap) return
  overlay?.remove()
  overlay = L.layerGroup().addTo(map)
  for (const cell of snap.cells) {
    const selected = ids.value.includes(cell.id)
    const rect = L.rectangle([cell.nw, cell.se], { color: cell.missing ? '#525252' : '#1e6294',
      weight: 1, fillOpacity: cell.missing ? 0.85 : selected ? 0.35 : 0.04 }).addTo(overlay)
    const label = start.value?.id === cell.id ? '起点 ' : reviewPoints.value.includes(cell.id) ? '复查 ' : selected ? '巡查 ' : ''
    rect.bindTooltip(label + cell.id + (cell.missing ? ' 缺失' : ''), { permanent: true, direction: 'center' })
    rect.on('click', () => select(cell))
  }
  for (const [index, p] of plans.value.entries()) {
    if (p.result?.visited.length) L.polyline(p.result.route, { color: p.color, weight: index ? 3 : 5,
      dashArray: index ? '7 6' : undefined, interactive: false }).addTo(overlay)
  }
}, { deep: true })

onBeforeUnmount(() => { controller?.abort(); overlay?.remove(); imagery?.remove() })
</script>

<style scoped>
.workspace { display: grid; gap: .8rem; color: #19364a; }
.toolbar, .plans { display: flex; flex-wrap: wrap; align-items: center; gap: .8rem; }
.toolbar label { display: flex; align-items: center; gap: .35rem; }
input[type=number] { width: 4.5rem; }
input, select, button { padding: .4rem; }
button { cursor: pointer; }
.map-tools { display: flex; flex-wrap: wrap; gap: .4rem; align-items: center; }
.map-tools button, .close-detail {
  color: #23465b; background: white; border: 1px solid #aebfc9; border-radius: .4rem;
  padding: .45rem .8rem; font: inherit;
}
.map-tools button[aria-pressed=true] { background: #155478; border-color: #155478; color: white; font-weight: 600; }
.map-tools button:disabled { opacity: .55; cursor: default; }
.map-tools button:focus-visible, .point-sheet button:focus-visible { outline: 3px solid #167bab; outline-offset: 2px; }
.mode-hint, .empty-points, .point-sheet header span { color: #4c6373; font-size: .9rem; }
.mode-hint { margin-inline-start: .25rem; }
.map-workbench {
  display: grid; grid-template-columns: minmax(0, 1fr) clamp(14rem, 20vw, 18rem);
  gap: .7rem; height: clamp(400px, 55vh, 640px);
}
.map { min-width: 0; overflow: hidden; border-radius: .6rem; }
.point-sheet { min-width: 0; overflow: auto; overflow-wrap: anywhere; background: #f8fafc; border: 1px solid #cedae2; padding: 0 .85rem .85rem; border-radius: .6rem; }
.point-sheet header { display: flex; justify-content: space-between; align-items: center; gap: .4rem;
  position: sticky; top: 0; background: #f8fafc; padding: .5rem 0; z-index: 1; }
.close-detail { flex-shrink: 0; padding: .2rem .5rem; font-size: .9rem; }
.point-list { list-style: none; padding: 0; margin: 0; }
.point-list button { display: flex; align-items: center; justify-content: space-between; gap: .4rem; width: 100%;
  font: inherit; text-align: left; background: white; color: #19364a; border: 1px solid #cedae2; border-radius: .35rem;
  padding: .45rem .6rem; margin-top: .25rem; }
.point-list small { color: #874000; flex-shrink: 0; }
.point-sheet input, .point-sheet textarea { box-sizing: border-box; width: 100%; min-width: 0; }
@media (max-width: 900px) {
  .map-workbench { grid-template-columns: minmax(0, 1fr); height: auto; }
  .map { height: 400px; }
  .point-sheet { max-height: 20rem; }
}
.point-sheet h3, .point-sheet h4 { margin: .35rem 0; }
.point-sheet label { display: grid; gap: .25rem; margin: .45rem 0; }
.point-sheet textarea { resize: vertical; padding: .4rem; font: inherit; }
.notes { white-space: pre-wrap; overflow-wrap: anywhere; }
.remove { color: #873b28; }
.plans { align-items: stretch; }
.metrics { display: flex; flex-wrap: wrap; gap: 1.5rem; margin: .75rem 0; }
.metrics dt { color: #476271; font-size: .85rem; }
.metrics dd { font-weight: 650; margin: .2rem 0; }
.budget { display: inline-flex; align-items: center; gap: .5rem; margin-top: .4rem; }
.comparison { width: 100%; margin: .75rem 0; border-collapse: collapse; font-size: .9rem; }
.comparison caption { text-align: left; font-weight: 600; margin-bottom: .3rem; }
.comparison th, .comparison td { padding: .3rem; text-align: left; border-bottom: 1px solid #d6dfe4; }
.plans article { background: white; padding: 1rem; border-left: 4px solid; flex: 1; min-width: 14rem; }
p { margin: .35rem 0; }
[role=alert] { color: #943a15; }
</style>
