<template>
  <section class="tn-section tn-stack">
    <div class="tn-line">
      <strong>现场核验</strong>
      <button v-if="field.items.length" :disabled="field.saving || dirty" @click="field.download()">导出报告 ↓</button>
    </div>
    <p v-if="field.loading">正在读取核验记录…</p>
    <template v-else-if="field.items.length">
      <p>本次已填 {{ field.filled }}/{{ field.items.length }} 项 · <span :class="{ 'tn-amber': open }">未结异常 {{ open }}</span></p>
      <small class="tn-muted">{{ dirty ? '请先保存或放弃草稿，再导出报告。' : '点选到访站逐项回填。反馈保留版本，原地形分不变。' }}</small>
      <ExecutionPanel v-if="frozen && (!progress.view.manual || progress.command)" :visits="visits"
        :manual-dirty="!!timing?.dirty" @inspect="$emit('inspect', $event)" />
      <RunTiming ref="timing" v-if="frozen && !progress.command && (progress.view.state === 'ready' || progress.view.manual)" :visits="visits" />
    </template>
    <template v-else-if="field.loaded">
      <small>旧记录可按原点位导入现有回填，原始任务保留。</small>
      <button class="tn-outline" @click="field.load(true)">开启逐项核验</button>
    </template>
    <p v-if="field.error" role="alert" class="tn-amber">{{ field.error }}</p>
    <button v-if="!field.loaded && !field.loading" class="tn-outline" @click="field.load()">重试读取</button>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { useChecks } from './context'
import ExecutionPanel from './ExecutionPanel.vue'
import RunTiming from './RunTiming.vue'

defineProps<{ visits: number[]; frozen: boolean }>()
const field = useChecks(), timing = ref<InstanceType<typeof RunTiming>>()
defineEmits<{ inspect: [id: number] }>()
const progress = field.progress
const dirty = computed(() => !!progress.command || field.dirty || !!timing.value?.dirty)
const open = computed(() => field.items.filter(i => i.anomaly && i.active).length)
const leave = () => !field.saving && (!dirty.value || window.confirm('有未保存的核验、执行步骤或实绩，离开可能丢失输入。继续离开？'))
onBeforeRouteLeave(leave)
onBeforeRouteUpdate(leave)
</script>
