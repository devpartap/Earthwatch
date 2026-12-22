<script setup lang="ts">
const { data } = defineProps<{ data: { water: string, views: string, samples: number, stride: number, counts: string } }>()
const mode = ref<'water' | 'views'>('water')
const counts = computed(() => atob(data.counts))
const pixel = ref<{ x: number, y: number, width: number, height: number }>()
const point = computed(() => {
  if (!pixel.value) return 'Tap the map or use arrow keys to inspect a pixel.'
  const { x, y, width } = pixel.value
  const i = 2 * (y * width + x)
  const views = counts.value.charCodeAt(i + 1)
  return views ? 'Water detected in ' + counts.value.charCodeAt(i) + ' of ' + views + ' usable views' : 'No usable views'
})
function inspect(event: MouseEvent | KeyboardEvent) {
  const image = event.currentTarget as HTMLImageElement
  const { naturalWidth: width, naturalHeight: height } = image
  if (!width || !height) return
  let x = pixel.value?.x ?? Math.floor(width / 2)
  let y = pixel.value?.y ?? Math.floor(height / 2)
  if (event instanceof MouseEvent) {
    x = Math.floor(event.offsetX * width / image.clientWidth)
    y = Math.floor(event.offsetY * height / image.clientHeight)
  } else {
    if (!event.key.startsWith('Arrow')) return
    event.preventDefault()
    x += Number(event.key === 'ArrowRight') - Number(event.key === 'ArrowLeft')
    y += Number(event.key === 'ArrowDown') - Number(event.key === 'ArrowUp')
  }
  pixel.value = { x: Math.min(width - 1, Math.max(0, x)), y: Math.min(height - 1, Math.max(0, y)), width, height }
}
</script>

<template>
  <details class="summary">
    <summary class="cursor-pointer text-sm text-sky-200">Water frequency · {{ data.samples }} observations</summary>
    <div class="layers" role="group" aria-label="Frequency map">
      <button :aria-pressed="mode === 'water'" @click="mode = 'water'">Water frequency</button>
      <button :aria-pressed="mode === 'views'" @click="mode = 'views'">Usable views</button>
    </div>
    <div class="relative">
      <img tabindex="0" @keydown="inspect" class="rounded-lg w-full cursor-crosshair" :src="data[mode]" :alt="mode === 'water' ? 'Water detections per usable view' : 'Usable observation count'" @click="inspect">
      <span v-if="pixel" class="absolute pointer-events-none size-3 -translate-1/2 rounded-full border-2 border-white ring-1 ring-black"
        :style="{ left: (pixel.x + .5) / pixel.width * 100 + '%', top: (pixel.y + .5) / pixel.height * 100 + '%' }" />
    </div>
    <div class="flex items-center gap-2 my-2">
      {{ mode === 'water' ? '0%' : '0' }}
      <span class="flex-1 h-2 rounded-full bg-linear-to-r from-[#f4ebd5] to-[#0069b9]" />
      {{ mode === 'water' ? '100%' : data.samples }}
    </div>
    <p class="text-teal-200" aria-live="polite">{{ point }}</p>
    <p>North is up · {{ data.stride * 10 }} m sample spacing. Grey means no usable views. Includes selected dates outside the matched quarters. Sparse views can’t establish year-round water.</p>
  </details>
</template>
