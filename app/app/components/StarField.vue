<script setup lang="ts">
const { count = 320 } = defineProps<{ count?: number }>()

// Keep the sky identical across server rendering and hydration.
let seed = 42
function random() {
  seed = (seed * 16807) % 2147483647
  return seed / 2147483647
}

const stars = Array.from({ length: count }, () => ({
  cx: `${(random() * 100).toFixed(2)}%`,
  cy: `${(random() * 100).toFixed(2)}%`,
  r: (0.45 + random() ** 3 * 0.75).toFixed(2),
  opacity: (0.25 + random() * 0.75).toFixed(2),
}))
</script>

<template>
  <svg aria-hidden="true" class="inset-0 pointer-events-none size-full fill-current">
    <circle v-for="(star, i) in stars" :key="i" v-bind="star" />
  </svg>
</template>
