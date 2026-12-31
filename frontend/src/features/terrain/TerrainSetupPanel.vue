<template>
  <header class="tn-section">
    <div class="tn-line"><h2>{{ busy ? '选区已固定' : '地形分析' }}</h2>
      <span class="tn-muted">{{ count }} 个分块</span>
    </div>
    <p class="tn-muted">格 {{ start }} 出发 · 按行从西北向东编号</p>
  </header>
  <div class="tn-scroll">
    <fieldset class="tn-section tn-stack" :disabled="busy">
      <label>底图来源
        <select v-model="tileSource"><option value="esri">卫星影像 · Esri</option><option value="demcontour">等高线地形图</option></select>
      </label>
      <label v-if="profile !== 'relief'">初查目的
        <select v-model="visualProfile">
          <option value="surface">地表交界初查</option>
          <option value="shore">单期岸线初查</option>
        </select>
      </label>
      <p class="tn-muted" v-if="profile === 'relief'">地形坡度初查 · 使用高程样本计算坡度，无需模型。格内采样间距小于 90 m 时不评分。</p>
      <p class="tn-muted" v-else>{{ profile === 'shore' ? '仅核查水陆交界和临岸人工地物，单期影像无法判定变化。' : '按可见地物交界和人工地物安排核查顺序。' }}</p>
      <div class="tn-pair">
        <label>行<input type="number" min="1" max="24" v-model.number="rows" /></label>
        <label>列<input type="number" min="1" max="24" v-model.number="cols" /></label>
      </div>
      <p v-if="!count" class="tn-amber">行列数须为 1 至 24 的整数。</p>
      <div class="tn-coords" v-if="bounds">
        <span>西北　{{ bounds.north.toFixed(6) }}, {{ bounds.west.toFixed(6) }}</span>
        <span>东南　{{ bounds.south.toFixed(6) }}, {{ bounds.east.toFixed(6) }}</span>
      </div>
    </fieldset>
    <details class="tn-section" ref="connection" :open="!session" v-show="!busy && profile !== 'relief'">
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
    <p v-else class="tn-muted">{{ profile === 'relief' ? '按格心周围四个采样点估算坡度。' : '有图分块将提交至所选模型。' }}初查分达到 50 才参与候选点筛选。</p>
    <button v-if="busy" class="tn-outline" @click="emit('stop')">停止等待，后台任务可能继续</button>
    <button v-else class="tn-primary" :disabled="!count" @click="canSubmit ? emit('submit') : settings()">
      {{ canSubmit ? '固定选区并分析' : '配置模型连接' }}<DeskIcon name="arrow" />
    </button>
  </footer>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import DeskIcon from '@/components/dashboard/DeskIcon.vue'
import MapControls from '@/components/dashboard/MapControls.vue'
import type { Profile, Viewport } from '@/components/dashboard/terrainGrid'
import type { RecentAnalysis } from '@/components/dashboard/terrainService'

defineProps<{
  start: number; count: number; bounds: Viewport | null; profile: Profile; busy: boolean
  progress: string; percent: number; recent: RecentAnalysis[]; canSubmit: boolean
}>()
const emit = defineEmits<{ submit: []; stop: [] }>()
const rows = defineModel<number>('rows', { required: true })
const cols = defineModel<number>('cols', { required: true })
const tileSource = defineModel<string>('tileSource', { required: true })
const visualProfile = defineModel<'surface' | 'shore'>('visualProfile', { required: true })
const session = defineModel<string>('session', { required: true })
const connection = ref<HTMLDetailsElement | null>(null)

function settings() {
  if (connection.value) {
    connection.value.open = true
    connection.value.scrollIntoView({ block: 'nearest' })
  }
}
defineExpose({ settings })
</script>
