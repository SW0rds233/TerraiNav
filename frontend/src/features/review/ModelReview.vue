<template>
  <section class="tn-stack">
    <details :open="!session">
      <summary>{{ session ? '模型会话 · 查看或重新连接' : '连接本账户的模型' }}</summary>
      <MapControls v-model="session" />
    </details>
    <p class="tn-muted">先核对影像，再比对线索。单期影像无法证明近期变化。模型只能提出建议。</p>
    <fieldset class="tn-stack review-input" :disabled="loading">
      <legend>核对范围 · 格 {{ ids(scope) }}</legend>
      <div class="tn-pair">
        <label v-for="key in visual" :key="key"><input type="checkbox" v-model="fields" :value="key" />{{ label(key) }}</label>
      </div>
      <label>具体误读或新增线索
        <textarea rows="3" v-model.trim="clue" maxlength="600" placeholder="例如，东侧两段浅色区域是否属于同一条步道？" />
      </label>
      <button v-if="suggestedClue && suggestedClue !== clue" type="button" class="tn-outline" @click="clue = suggestedClue">
        引用格 {{ code(scope[0]!) }} 的线索
      </button>
      <button class="tn-outline" :disabled="!clue || !fields.length || !scope.length || !session" @click="check">
        {{ answers.length ? '重新核对失败项与缓存' : '查看发送清单' }}
      </button>
    </fieldset>
    <p v-if="error" role="alert" class="tn-amber">{{ error }}</p>
    <p v-if="loading" role="status">{{ plan ? '正在核对选中格，请稍候…' : '正在检查原始材料…' }}</p>
    <template v-if="plan && !answers.length">
      <div class="review-entry">
        <div class="tn-line"><strong>{{ plan.model }}</strong><b class="tn-mint">预计 {{ plan.calls }} 次</b></div>
        <p>仅发送所列格的裁图、所选字段的采用值和依据，以及上方线索。不会发送整区图、其他格或必查要求。</p>
      </div>
      <details v-for="item in plan.items" :key="item.cell_id" class="review-entry">
        <summary>格 {{ code(item.cell_id) }} · {{ status[item.status] }}{{ item.locked.length ? ' · 含锁定项' : '' }}</summary>
        <p>{{ item.detail || '裁图像素窗 ' + item.pixel_window.join(' / ') }}</p>
        <p v-for="f in item.materials" :key="f.key">{{ f.label }} · {{ f.value ?? '未知' }} · {{ f.evidence }}</p>
      </details>
      <button class="tn-primary" v-if="plan.calls || plan.items.some(i => i.status === 'cached')" :disabled="loading" @click="send">
        {{ plan.calls ? '确认发送 · ' + plan.calls + ' 次' : '读取已有建议 · 无新增调用' }}
      </button>
    </template>
    <template v-if="answers.length">
      <p>建议尚未采纳。加入待审后可在清单分别选择。</p>
      <article v-for="item in answers" :key="item.cell_id" class="review-entry">
        <div class="tn-line"><strong>格 {{ code(item.cell_id) }}</strong><span>{{ status[item.status] }}</span></div>
        <p v-if="item.detail">{{ item.detail }}</p>
        <p v-if="item.invalid?.length" class="tn-amber">返回无效 · {{ item.invalid.map(label).join('、') }}</p>
        <div v-for="answer in rows(item)" :key="answer.key" class="review-answer">
          <div class="tn-line"><strong>{{ label(answer.key) }}</strong><span>{{ verdict[answer.data.verdict] }}</span></div>
          <p>{{ answer.previous ?? '待核实' }} → {{ answer.data.value ?? '证据不足' }}</p>
          <p class="tn-muted">{{ answer.data.evidence }}</p>
          <p v-if="answer.locked" class="tn-amber">已锁定。若要修改，先单独解锁并再次核对。</p>
          <label>处理理由<input v-model.trim="reasons[answer.id]" maxlength="600" placeholder="说明采纳、驳回或暂缓的依据" /></label>
          <label v-if="!answer.locked && answer.data.value != null">
            <input type="checkbox" v-model="verified[answer.id]" />已核对位置与时相，建议适用本格
          </label>
          <div class="review-actions">
            <button v-if="!answer.locked && answer.data.value != null" :disabled="!reasons[answer.id] || !verified[answer.id]" @click="stage(answer, 'accept_ai')">采用建议</button>
            <button :disabled="!reasons[answer.id]" @click="stage(answer, 'reject_ai')">维持原判</button>
            <button v-if="!answer.locked" :disabled="!reasons[answer.id]" @click="stage(answer, 'dispute')">保留争议</button>
          </div>
        </div>
      </article>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import MapControls from '@/components/dashboard/MapControls.vue'
import { failure } from '@/shared/http/client'
import { reviewService } from './reviewService'
import { useRejudge } from './useRejudge'
import { code, ids, names, verdict } from './reviewFormat'
import type { Edit, RejudgeItem, ReviewView, VisualField } from './reviewTypes'

const props = defineProps<{ view: ReviewView; scope: number[]; pending: Edit[] }>()
const emit = defineEmits<{ stage: [Edit[]] }>()
const session = defineModel<string>('session', { required: true })
const { fields, clue, plan, answers, loading, error, check, send } = useRejudge(reviewService, {
  branch: () => props.view.branch_id, revision: () => props.view.revision,
  scope: () => props.scope, session: () => session.value, failure,
})
const suggestedClue = computed(() => {
  if (props.scope.length !== 1) return ''
  const id = props.scope[0]!
  const draft = props.pending.find(e => e.cell_id === id && e.field === 'clue' && e.enabled !== false)
  if (draft) return draft.action === 'add' ? draft.reason : ''
  return props.view.notes[id]?.clue?.reason ?? ''
})
const visual: VisualField[] = ['cover', 'boundary', 'features']
const status = { send: '将发送', pending: '正在核对', cached: '复用建议', skipped: '跳过', complete: '已返回', failed: '失败' }
const reasons = ref<Record<string, string>>({})
const verified = ref<Record<string, boolean>>({})
watch(answers, () => { reasons.value = {}; verified.value = {} })
watch(() => props.scope.join(), () => { clue.value = '' })
const label = (key: VisualField) => props.view.result.cells[0]?.facts.find(f => f.key === key)?.label ?? names[key]
function rows(item: RejudgeItem) {
  return visual.flatMap(key => {
    const data = item.fields?.[key]
    return data ? [{ key, data, id: item.cell_id + key, cell: item.cell_id,
      locked: item.locked.includes(key), advice: item.advice_id,
      previous: item.materials.find(f => f.key === key)?.value }] : []
  })
}
function stage(row: ReturnType<typeof rows>[number], action: 'accept_ai' | 'reject_ai' | 'dispute') {
  emit('stage', [{ cell_id: row.cell, field: row.key, action, applies: !!verified.value[row.id], advice_id: row.advice,
    reason: reasons.value[row.id]!, origin: '本格影像重判', observed_at: null, value: row.data.value }])
}
</script>
