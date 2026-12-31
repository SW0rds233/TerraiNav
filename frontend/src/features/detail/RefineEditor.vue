<template>
  <div class="tn-stack">
    <div class="tn-line">
      <strong>父格 {{ code(local.parent) }} · {{ score(parent.score) }}</strong>
      <button @click="local.focus(local.parent)">放大查看</button>
    </div>
    <small>{{ parent.cover || parent.missing || '待核实' }} · {{ sourcePixels }} px · {{ view.result.evidence.source }}</small>
    <p v-if="parent.score == null || parent.facts.some(f => f.locked)" class="tn-amber">
      {{ parent.missing || '含锁定项' }} · {{ reasonText }}。子格独立判读，不继承父格结论与锁定项。
    </p>
    <div v-if="run.error" role="alert" class="tn-amber">{{ run.error }}</div>
    <div v-if="run.running" class="detail-metric" role="status">
      <div class="tn-line"><strong>{{ run.stopping ? '本格完成后停止' : '正在精查' }}</strong>
        <button :disabled="run.stopping" @click="run.stop()">停止后续</button>
      </div>
      <progress :value="done" :max="run.size ** 2" />
      <small>已返回 {{ done }}/{{ run.size ** 2 }} 格 · 停止后可继续，已发送的请求仍可能计费。</small>
    </div>
    <template v-if="layer">
      <div v-if="local.draft" class="detail-metric">
        <strong>{{ status[layer.status] }} · 已请求模型 {{ layer.calls }} 次</strong>
        <small>橙色虚线为临时网格，热图保留当前采用版。{{ stateHint }}</small>
      </div>
      <ChildEvidence />
      <template v-if="review.editable && !run.running">
        <button v-if="local.draft && layer.status === 'complete'" class="tn-primary"
          :disabled="review.busy" @click="local.preview({ kind: 'refine', study_id: layer.id })">预览合并与路线变化</button>
        <button v-if="local.draft" class="tn-outline" @click="run.invalidate()">关闭临时结果</button>
        <button v-else class="tn-outline" :disabled="review.busy" @click="local.preview({ kind: 'restore', parent_id: local.parent })">
          预览恢复父格
        </button>
      </template>
    </template>
    <section v-if="review.editable && !run.running" class="tn-stack">
      <details v-if="!relief" :open="!session">
        <summary>{{ session ? '模型会话 · 查看或重连' : '连接本账户的模型' }}</summary>
        <MapControls v-model="session" />
      </details>
      <fieldset class="review-input tn-stack" :disabled="run.checking || review.busy">
        <legend>{{ layer ? '检查其他尺度或剩余项' : '局部采样' }}</legend>
        <div class="tn-segments detail-shapes">
          <button v-for="size in sizes" :key="size" :aria-pressed="run.size === size" @click="resize(size)">
            {{ size }}×{{ size }} · {{ size*size }} 格
          </button>
        </div>
        <template v-if="!relief">
          <label>影像来源<select v-model="run.mode">
            <option value="original">原图裁切 · 保持原采样级别</option>
            <option value="higher">仅此父格 · 提高一级重新取图</option>
          </select></label>
          <label>本批模型调用上限<input v-model.number="run.budget" type="number" min="0" max="16" step="1" /></label>
        </template>
        <label>精查目的 · 留在复核记录
          <textarea rows="2" v-model.trim="run.reason" maxlength="300" placeholder="例如，分开查看交界两侧的道路与植被" />
        </label>
        <button class="tn-outline" :disabled="!run.reason || (!relief && !session)" @click="run.check()">
          {{ run.checking ? '核对中…' : '检查像素、范围和调用量' }}
        </button>
      </fieldset>
      <template v-if="plan">
        <div class="detail-metric">
          <div class="tn-line"><strong>{{ plan.size**2 }} 个子格</strong><strong class="tn-mint">模型 {{ plan.calls }} 次</strong></div>
          <small>格 {{ code(plan.parent_id) }} · z{{ plan.zoom }} · {{ plan.image_size.join('×') }} px</small>
          <p v-if="plan.blocked" class="tn-amber">{{ plan.blocked }}</p>
          <template v-else>
            <p>本批子格 {{ ids(plan.scheduled) }} · 剩余 {{ plan.remaining.length }} 格</p>
            <small>另取影像瓦片 {{ plan.tiles }} 张 · 高程采样 {{ plan.dem_samples }} 点</small>
            <small v-if="!relief">{{ plan.model }} 仅接收本批子格裁图与判读模板。影像拍摄日期{{ plan.imagery_date || '未知' }}，不能据此确认近期变化。</small>
            <small v-if="plan.mode === 'higher'">先核对新图覆盖、配准与细节，简单放大或缺片时停止。</small>
          </template>
        </div>
        <button v-if="!plan.blocked && plan.scheduled.length" class="tn-primary" @click="run.start()">
          确认采样 · {{ plan.calls ? '调用模型 ' + plan.calls + ' 次' : '仅请求高程' }}
        </button>
      </template>
    </section>
    <small v-else-if="!layer && !review.editable">本版没有已采纳的子格。回到最新版本后可进行精查。</small>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import MapControls from '@/components/dashboard/MapControls.vue'
import type { Review } from '../review/useReview'
import { code, ids, score } from '../review/reviewFormat'
import { localWorkspace } from './localContext'
import ChildEvidence from './ChildEvidence.vue'
const props = defineProps<{ review: Review }>()
const session = defineModel<string>('session', { required: true })
const local = localWorkspace()
const run = local.run
const layer = computed(() => local.study)
const plan = computed(() => run.plan)
const view = computed(() => props.review.current!)
const relief = computed(() => view.value.result.evidence.profile === 'relief')
const parent = computed(() => view.value.result.cells[local.parent-1]!)
const reasonText = computed(() => parent.value.facts.find(f => f.required && f.reason)?.reason || '请核对依据')
const sourcePixels = computed(() => {
  const [x,y,xx,yy] = parent.value.pixel_window
  return (xx-x) + '×' + (yy-y)
})
const sizes = [2,4] as const
const status = { running: '处理中', complete: '已完成，尚未合并', paused: '已暂停', partial: '部分失败', unresolved: '仍缺证据' }
const done = computed(() => run.study?.children.filter(c => !!c.facts).length ?? 0)
const stateHint = computed(() => layer.value?.status === 'unresolved' ? '当前没有可评分子格，保留父格。' :
  layer.value?.status === 'partial' || layer.value?.status === 'paused' ? '在本版按相同父格、尺度、来源和模型重新检查，只处理剩余项。' : '')
function resize(n: 2 | 4) {
  if (run.size === n) return
  run.size = n
  run.budget = n*n
}
</script>
