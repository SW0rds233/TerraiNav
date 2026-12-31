<template>
  <section class="tn-stack">
    <div class="tn-line">
      <strong>现场核验 · {{ items.length }} 项</strong>
      <router-link v-if="facility" :to="{ name:'history', query:{ facility } }">F-{{ facility }} 档案 →</router-link>
    </div>
    <p v-if="field.loading">读取核验记录…</p>
    <button v-else-if="!field.loaded" class="tn-outline" @click="field.load()">重新读取核验记录</button>
    <template v-else-if="!field.items.length">
      <p class="tn-muted">旧记录保留原回填，开启后可分项核验。</p>
      <button class="tn-outline" @click="field.load(true)">开启逐项核验</button>
    </template>
    <p v-else-if="!items.length" class="tn-amber">未找到本点的核验事项。</p>
    <template v-else>
      <p v-if="items.length > 1" class="tn-muted">本站只到访一次，每项单独处置。</p>
      <FieldItem v-for="(item, k) in items" :key="item.id" :item="item" :focus="k === 0" />
      <details v-if="point < 0 && !facility">
        <summary>将 T-{{ -point }} 登记为可复用设施</summary>
        <form class="tn-stack" @submit.prevent="promote">
          <small>仅关联本任务的临时点，保留原路线和临时编号。请先确认设施库中没有重复记录。</small>
          <label>设施名称<input v-model.trim="name" required maxlength="60"></label>
          <label>检查事项<textarea v-model="text" maxlength="2000" rows="2" /></label>
          <button :disabled="field.saving || !name" class="tn-outline">确认登记</button>
          <p v-if="error" role="alert" class="tn-amber">{{ error }}</p>
        </form>
      </details>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useChecks } from './context'
import { fieldService } from './service'
import FieldItem from './FieldItem.vue'
import type { PointInfo } from '../inspection/inspectionRequests'

const props = defineProps<{ point: number; info: PointInfo }>()
const field = useChecks(), focus = Number(useRoute().query.issue)
const items = computed(() => field.at(props.point).sort((a,b) => Number(b.id === focus) - Number(a.id === focus)))
const facility = computed(() => items.value[0]?.facility)
const name = ref(props.info.name), text = ref(props.info.items), error = ref('')
async function promote() {
  error.value = ''
  try { await field.promote(props.point, name.value, text.value) }
  catch (e) { error.value = fieldService.failure(e) }
}
</script>
