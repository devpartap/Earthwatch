<script setup lang="ts">
const props = defineProps<{ bytes?: number }>()
watch(() => props.bytes, bytes => {
  if (bytes != null) console.info('EarthWatch map data downloaded', bytes, 'bytes')
}, { immediate: true })
</script>

<template>
  <p v-if="bytes != null" class="my-2 text-xs text-white/70 tabular-nums" :title="bytes.toLocaleString() + ' bytes'">
    Sentinel-2 imagery and catalogue · {{ bytes < 1000000 ? bytes.toLocaleString() + ' bytes' : (bytes / 1000000).toFixed(2) + ' MB' }} downloaded
  </p>
</template>
