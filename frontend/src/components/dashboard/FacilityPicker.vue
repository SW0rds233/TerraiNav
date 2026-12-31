<template>
  <section class="facility-picker" aria-label="设施库" @keydown.esc="handleEscape">
    <div class="picker-heading">
      <h3>{{ cellId === null ? '选区设施' : cellId + ' 号格设施' }}</h3>
      <button type="button" class="quiet-action" aria-label="关闭设施库" :disabled="busy" @click="emit('close')">收起</button>
    </div>

    <div v-if="!registering" class="directory">
      <div class="directory-tools">
        <span>{{ facilities.length }} 处设施</span>
        <button v-if="cellId !== null" type="button" class="text-action" :disabled="busy" @click="emit('showAll')">查看整个选区</button>
      </div>
      <button v-if="position && !readonly" ref="registerButton" type="button" class="register-action"
        :disabled="busy" @click="startRegistration">登记设施</button>
      <label v-if="facilities.length > 5" class="search-field">
        <span>查找设施</span>
        <input v-model="query" type="search" placeholder="名称或设施编号" />
      </label>
      <ul v-if="visibleFacilities.length" class="facility-list">
        <li v-for="facility in visibleFacilities" :key="facility.id" :data-facility="facility.id">
          <div class="identity">
            <strong>{{ facility.name }}</strong>
            <span class="facility-id">F-{{ facility.id }}</span>
          </div>
          <p v-if="facility.items" class="item-preview">{{ facility.items }}</p>
          <button v-if="selectedIds.includes(facility.id)" type="button" class="text-action"
            :disabled="busy" :aria-label="'查看详情：' + facility.name + ' F-' + facility.id"
            @click="emit('view', facility.id)">查看详情</button>
          <button v-else-if="!readonly" type="button" class="add-action" :disabled="busy"
            :aria-label="'加入任务：' + facility.name + ' F-' + facility.id"
            @click="emit('add', facility.id)">加入任务</button>
        </li>
      </ul>
      <p v-else class="empty" role="status">{{ emptyMessage }}</p>
    </div>

    <form v-else-if="position && !readonly" class="registration" @submit.prevent="submit">
      <p class="picked-location">登记位置 <span>{{ position[0].toFixed(6) }}, {{ position[1].toFixed(6) }}</span></p>
      <label>设施名称<input ref="nameInput" v-model="name" required maxlength="60" :disabled="busy" /></label>
      <label>检查事项<textarea v-model="items" rows="3" maxlength="2000" :disabled="busy" /></label>
      <div class="form-actions">
        <button type="submit" class="primary-action" :disabled="busy || !name.trim()">登记并加入任务</button>
        <button type="button" class="quiet-action" :disabled="busy" @click="cancelRegistration">取消</button>
      </div>
    </form>
    <p v-if="error" role="alert" class="picker-error">{{ error }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { Facility } from './facilities'

const props = defineProps<{
  facilities: Facility[]
  selectedIds: number[]
  cellId: number | null
  position: [number, number] | null
  busy: boolean
  error: string
  readonly?: boolean
}>()
const emit = defineEmits<{
  create: [name: string, items: string]
  add: [id: number]
  view: [id: number]
  close: []
  showAll: []
}>()

const query = ref('')
const registering = ref(false)
const name = ref(''), items = ref('')
const nameInput = ref<HTMLInputElement | null>(null)
const registerButton = ref<HTMLButtonElement | null>(null)

const visibleFacilities = computed(() => {
  const term = query.value.trim().toLowerCase()
  if (!term || props.facilities.length <= 5) return props.facilities
  return props.facilities.filter(facility =>
    facility.name.toLowerCase().includes(term) || ('f-' + facility.id).includes(term))
})
const emptyMessage = computed(() => {
  if (props.busy) return '正在加载设施…'
  if (props.facilities.length) return '未找到匹配设施。'
  if (props.readonly) return '此范围内没有已保存的任务设施。'
  return props.position ? '此格暂无登记设施。' : '选区内暂无设施。点击地图上的设施位置可登记。'
})

watch([() => props.cellId, () => props.position?.[0], () => props.position?.[1]], () => {
  query.value = ''
  registering.value = false
  name.value = ''
  items.value = ''
})

function startRegistration() {
  registering.value = true
  nextTick(() => nameInput.value?.focus())
}
function cancelRegistration() {
  registering.value = false
  nextTick(() => registerButton.value?.focus())
}
function submit() {
  if (!props.readonly && props.position && name.value.trim() && !props.busy) {
    emit('create', name.value.trim(), items.value.trim())
  }
}
function handleEscape(event: KeyboardEvent) {
  if (event.isComposing) return
  event.stopPropagation()
  if (props.busy) return
  if (registering.value) cancelRegistration()
  else emit('close')
}
</script>

<style scoped>
.facility-picker { min-width: 0; color: var(--text); }
.picker-heading, .directory-tools, .form-actions { display: flex; align-items: center; gap: .5rem; }
.picker-heading { justify-content: space-between; padding: .65rem 0 .45rem; }
.picker-heading h3 { font-size: 1rem; margin: 0; }
.directory-tools { justify-content: space-between; font-size: .83rem; color: var(--muted); }
.facility-picker button { cursor: pointer; border-radius: .35rem; font: inherit; padding: .26rem .5rem; line-height: 1.45; }
.facility-picker button:disabled { opacity: .55; cursor: default; }
.facility-picker :is(button,input,textarea):focus-visible { outline: 2px solid var(--mint); outline-offset: 2px; }
.quiet-action, .add-action, .register-action { border: 1px solid var(--rule); background: var(--base); color: var(--mint); }
.facility-picker .quiet-action, .facility-picker .add-action, .facility-picker .text-action { font-size: .84rem; }
.facility-picker .text-action { background: transparent; border: 0; padding: .25rem 0; color: var(--mint); text-decoration: underline; text-underline-offset: .16rem; }
.facility-list { margin: .4rem 0; padding: 0; list-style: none; }
.facility-list li { display: grid; justify-items: start; gap: .28rem; padding: .55rem 0; border-top: 1px solid var(--rule); }
.identity { display: flex; flex-wrap: wrap; gap: .15rem .5rem; align-items: baseline; }
.identity strong { overflow-wrap: anywhere; }
.facility-id, .picked-location span { color: var(--muted); font-size: .8rem; font-variant-numeric: tabular-nums; }
.item-preview, .empty, .picked-location { margin: 0; color: var(--muted); font-size: .86rem; line-height: 1.5; }
.item-preview { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; }
.empty { padding: .65rem 0; }
.register-action { width: 100%; margin: .35rem 0; }
.search-field, .registration label { display: grid; gap: .25rem; font-size: .88rem; }
.search-field { margin-top: .35rem; }
.registration { display: grid; gap: .6rem; }
.facility-picker input, .facility-picker textarea { box-sizing: border-box; min-width: 0; width: 100%; padding: .4rem .45rem; border: 1px solid #adbec5; border-radius: .3rem; background: var(--base); font: inherit; color: inherit; }
.facility-picker textarea { resize: vertical; }
.primary-action { background: #155c66; color: white; border: 1px solid #155c66; }
.picker-error { font-size: .88rem; color: var(--amber); }
</style>
