<template>
  <form class="result-form" @submit.prevent="submit">
    <h4>巡查结果回填</h4>
    <label>巡查结果
      <select v-model="status" aria-label="巡查结果" required @change="onStatusChange">
        <option value="" disabled>选择结果</option>
        <option>已完成</option><option>发现异常</option><option>需复查</option>
      </select>
    </label>
    <label>结果备注<textarea v-model="note" rows="2" maxlength="2000" /></label>
    <label>复查日期<input type="date" v-model="reviewDate" :required="status === '需复查'" /></label>
    <button :disabled="saving || !changed">{{ saving ? '正在保存…' : '保存回填' }}</button>
    <small v-if="saved && !changed" role="status">已保存</small>
    <p v-if="error" role="alert">{{ error }}</p>
  </form>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { PointResult } from './inspectionResults'
const props = defineProps<{ point: number; saved?: PointResult; saving: boolean; error: string }>()
const emit = defineEmits<{ submit: [value: PointResult] }>()
const status = ref<PointResult['status'] | ''>('')
const note = ref(''), reviewDate = ref('')
watch(() => props.saved, result => {
  status.value = result?.status ?? ''
  note.value = result?.note ?? ''
  reviewDate.value = result?.reviewDate ?? ''
}, { immediate: true })
const changed = computed(() => !!status.value && (status.value !== props.saved?.status ||
  note.value !== props.saved?.note || reviewDate.value !== props.saved?.reviewDate))
function onStatusChange() {
  if (status.value === '已完成') reviewDate.value = ''
}
function submit() {
  if (status.value && !props.saving) emit('submit', { point: props.point, status: status.value,
    note: note.value, reviewDate: reviewDate.value, revision: props.saved?.revision ?? 0 })
}
</script>

<style scoped>
.result-form { border-top: 1px solid #cbd7de; margin-top: .6rem; }
label { display: grid; gap: .2rem; margin: .35rem 0; }
input, select, textarea, button { padding: .35rem; font: inherit; }
small { margin-left: .5rem; }
</style>
