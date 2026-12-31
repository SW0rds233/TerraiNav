<template>
  <form v-if="p.command" class="tn-stack step-entry" @submit.prevent="p.submit()">
    <div class="tn-line">
      <strong>{{ verbs[p.command.action] }} {{ p.command.point !== null ? tag(p.command.point) : '' }}</strong>
      <button type="button" :disabled="field.saving || p.stale" @click="p.command.at = beijingMinute()">填入现在</button>
    </div>
    <label>北京时间
      <input type="datetime-local" required v-model="p.command.at" :min="last?.at" :disabled="field.saving || p.stale">
    </label>
    <small v-if="message" class="tn-amber">{{ message }}</small>
    <label>说明{{ required ? '（必填）' : '（可选）' }}
      <textarea rows="2" maxlength="500" v-model="p.command.note" :required="required" :readonly="field.saving || p.stale" />
    </label>
    <p v-if="p.error" class="tn-amber" role="alert">{{ p.error }}</p>
    <p v-if="p.stale">最新记录为{{ last ? last.at.replace('T',' ') + ' ' + verbs[last.action] : '整程补录' }}。上方保留了原输入，核对后请重新选择操作。</p>
    <p v-else-if="unsaved" class="tn-amber">请先保存或放弃核验草稿。</p>
    <div class="tn-pair">
      <button type="button" class="tn-outline" :disabled="field.saving" @click="p.close()">{{ p.stale ? '已核对，关闭' : '返回' }}</button>
      <button class="tn-primary" :disabled="field.saving || p.stale || unsaved || (required && !p.command.note.trim())">
        {{ field.saving ? '保存中…' : '确认' + verbs[p.command.action] }}
      </button>
    </div>
  </form>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { tag } from '../planning/stops'
import { useChecks } from './context'
import { verbs, beijingMinute } from './execution'

const field = useChecks(), p = field.progress
const last = computed(() => p.view.events.at(-1))
const unsaved = computed(() => field.dirty && ['skip','finish','cancel','return'].includes(p.command?.action ?? ''))
const message = computed(() => {
  const step = p.command
  if (step?.action === 'cancel') return '取消后无法继续本次任务。保留原方案和已交记录，释放未结预约。'
  if (step?.action === 'skip') return '跳过后本站不能再回填。未结预约在本次任务结束后可重新安排。'
  if (step?.action === 'finish' && step.point !== null &&
      field.at(step.point).some(i => !i.events.some(e => e.run === field.run))) {
    return '本站还有未填事项。请先回填，或写明离站原因。离站会保留未结事项。'
  }
  return ''
})
const required = computed(() => !!message.value)
</script>

<style scoped>
.step-entry { gap: 8px; }
</style>
