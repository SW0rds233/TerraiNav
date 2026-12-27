<template>
  <div ref="root" class="tn-layer-picker" @keydown.esc.stop="close">
    <button class="tn-float" :aria-expanded="open" @click="open = !open"><DeskIcon name="layers" />图层</button>
    <div class="tn-float tn-popover tn-stack" v-if="open"><slot /></div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import DeskIcon from './DeskIcon.vue'
const root = ref<HTMLElement | null>(null)
const open = ref(false)
function close() { open.value = false }
function outside(e: Event) { if (e.target instanceof Node && !root.value?.contains(e.target)) close() }
onMounted(() => document.addEventListener('pointerdown', outside))
onBeforeUnmount(() => document.removeEventListener('pointerdown', outside))
</script>
