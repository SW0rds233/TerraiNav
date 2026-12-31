<template>
  <section v-if="!p.locked && (p.plan?.selected || p.pinned || before)" class="plan-delta">
    <div class="tn-line">
      <small>{{ p.pinned ? '已保留对照方案' : before ? '同一候选范围 · 取消全部必查试算' : '更改必查或时限前可保留对照' }}</small>
      <button type="button" @click="p.pin">{{ p.pinned ? '清除对照' : '设为对照' }}</button>
    </div>
    <template v-if="before">
      <small v-if="p.pinned">{{ modeNames[p.pinned.mode as Settings['mode']] }} · {{ p.pinned.mode === 'all' ? '不限时' : p.pinned.budget + ' min' }} · 必查 {{ p.pinned.required.length }} 处</small>
      <p>到访 {{ before.visits.length }} 处 · {{ minutes(before.seconds) }} min
        <span v-if="after"> → {{ after.visits.length }} 处 · {{ minutes(after.seconds) }} min</span>
      </p>
      <p v-if="added.length" class="tn-mint">新增到访 {{ stopNames(added) }}</p>
      <p v-if="later.length" class="tn-amber">改为顺延 {{ stopNames(later) }}</p>
      <p v-if="outside.length">本次范围外 {{ stopNames(outside) }}</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { usePlanning } from './context'
import { minutes, stopNames } from './stops'
import { modeNames } from './view'
import type { Settings } from './types'
const p = usePlanning()
const before = computed(() => p.pinned?.stats ?? (p.draft.controls.strategy === 'smart' ? p.plan?.unlocked : null))
const after = computed(() => p.plan?.selected)
const added = computed(() => after.value?.visits.filter(i => !before.value?.visits.includes(i)) ?? [])
const later = computed(() => before.value?.visits.filter(i => after.value?.deferred.includes(i)) ?? [])
const outside = computed(() => after.value ? before.value?.visits.filter(i => !p.plan?.eligible.includes(i)) ?? [] : [])
</script>

<style scoped>
.plan-delta { border-top: 1px solid var(--rule); padding-top: 8px; font-size: 12px; }
.plan-delta p { overflow-wrap: anywhere; margin-top: 4px; }
</style>
