<template>
  <form class="tn-stack" @submit.prevent="emit('submit')">
    <div class="tn-pair">
      <label>现场处置
        <select v-model="draft.status" required :disabled="disabled" @change="statusChanged">
          <option disabled>待核验</option>
          <option v-if="!anomaly">已完成</option>
          <option>发现异常</option><option>需复查</option><option>无法核实</option>
          <option v-if="anomaly">已解决</option>
        </select>
      </label>
      <label>与判读对照
        <select v-model="draft.verdict" :disabled="disabled">
          <option>符合</option><option>不符</option><option>未核实</option><option>无判读</option>
        </select>
      </label>
    </div>
    <label>{{ draft.status === '已解决' ? '处理依据' : '现场情况' }}
      <textarea v-model="draft.note" rows="2" maxlength="2000" :disabled="disabled"
        :required="draft.status !== '已完成'" placeholder="记录所见、处理措施或无法核实的原因" />
    </label>
    <label v-if="draft.status !== '已解决'">复查日期{{ draft.status === '需复查' ? ' · 必填' : ' · 选填' }}
      <input type="date" v-model="draft.reviewDate" :required="draft.status === '需复查'" :disabled="disabled">
    </label>
    <small class="tn-muted" v-if="draft.reviewDate">到期后进入复查队列。每个事项需单独保存。</small>
    <button class="tn-primary" :disabled="disabled || !ready || draft.status === '待核验'">保存这项核验</button>
  </form>
</template>

<script setup lang="ts">
import type { Check } from '@/features/field/types'
const draft = defineModel<Check>({ required:true })
const props = defineProps<{ disabled: boolean; anomaly: boolean; ready: boolean; previous: Check }>()
const emit = defineEmits<{submit: []}>()
function statusChanged() {
  if (draft.value.status === '已解决' && props.previous.status !== '已解决' && draft.value.note === props.previous.note) {
    draft.value.note = ''
  }
  if (draft.value.status === '已解决' || draft.value.status === '已完成') draft.value.reviewDate = ''
}
</script>
