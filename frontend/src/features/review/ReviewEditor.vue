<template>
  <form class="tn-stack" @submit.prevent="stage">
    <FieldEvidence :original="original" :current="current" :relief="relief" />
    <label v-if="!multiple">复核内容
      <select v-model="field">
        <option v-for="f in fields" :key="f.key" :value="f.key">{{ f.label }}{{ f.locked ? ' · 已锁定' : '' }}</option>
        <option value="comment">意见、线索或任务要求</option>
      </select>
    </label>
    <template v-if="comment">
      <p class="tn-muted">选择这段原话包含的意图。每项可分别采纳，不改变地形分。</p>
      <div class="tn-pair">
        <label v-for="key in categories" :key="key"><input type="checkbox" v-model="kinds" :value="key" />{{ names[key] }}</label>
      </div>
      <label v-if="kinds.includes('must') && !clear">必查期限（可选）<input type="date" v-model="due" /></label>
      <label><input type="checkbox" v-model="clear" />取消已有的所选事项</label>
    </template>
    <template v-else-if="fact">
      <label>怎么处理
        <select v-model="action">
          <option v-if="fact.locked" value="unlock">单独解除锁定</option>
          <template v-else>
            <option v-if="fact.status === 'success'" value="confirm">确认当前值</option>
            <option value="set">{{ fact.status === 'success' ? '修正事实' : '补全事实' }}</option>
            <option value="dispute">保留争议，标为待核实</option>
          </template>
        </select>
      </label>
      <p v-if="action === 'dispute'" class="tn-amber">{{ fact.required ? '必需项未决后，本格将撤下分数和自动候选。' : '该项将标为待核实。' }}独立必查事项保留。</p>
      <template v-if="action === 'set'">
        <div class="tn-pair" v-if="numeric">
          <label>{{ fact.label }}（{{ unit }}）<input v-model.number="numberValue" type="number" step="any"
            :min="field === 'slope' ? 0 : -12000" :max="field === 'slope' ? 90 : 10000" required /></label>
          <label>采样跨度（m）<input v-model.number="scale" type="number" step="any" min="0.01" max="100000" required /></label>
        </div>
        <label v-else>采用值
          <select required v-model="chosen">
            <option value="" disabled>选择已核实的事实</option>
            <option v-for="v in choices" :key="v">{{ v }}</option>
          </select>
        </label>
      </template>
    </template>
    <label>{{ comment ? '原文与理由' : '具体依据或理由' }}
      <textarea v-model.trim="reason" rows="3" maxlength="600" required
        :placeholder="comment ? '例如，东侧可能在施工，今天需到场核实' : '说明位置、可见细节或测量依据'" />
    </label>
    <label>资料来源<input required v-model.trim="origin" maxlength="100" placeholder="现场记录、影像或测量资料" /></label>
    <label>观察日期 · 留空记为未知<input type="date" v-model="observed" /></label>
    <template v-if="!comment && (action === 'confirm' || action === 'set')">
      <label><input v-model="applies" type="checkbox" required />已核对位置与时相，材料适用本格</label>
      <label><input v-model="lock" type="checkbox" />锁定核实值，重判仅提供建议</label>
    </template>
    <button class="tn-outline" :disabled="busy || !scope.length || (comment && !kinds.length) || !reason || !origin">
      加入待审 · {{ comment ? scope.length * kinds.length : 1 }} 项
    </button>
  </form>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AnalyzedCell, Fact } from '@/components/dashboard/terrainGrid'
import FieldEvidence from './FieldEvidence.vue'
import { names, options } from './reviewFormat'
import type { Edit, VisualField } from './reviewTypes'

const props = defineProps<{
  original: AnalyzedCell; current: AnalyzedCell; relief: boolean; imageAvailable: boolean
  multiple: boolean; scope: number[]; busy: boolean
}>()
const emit = defineEmits<{ stage: [items: Edit[]] }>()
const categories = ['note', 'clue', 'must', 'defer'] as const
const field = ref<Fact['key'] | 'comment'>('comment')
const kinds = ref<(typeof categories)[number][]>(['clue'])
const action = ref<'confirm' | 'set' | 'dispute' | 'unlock'>('set')
const chosen = ref(''), numberValue = ref<number | ''>(''), scale = ref<number | ''>('')
const lock = ref(false), applies = ref(false), clear = ref(false)
const reason = ref(''), origin = ref(''), observed = ref(''), due = ref('')
const comment = computed(() => props.multiple || field.value === 'comment')
const numeric = computed(() => field.value === 'slope' || field.value === 'elevation')
const unit = computed(() => field.value === 'slope' ? '°' : 'm')
const fields = computed(() => props.current.facts.filter(f => f.key === 'slope' || f.key === 'elevation' ||
  (!props.relief && props.imageAvailable && !!props.original.image_digest)))
const fact = computed(() => fields.value.find(item => item.key === field.value))
const choices = computed(() => options[field.value as VisualField] ?? [])

watch(() => props.current.id, () => {
  const facts = fields.value
  field.value = !props.original.image_digest && !props.relief ? 'comment' :
    facts.find(f => f.required && f.status !== 'success')?.key ?? facts.find(f => f.required)?.key ?? 'comment'
  if (!props.multiple) { reason.value = ''; observed.value = ''; due.value = ''; clear.value = false }
}, { immediate: true })

watch(fact, f => {
  action.value = f?.locked ? 'unlock' : f?.status === 'success' ? 'confirm' : 'set'
  lock.value = applies.value = false
  chosen.value = numberValue.value = scale.value = ''
}, { immediate: true })

function stage() {
  if (!reason.value || !origin.value || !props.scope.length) return
  const basic = { reason: reason.value, origin: origin.value, observed_at: observed.value || null }
  if (comment.value) {
    emit('stage', props.scope.flatMap(cell_id => kinds.value.map(key => ({
      ...basic, cell_id, field: key, action: clear.value ? 'clear' as const : 'add' as const,
      due: key === 'must' && !clear.value ? due.value || null : null,
    }))))
  } else if (fact.value) {
    const item: Edit = { ...basic, cell_id: props.current.id, field: fact.value.key, action: action.value,
      applies: applies.value, lock: lock.value }
    if (action.value === 'set') {
      if (numeric.value) {
        if (numberValue.value === '' || scale.value === '') return
        Object.assign(item, { value: numberValue.value, unit: unit.value, scale_m: scale.value })
      } else item.value = chosen.value
    }
    emit('stage', [item])
  }
  reason.value = ''
  applies.value = lock.value = false
}
</script>
