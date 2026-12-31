<template>
  <header v-if="activePoint && activeInfo">
    <h3 ref="detailHeading" tabindex="-1">{{ version === 1 ? '检查点' : (activePoint < 0 ? '临时点 ' : '设施 ') + tag(activePoint) }} · {{ cell }} 号格</h3>
    <button type="button" class="close-detail" aria-label="关闭检查点详情"
      @click="emit('close')">收起</button>
  </header>
  <details v-if="locked && version === 3 && activePoint" :key="'frozen-' + activePoint">
    <summary>冻结时的计划与停留</summary>
    <PointOptions :id="activePoint" />
  </details>
  <PointOptions v-else-if="version === 3 && activePoint" :id="activePoint" />
  <details v-if="brief && activePoint && attached.length" :key="activePoint" :open="!locked">
    <summary>来自地形分析 · {{ attached.length }} 项{{ required ? ' · 必查' : '' }}</summary>
    <IssueList :items="attached" :points="points" :point="activePoint" :brief="brief" />
    <button v-if="!locked && brief.must.includes(activePoint) && !brief.released[activePoint]" class="tn-outline" @click="release(activePoint)">解除本次必查</button>
    <button v-else-if="!locked && brief.released[activePoint]" class="tn-outline" @click="emit('relock',activePoint)">恢复本次必查</button>
  </details>
  <template v-if="activeInfo && locked">
    <strong>{{ activeInfo.name || '未命名检查点' }}</strong>
    <p v-if="activeInfo.items" class="notes">{{ activeInfo.items }}</p>
  </template>
  <p v-if="locked && !visitable && activePoint" class="tn-muted">本点不在已冻结的到访序列中，不能回填。</p>
  <PointChecks v-if="locked && visitable && activePoint && activeInfo" :key="activePoint" :point="activePoint" :info="activeInfo" />
  <template v-if="activePoint && activeInfo && !locked && !sample">
    <label>{{ version !== 1 ? '本次任务显示名' : '检查点名称' }}<input v-model="activeInfo.name" maxlength="60" placeholder="例如：东门照明" /></label>
    <label>{{ version !== 1 ? '本次检查事项' : '检查事项' }}<textarea v-model="activeInfo.items" rows="3" maxlength="2000"
      placeholder="可逐行填写检查内容"></textarea></label>
    <small v-if="linked">由今日复查带入，保留必查和到期标记。</small>
    <button v-else-if="version !== 1" type="button" @click="emit('toggleDue', activePoint)">
      {{ due ? '取消到期标记' : '标记到期' }}
    </button>
    <button v-if="!linked" type="button" :disabled="required" class="remove" @click="emit('remove', activePoint)">{{ required ? '解除必查后可移除' : '从本次任务移除' }}</button>
    <small>冻结后可回填实际到访点。</small>
  </template>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import PointOptions from '../planning/PointOptions.vue'
import { tag } from '../planning/stops'
import IssueList from '../handoff/IssueList.vue'
import type { Brief } from '../handoff/types'
import PointChecks from '../field/PointChecks.vue'
import type { PointInfo } from './inspectionRequests'

const props = defineProps<{
  brief?: Brief; required: boolean; points: number[]
  version: 1 | 2 | 3; sample?: boolean; visitable: boolean; cell?: number; locked: boolean; activePoint: number | null
  activeInfo?: PointInfo; due: boolean; linked: boolean
}>()
const emit = defineEmits<{
  close: []; toggleDue: [id: number]; remove: [id: number]
  release: [id: number, note: string]; relock: [id: number]
}>()
const attached = computed(() => props.brief?.items.filter(i => i.ids.includes(props.activePoint!)) ?? [])
function release(id: number) {
  const note = window.prompt('解除 F-' + id + ' 在本任务中的必查要求，请填写理由。原复核记录保持不变。')
  if (note != null) emit('release', id, note)
}
const detailHeading = ref<HTMLElement | null>(null)
defineExpose({ focus: () => detailHeading.value?.focus({ preventScroll: true }) })
</script>
