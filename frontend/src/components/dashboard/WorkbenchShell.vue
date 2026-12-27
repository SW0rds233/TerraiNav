<template>
  <section class="tn-desk" :class="{ 'with-panel': panel }" @keydown.esc="escape">
    <header class="tn-header">
      <router-link to="/dashboard/map-analysis" class="tn-brand" aria-label="TerraiNav 工作台">
        <img src="/pictures/LOGO.png" alt="TerraiNav Logo" class="logo-img" />
      </router-link>
      <div class="tn-title"><slot name="title" /></div>
      <nav class="tn-modes" aria-label="工作模式">
        <router-link to="/dashboard/terrain-analysis"><DeskIcon name="layers" />地形分析</router-link>
        <router-link to="/dashboard/map-analysis"><DeskIcon name="route" />巡查编排</router-link>
      </nav>
      <div class="tn-actions"><slot name="actions" /></div>
    </header>
    <nav class="tn-rail" aria-label="工作台导航">
      <button aria-current="page" @click="showPanel"><DeskIcon name="home" />工作台</button>
      <slot name="rail" :show-panel="showPanel" />
      <router-link to="/dashboard/history"><DeskIcon name="history" />历史</router-link>
      <router-link to="/dashboard/settings" class="tn-last"><DeskIcon name="gear" />设置</router-link>
      <router-link to="/dashboard/tutorial"><DeskIcon name="help" />教程</router-link>
      <button :title="userStore.user.name + ' · 退出登录'" @click="logout"><DeskIcon name="out" />退出</button>
    </nav>
    <div class="tn-stage">
      <div class="tn-map">
        <slot name="map" />
        <button class="tn-mobile" @click="panel = !panel"><DeskIcon name="list" />查看面板</button>
      </div>
      <details class="tn-fold" :open="expanded" @toggle="expanded = ($event.target as HTMLDetailsElement).open">
        <summary><slot name="summary" />
          <span class="tn-toggle">{{ expanded ? '收起' : toggle }}<DeskIcon name="up" /></span>
        </summary>
        <slot name="fold" />
      </details>
    </div>
    <aside class="tn-panel" :aria-label="panelLabel">
      <button class="tn-dismiss" @click="panel = false" aria-label="关闭面板"><DeskIcon name="close" /></button>
      <slot />
    </aside>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '../../stores/userStore'
import DeskIcon from './DeskIcon.vue'
import './workbench.css'

defineProps<{ toggle: string; panelLabel: string }>()
const expanded = defineModel<boolean>('expanded', { default: false })
const panel = ref(false)
const userStore = useUserStore()
const router = useRouter()
function showPanel() { panel.value = matchMedia('(max-width: 760px)').matches }
function hidePanel() { panel.value = false }
function escape(e: KeyboardEvent) {
  if (e.defaultPrevented || e.isComposing) return
  if (panel.value) panel.value = false
  else if (expanded.value) expanded.value = false
}
function logout() {
  userStore.logout()
  router.push('/login')
}
defineExpose({ showPanel, hidePanel })
</script>
