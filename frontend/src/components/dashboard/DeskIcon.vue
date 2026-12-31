<template>
  <svg class="desk-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round"
       stroke-linejoin="round" stroke-width="1.8" aria-hidden="true"><path :d="paths[name]" /></svg>
</template>

<script setup lang="ts">
const paths = {
  layers: 'm2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  route: 'M8 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M22 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0M8 6h10a3 3 0 1 1 0 6H6a3 3 0 1 0 0 6h10',
  history: 'M3 4v6h6M4 10a9 9 0 1 1 2 8M12 7v5l3 2',
  gear: 'M9 4l1-2h4l1 2 3 1 2 3-1 3v2l1 3-2 3-3 1-1 2h-4l-1-2-3-1-2-3 1-3v-2L4 8l2-3zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
  out: 'M9 4H4v16h5M9 12h12m-5-5 5 5-5 5',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4.5 2.6q-1.5.7-1.5 2.4M12 17h.01',
  grid: 'M3 3h18v18H3zM3 9h18M3 15h18M9 3v18M15 3v18',
  pin: 'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  area: 'M3 8V3h5M16 3h5v5M3 16v5h5M16 21h5v-5M7 7h10v10H7z',
  save: 'M4 3h13l4 4v14H3V3h1M8 3v6h8V3M7 21v-8h10v8',
  search: 'M17 10a7 7 0 1 0-14 0 7 7 0 0 0 14 0m-2 5 6 6',
  list: 'M4 6h1m4 0h12M4 12h1m4 0h12M4 18h1m4 0h12',
  flag: 'M5 21V4q3-2 7 0t7 0v9q-3 2-7 0t-7 0',
  up: 'm6 15 6-6 6 6',
  close: 'm5 5 14 14m0-14L5 19',
  back: 'M20 12H4m7-7-7 7 7 7',
  split: 'M12 2v20M8 5H3v14h5m8-14h5v14h-5M6 10v4m12-4v4',
  clock: 'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0M12 6v6l4 2',
  focus: 'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5M12 7v10M7 12h10',
  check: 'm4 12 5 5 11-11',
  timer: 'M21 14a9 9 0 1 1-18 0 9 9 0 1 1 18 0M10 2h4m-2 3V2m6 5 2-2m-8 9 3-4',
  wave: 'M2 7c6 6 14-6 20 0M2 12c6 6 14-6 20 0M2 17c6 6 14-6 20 0',
  home: 'M3 3h18v18H3zM3 10h18M10 10v11',
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  plus: 'M5 12h14M12 5v14',
  reset: 'M3 4v6h6M4 10a9 9 0 1 1 2 8',
}
defineProps<{ name: keyof typeof paths }>()
</script>
