<template>
  <WorkbenchShell ref="shell" v-model:expanded="expanded" toggle="分析详情" panel-label="地形分析">
    <template #title>
      <input v-model.trim="taskName" aria-label="任务名称" maxlength="200" :disabled="!!region" placeholder="输入任务名称" />
    </template>
    <template #actions>
      <span class="tn-status">{{ result ? '分析完成' : busy ? '分析中' : session ? '已有会话' : '待连接模型' }}</span>
      <button v-if="result" class="tn-primary" @click="reset"><DeskIcon name="area" />重新选区</button>
      <button v-else class="tn-primary" :disabled="busy || !cells.length" @click="session ? submit() : settings()">
        <DeskIcon name="layers" />{{ busy ? percent + '%' : session ? '开始分析' : '连接模型' }}
      </button>
    </template>
    <template #rail>
      <button @click="overview"><DeskIcon name="area" />{{ region ? '全局' : '选区' }}</button>
      <button v-if="!region" @click="settings"><DeskIcon name="wave" />模型</button>
      <button :disabled="!result" :aria-pressed="expanded" @click="expanded = !expanded"><DeskIcon name="route" />路线</button>
    </template>

    <template #map>
      <TerrainMap ref="map" :tile-source="tileSource" :region="region" :cells="cells" :result="result"
        :original="result ? service + result.upload_url : ''" :start="start" :selected="selected?.id"
        :grid="grid" :heat="heat" :path="path" :mode="mode" :palette="palette" :opacity="opacity"
        :path-opacity="pathOpacity" :compare="compare" :contour="contour" :contour-opacity="contourOpacity"
        @bounds="viewport = $event" @select="choose" />
      <div class="tn-float tn-tools" v-if="result" role="group" aria-label="热图显示">
        <button v-for="view in modes" :key="view.id" :aria-pressed="heat && mode === view.id"
          @click="mode = view.id; heat = true">{{ view.label }}</button>
      </div>
      <div v-else class="tn-float tn-tools"><DeskIcon name="grid" />{{ rows }} 行 × {{ cols }} 列</div>
      <div class="tn-map-actions">
        <button class="tn-float" v-if="result" :aria-pressed="compare" @click="compare = !compare; heat = true">
          <DeskIcon name="split" />底图对照
        </button>
        <LayerPicker>
          <label><input type="checkbox" v-model="grid" />分块网格</label>
          <template v-if="result">
            <label><input type="checkbox" v-model="heat" />态势热图</label>
            <label v-if="heat">不透明度 {{ opacity }}%
              <input aria-label="热图不透明度" v-model.number="opacity" type="range" min="0" max="100" />
            </label>
            <label>色带<select v-model="palette"><option value="field">蓝绿黄红</option><option value="classic">经典绿黄红</option></select></label>
            <label><input type="checkbox" v-model="path" :disabled="!result.path_coords?.length" />规划路线</label>
            <label v-if="path">路线不透明度 {{ pathOpacity }}%<input type="range" min="0" max="100" v-model.number="pathOpacity" /></label>
          </template>
          <button class="tn-outline" :disabled="contourBusy || !viewport" @click="toggleContour">{{ contourBusy ? '正在取高程…' : contour ? '隐藏等高线' : '叠加地形等高线' }}</button>
          <label v-if="contour">等高线不透明度 {{ contourOpacity }}%<input type="range" min="0" max="100" v-model.number="contourOpacity" /></label>
        </LayerPicker>
      </div>
      <div class="tn-float tn-legend" v-if="result && heat">
        <div><strong>待核查分</strong><small>{{ mode === 'raw' ? '原始分值' : mode === 'lines' ? '每 10 分一线' : '趋势示意' }}</small></div>
        <div><div class="tn-band" :style="{ background: 'linear-gradient(90deg,' + bands[palette].join(',') + ')' }"></div>
          <div class="tn-ticks"><span v-for="v in [0,20,40,60,80,100]" :key="v">{{ v }}</span></div>
        </div>
        <span><i class="tn-hatch"></i>无分</span>
      </div>
      <div v-else class="tn-float tn-legend">
        <DeskIcon name="pin" />{{ region ? '固定选区 · 起点格 ' + start : '拖动地图选区，点击格子设置起点' }}
      </div>
    </template>

    <template #summary>
      <DeskIcon name="grid" />
      <template v-if="result">
        <strong class="tn-mint">判读完成</strong><span>有效 {{ valid.length }}/{{ cells.length }}</span>
        <span class="tn-amber" v-if="cells.length !== valid.length">缺失 {{ cells.length - valid.length }}</span>
        <span v-if="route.length">路径 {{ result.best_path_length.toFixed(1) }} 格</span>
        <span v-else class="tn-amber">未生成路线</span>
      </template>
      <template v-else-if="busy"><strong>{{ progress }}</strong><span>{{ percent }}%</span></template>
      <template v-else><strong>选区预览</strong><span>{{ cells.length }} 格</span><span>起点 {{ start }}</span></template>
    </template>
    <template #fold>
      <div class="tn-fold-body">
        <template v-if="result">
          <div class="tn-line">
            <strong>路径顺序</strong>
            <span class="tn-muted">{{ result.image_size.join(' × ') }} px · {{ elapsed }} s</span>
          </div>
          <p v-if="route.length" class="tn-path">{{ route.map(c => c.id).join(' → ') }}</p>
          <p v-else class="tn-amber">{{ cells[start - 1]?.missing ? '起点缺失，未生成路线。' : '没有可用的路径。' }}</p>
          <div class="tn-line">
            <span>最高 {{ highest }} · 均值 {{ average }}</span>
            <a :href="service + result.upload_url" target="_blank" rel="noopener" download>原图</a>
            <a :href="service + result.heatmap_url" target="_blank" rel="noopener" download>经典热图</a>
            <a v-if="result.pathmap_url" :href="service + result.pathmap_url" target="_blank" rel="noopener" download>路线图</a>
          </div>
          <small>以网格为单位计算直线距离，未校验现场通行条件。热图和路线分别导出为透明图。</small>
        </template>
        <p v-else>自西北向东逐行编号。提交后固定范围，返回结果只覆盖该次选区。</p>
      </div>
    </template>

    <p v-if="error" role="alert" class="tn-error">{{ error }}</p>
    <MapResultPanel v-if="result && selected" :result="result" :selected="selected" :start="start" :saved="saved"
      @select="choose" @focus="focus" @home="overview" @route="expanded = true; path = true; shell?.hidePanel()" />
    <template v-else>
      <header class="tn-section">
        <div class="tn-line"><h2>{{ busy ? '选区已固定' : '地形分析' }}</h2>
          <span class="tn-muted">{{ cells.length }} 个分块</span>
        </div>
        <p class="tn-muted">格 {{ start }} 出发 · 按行从西北向东编号</p>
      </header>
      <div class="tn-scroll">
        <fieldset class="tn-section tn-stack" :disabled="busy">
          <label>底图来源
            <select v-model="tileSource"><option value="esri">卫星影像 · Esri</option><option value="demcontour">等高线地形图</option></select>
          </label>
          <div class="tn-pair">
            <label>行<input type="number" min="1" max="24" v-model.number="rows" /></label>
            <label>列<input type="number" min="1" max="24" v-model.number="cols" /></label>
          </div>
          <p v-if="!cells.length" class="tn-amber">行列数须为 1 至 24 的整数。</p>
          <div class="tn-coords" v-if="bounds">
            <span>西北　{{ bounds.north.toFixed(6) }}, {{ bounds.west.toFixed(6) }}</span>
            <span>东南　{{ bounds.south.toFixed(6) }}, {{ bounds.east.toFixed(6) }}</span>
          </div>
        </fieldset>
        <details class="tn-section" ref="connection" :open="!session" v-show="!busy">
          <summary>模型设置</summary>
          <MapControls v-model="session" />
        </details>
        <section class="tn-section tn-stack" v-if="recent.length">
          <div class="tn-line"><h3>最近分析</h3><router-link to="/dashboard/history">全部记录</router-link></div>
          <div class="tn-line" v-for="item in recent" :key="item.id"><span>{{ item.name }}</span><small>{{ item.time }}</small></div>
        </section>
      </div>
      <footer class="tn-section tn-stack">
        <template v-if="busy"><span role="status">{{ progress }} · {{ percent }}%</span><progress :value="percent" max="100"></progress></template>
        <p v-else class="tn-muted">分析将调用已连接的模型。完成后可放大分块并对照原始影像。</p>
        <button class="tn-primary" :disabled="busy || !cells.length" @click="session ? submit() : settings()">
          {{ busy ? '正在分析…' : session ? '固定选区并分析' : '配置模型连接' }}<DeskIcon name="arrow" />
        </button>
      </footer>
    </template>
  </WorkbenchShell>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import axios from 'axios'
import { useUserStore } from '../../stores/userStore'
import WorkbenchShell from './WorkbenchShell.vue'
import DeskIcon from './DeskIcon.vue'
import LayerPicker from './LayerPicker.vue'
import MapControls from './MapControls.vue'
import TerrainMap from './TerrainMap.vue'
import MapResultPanel from './MapResultPanel.vue'
import type { Bounds } from './facilities'
import { regionCells, routeCells, type TerrainCell, type TerrainResult, type Viewport } from './terrainGrid'
import { bands, type Palette, type Surface } from './terrainSurface'
import { analyze, failure, saveAnalysis, service, type RegionRequest } from './terrainService'

const shell = ref<InstanceType<typeof WorkbenchShell> | null>(null)
const map = ref<InstanceType<typeof TerrainMap> | null>(null)
const connection = ref<HTMLDetailsElement | null>(null)
const user = useUserStore()
const taskName = ref('地形核查')
const session = ref(localStorage.getItem('terrainav_session_token') || '')
const viewport = shallowRef<Viewport | null>(null)
const region = shallowRef<RegionRequest>()
const bounds = computed(() => region.value ?? viewport.value)
const rows = ref(3), cols = ref(5), start = ref(1)
const tileSource = ref('esri'), busy = ref(false), expanded = ref(false)
const progress = ref(''), percent = ref(0), elapsed = ref(''), error = ref(''), saved = ref('')
const grid = ref(true), heat = ref(true), path = ref(true), compare = ref(false)
const opacity = ref(64), pathOpacity = ref(95), contourOpacity = ref(70)
const contour = shallowRef<{ url: string; bounds: Bounds } | null>(null)
const contourBusy = ref(false)
const mode = ref<Surface>('continuous'), palette = ref<Palette>('field')
const modes = [{ id: 'continuous', label: '连续热图' }, { id: 'raw', label: '原始分块' }, { id: 'lines', label: '等值线' }] as const
const result = shallowRef<TerrainResult | null>(null)
const selected = shallowRef<TerrainCell>()
const cells = computed(() => result.value?.cells ??
  (bounds.value ? regionCells(bounds.value, rows.value, cols.value) : []))
const valid = computed(() => cells.value.flatMap(c => c.score == null ? [] : [c.score]))
const average = computed(() => valid.value.length ? (valid.value.reduce((a,b) => a+b, 0) / valid.value.length).toFixed(1) : '—')
const highest = computed(() => valid.value.length ? Math.max(...valid.value).toFixed(1) : '—')
const route = computed(() => result.value ? routeCells(result.value) : [])
const recent = ref<{ id: number; name: string; time: string }[]>([])
const controller = new AbortController()
let overlayRequest = 0
watch([rows, cols], () => { start.value = 1 })
watch(heat, on => { if (!on) compare.value = false })

function settings() {
  shell.value?.showPanel()
  if (connection.value) {
    connection.value.open = true
    connection.value.scrollIntoView({ block: 'nearest' })
  }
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
  if (busy.value) return
  if (!result.value) { start.value = cell.id; return }
  selected.value = cell
  shell.value?.showPanel()
}
function reset() {
  overlayRequest++
  contourBusy.value = false
  result.value = contour.value = null
  region.value = selected.value = undefined
  expanded.value = compare.value = false
  error.value = saved.value = ''
  session.value = localStorage.getItem('terrainav_session_token') || ''
}
async function toggleContour() {
  if (!bounds.value || contourBusy.value) return
  if (contour.value) { contour.value = null; return }
  const id = ++overlayRequest
  error.value = ''
  contourBusy.value = true
  try {
    const { data } = await axios.post(service + '/api/map_overlay', bounds.value,
      { timeout: 90000, signal: controller.signal })
    if (!data.success) throw new Error(data.error || '等高线获取失败')
    if (overlayRequest === id) contour.value = { url: service + data.image_url, bounds: data.bounds }
  } catch (e) { if (overlayRequest === id) error.value = failure(e) }
  finally { if (overlayRequest === id) contourBusy.value = false }
}
async function refresh() {
  if (!user.user.id) return
  try {
    const { data } = await axios.get(service + '/api/history/recent', {
      params: { user_id: user.user.id, limit: 3 }, signal: controller.signal, timeout: 12000,
    })
    if (data.success) recent.value = data.histories
  } catch { recent.value = [] }
}

async function submit() {
  const origin = cells.value[start.value - 1]
  if (region.value || !viewport.value || !origin || !session.value || busy.value) return
  const request = { ...viewport.value, rows: rows.value, cols: cols.value,
    start_point: origin.row + ',' + origin.col, tile_source: tileSource.value }
  // Keep the preview anchored to this immutable request while the user navigates.
  region.value = request
  busy.value = true
  error.value = ''
  progress.value = '正在采集影像'
  percent.value = 0
  const before = performance.now()
  try {
    const data = await analyze(request, session.value, controller.signal, (text, value) => {
      progress.value = text
      percent.value = value
    })
    elapsed.value = ((performance.now() - before) / 1000).toFixed(1)
    result.value = data
    selected.value = data.cells[(data.patrol_points[0]?.cell_id ?? start.value) - 1]
    heat.value = true
    path.value = !!data.path_coords?.length
    saved.value = user.user.id ? '保存中' : '未保存'
    await nextTick()
    overview()
    if (user.user.id) {
      saveAnalysis(data, user.user.id, taskName.value).then(() => {
        if (result.value === data) saved.value = '已存入历史'
        void refresh()
      }).catch(e => { if (result.value === data) saved.value = '保存失败，' + failure(e) })
    }
  } catch (e) {
    error.value = failure(e)
    region.value = undefined
    if (error.value.includes('会话')) {
      session.value = ''
      localStorage.removeItem('terrainav_session_token')
    }
    shell.value?.showPanel()
  } finally { busy.value = false }
}
onMounted(refresh)
onBeforeUnmount(() => controller.abort())
</script>
