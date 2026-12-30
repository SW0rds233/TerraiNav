<template>
  <header v-if="activePoint && activeInfo">
    <h3 ref="detailHeading" tabindex="-1">{{ version === 2 ? '设施 F-' + activePoint : '检查点' }} · {{ cell }} 号格</h3>
    <button type="button" class="close-detail" aria-label="关闭检查点详情"
      @click="emit('close')">收起</button>
  </header>
  <template v-if="activeInfo && locked">
    <strong>{{ activeInfo.name || '未命名检查点' }}</strong>
    <h4>检查事项</h4><p class="notes">{{ activeInfo.items || '尚未填写' }}</p>
  </template>
  <KeepAlive v-if="locked">
    <PointResultForm v-if="activePoint && activeInfo" :key="activePoint" :point="activePoint" :saved="result"
      :saving="savingResult" :error="resultError" @submit="emit('save', $event)" />
  </KeepAlive>
  <template v-if="activePoint && activeInfo && !locked">
    <label>{{ version === 2 ? '本次任务显示名' : '检查点名称' }}<input v-model="activeInfo.name" maxlength="60" placeholder="例如：东门照明" /></label>
    <label>{{ version === 2 ? '本次检查事项' : '检查事项' }}<textarea v-model="activeInfo.items" rows="3" maxlength="2000"
      placeholder="可逐行填写检查内容"></textarea></label>
    <button v-if="version === 2" type="button" @click="emit('toggleDue', activePoint)">
      {{ due ? '取消此设施到期标记' : '标记此设施到期' }}
    </button>
    <button type="button" class="remove" @click="emit('remove', activePoint)">从本次任务移除</button>
    <small>保存任务后可回填巡查结果。</small>
  </template>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import PointResultForm from '@/components/dashboard/PointResultForm.vue'
import type { PointResult } from '@/components/dashboard/inspectionResults'
import type { PointInfo } from './inspectionRequests'

defineProps<{
  version: 1 | 2; cell?: number; locked: boolean; activePoint: number | null
  activeInfo?: PointInfo; due: boolean; result?: PointResult; savingResult: boolean; resultError: string
}>()
const emit = defineEmits<{ close: []; save: [result: PointResult]; toggleDue: [id: number]; remove: [id: number] }>()
const detailHeading = ref<HTMLElement | null>(null)
defineExpose({ focus: () => detailHeading.value?.focus({ preventScroll: true }) })
</script>
