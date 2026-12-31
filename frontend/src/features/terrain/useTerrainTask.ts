import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { regionCells, retryActions, type AnalyzedCell, type Profile, type Retry,
  type TerrainResult, type Viewport } from '../../components/dashboard/terrainGrid.ts'
import type { RecentAnalysis, RegionRequest } from '../../components/dashboard/terrainService'

type Service = Pick<typeof import('../../components/dashboard/terrainService'),
  'analyze' | 'readReport' | 'recentAnalyses' | 'retryCell' | 'saveAnalysis'>

interface TaskOptions {
  reportId: string
  account: () => number
  sessionToken: () => string
  forgetSession: () => void
  failure: (reason: unknown) => string
}

export function useTerrainTask(api: Service, options: TaskOptions) {
  const { reportId, failure } = options
  const taskName = ref('地形核查')
  const historyId = ref<number | null>(reportId ? Number(reportId) : null)
  const session = ref(options.sessionToken())
  const viewport = shallowRef<Viewport | null>(null)
  const region = shallowRef<RegionRequest>()
  const bounds = computed(() => region.value ?? viewport.value)
  const rows = ref(3), cols = ref(5), start = ref(1)
  const tileSource = ref('esri'), busy = ref(false)
  const visualProfile = ref<'surface' | 'shore'>('surface')
  const profile = computed<Profile>(() => tileSource.value === 'demcontour' ? 'relief' : visualProfile.value)
  const canSubmit = computed(() => profile.value === 'relief' || !!session.value)
  const retrying = ref<number | null>(null), saving = ref(false)
  const progress = ref(''), percent = ref(0), elapsed = ref(''), error = ref(''), saved = ref('')
  const result = shallowRef<TerrainResult | null>(null)
  const selected = shallowRef<AnalyzedCell>()
  const status = computed(() => {
    if (reportId) return '历史回看'
    if (retrying.value) return '补查中'
    if (result.value) {
      const counts = result.value.evidence.counts
      if (!counts.success) return counts.failed === result.value.cells.length ? '全部失败' : '无有效评分'
      return counts.success < result.value.cells.length ? '部分待复核' : '初查完成'
    }
    if (busy.value) return '分析中'
    return profile.value === 'relief' ? '高程计算' : session.value ? '已有会话' : '待连接模型'
  })
  const cells = computed(() => result.value?.cells ??
    (bounds.value ? regionCells(bounds.value, rows.value, cols.value) : []))
  const recent = ref<RecentAnalysis[]>([])
  const archiveFailed = ref(false)
  const lifetime = new AbortController()
  let running: AbortController | undefined
  watch([rows, cols], () => { start.value = 1 }, { flush: 'sync' })

  function reset() {
    if (reportId || saving.value || retrying.value !== null) return
    running?.abort()
    running = undefined
    busy.value = false
    result.value = null
    historyId.value = null
    region.value = selected.value = undefined
    error.value = saved.value = progress.value = elapsed.value = ''
    archiveFailed.value = false
    session.value = options.sessionToken()
  }

  async function refresh() {
    const user = options.account()
    if (!user) return
    try { recent.value = await api.recentAnalyses(user, lifetime.signal) }
    catch { recent.value = [] }
  }

  async function persist() {
    const data = result.value
    if (!data || reportId || saving.value || lifetime.signal.aborted) return
    if (!options.account()) { saved.value = '未保存'; return }
    saving.value = true
    archiveFailed.value = false
    saved.value = '保存中…'
    try {
      const id = await api.saveAnalysis(data, taskName.value, lifetime.signal)
      if (result.value !== data || lifetime.signal.aborted) return
      historyId.value = id
      saved.value = '已存入历史 v' + data.revision
      void refresh()
    } catch (e) {
      if (result.value !== data || lifetime.signal.aborted) return
      archiveFailed.value = true
      saved.value = '保存失败，' + failure(e)
    } finally { saving.value = false }
  }

  async function submit() {
    const origin = cells.value[start.value - 1]
    if (reportId || region.value || !viewport.value || !origin || !canSubmit.value || busy.value) return
    const request = { ...viewport.value, profile: profile.value, rows: rows.value, cols: cols.value,
      start_point: origin.row + ',' + origin.col, tile_source: tileSource.value }
    const current = new AbortController()
    running = current
    region.value = request
    busy.value = true
    error.value = ''
    progress.value = profile.value === 'relief' ? '正在获取地形数据' : '正在采集影像'
    percent.value = 0
    const before = performance.now()
    try {
      const data = await api.analyze(request, session.value, current.signal, (text, value) => {
        if (current.signal.aborted) return
        progress.value = text
        percent.value = value
      })
      if (current.signal.aborted) return
      elapsed.value = ((performance.now() - before) / 1000).toFixed(1)
      result.value = data
      selected.value = data.cells[(data.patrol_points[0]?.cell_id ?? start.value) - 1]
      void persist()
    } catch (e) {
      if (current.signal.aborted) return
      error.value = failure(e)
      region.value = undefined
      if (error.value.includes('模型会话')) {
        session.value = ''
        options.forgetSession()
      }
    } finally {
      if (running === current) { busy.value = false; running = undefined }
    }
  }

  async function retry(cell: AnalyzedCell, action: Retry) {
    const previous = result.value
    if (!previous || !region.value || reportId || !retryActions(cell).includes(action) || previous.cells[cell.id - 1] !== cell ||
        saving.value || retrying.value !== null) return
    retrying.value = cell.id
    error.value = ''
    try {
      const data = await api.retryCell(previous, cell, action, region.value, session.value, lifetime.signal)
      if (lifetime.signal.aborted || result.value !== previous) return
      historyId.value = null
      result.value = data
      selected.value = data.cells[(selected.value?.id ?? cell.id) - 1]
      void persist()
    } catch (e) { error.value = failure(e) }
    finally { retrying.value = null }
  }

  async function open() {
    if (!reportId) return refresh()
    busy.value = true
    try {
      const record = await api.readReport(reportId, lifetime.signal)
      if (lifetime.signal.aborted) return
      const data = record.result
      region.value = record.region
      taskName.value = record.name
      tileSource.value = record.region.tile_source
      if (record.region.profile !== 'relief') visualProfile.value = record.region.profile
      rows.value = data.rows
      cols.value = data.cols
      start.value = data.start_point[0] * data.cols + data.start_point[1] + 1
      result.value = data
      selected.value = data.cells[(data.patrol_points[0]?.cell_id ?? start.value) - 1]
      saved.value = '只读历史 v' + data.revision
    } catch (e) { error.value = failure(e) }
    finally { busy.value = false }
  }

  onScopeDispose(() => { running?.abort(); lifetime.abort() })
  return {
    historyId, taskName, session, viewport, region, bounds, rows, cols, start, tileSource, busy, visualProfile,
    profile, canSubmit, retrying, saving, progress, percent, elapsed, error, saved, archiveFailed,
    result, selected, status, cells, recent, reset, open, submit, retry, persist,
  }
}
