<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Layer, Observation } from '../composables/useObservation'
import type { Analysis } from '../composables/usePreflight'

type Pair = Pick<Observation, 'bbox' | 'grid' | 'preview_stride'> & { images: Observation['images'][] }
const props = defineProps<{ map: LibreMap, token?: string, quarters: number[], quarter: number, days: string[], analysis: Analysis }>()
const emit = defineEmits<{ download: [number], rerun: [] }>()
const { apiBase } = useRuntimeConfig().public
const box = inject<Ref<{ x: number, y: number, w: number, h: number }>>('regionRect')!
const library = inject(libraryKey)!
const pairs = shallowRef<Record<number, Pair>>(library.get('pairs') ?? {})
const failures = reactive<Record<number, string>>({})
const controller = new AbortController()
const cached = ref(false)
const busy = ref(false)
const expired = ref(false)
const error = ref('')
const layer = ref<Layer>('rgb')
const layers: Layer[] = props.analysis === 'vegetation' ? ['rgb', 'ndvi', 'mask'] : ['rgb', 'ndvi', 'ndwi', 'mask']
const split = ref(50)
const pair = shallowRef<Pair>()
const pictures = ref<string[]>([])
const position = ref({})
function place() {
  if (!pair.value) return
  const [w, s, e, n] = pair.value.bbox
  const a = props.map.project([w, n])
  const b = props.map.project([e, s])
  position.value = { left: a.x + 'px', top: a.y + 'px', width: b.x - a.x + 'px', height: b.y - a.y + 'px' }
}
onMounted(() => { props.map.on('move', place) })
onBeforeUnmount(() => { controller.abort(); props.map.off('move', place) })

library.bind({ pairs, pairLayer: layer, split })
function display() {
  pair.value = pairs.value[props.quarter]
  cached.value = !!pair.value
  error.value = failures[props.quarter] || ''
  if (!props.token && !pair.value) {
    expired.value = true
    error.value = 'This preview wasn’t saved before the session ended.'
  }
}
async function load() {
  delete failures[props.quarter]
  display()
  if (busy.value || !props.token) return
  busy.value = true
  try {
    while (!controller.signal.aborted) {
      const q = [props.quarter, ...props.quarters].find(n => props.quarters.includes(n) && !pairs.value[n] && !failures[n])
      if (!q) break
      try {
        const response = await fetch(apiBase.replace(/\/$/, '') + '/api/v1/water-series/preview', {
          method: 'POST', signal: controller.signal, headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ token: props.token, quarter: q }),
        })
        const data = await response.json()
        if (controller.signal.aborted) return
        if (data.downloaded_bytes != null) emit('download', data.downloaded_bytes)
        if (!response.ok) {
          expired.value = response.status === 410
          failures[q] = data.message || 'Imagery unavailable.'
        } else {
          if (!Object.keys(pairs.value).length) library.thumbnail(data.images[0].rgb)
          pairs.value = { ...pairs.value, [q]: data }
        }
      } catch {
        failures[q] = 'Could not load imagery.'
      }
      display()
    }
  } finally {
    busy.value = false
  }
}
watch([pair, layer], async ([data, key], _, cleanup) => {
  pictures.value = []
  if (!data) return
  let stale = false
  cleanup(() => { stale = true })
  try {
    const { previewGrid, projectPreview } = await import('../utils/previewGrid')
    const grid = previewGrid(data)
    const urls = await Promise.all(data.images.map(async images => {
      const img = new Image()
      img.src = images[key]!
      await img.decode()
      return projectPreview(img, grid).toDataURL()
    }))
    if (!stale) { place(); pictures.value = urls }
  } catch {
    if (!stale) { pair.value = undefined; error.value = 'Could not display imagery.' }
  }
})
watch(() => props.quarter, load, { immediate: true })
</script>

<template>
  <section class="mt-4">
    <p v-if="quarters.length" class="text-xs text-neutral mb-2">{{ busy ? 'Loading' : 'Available' }} · {{ Object.keys(pairs).length }}/{{ quarters.length }} quarter previews</p>
    <template v-if="days.length">
      <div class="flex items-center justify-between">
        <strong>Map · Q{{ quarter }}</strong>
        <span v-if="!error && !pictures.length" role="status" class="text-teal-200">Loading preview…</span>
        <span v-else-if="cached && pair" class="text-neutral">Cached preview</span>
      </div>
      <p v-if="error" role="alert">{{ error }} <button v-if="expired" class="underline" @click="emit('rerun')">Rerun report</button>
        <button v-else class="underline" @click="load">Retry</button></p>
      <template v-else>
        <div class="layers" role="group" aria-label="Comparison layer">
          <button v-for="key in layers" :key="key" :aria-pressed="layer === key" @click="layer = key">{{ key === 'mask' ? 'Mask' : key === 'rgb' ? 'True colour' : key.toUpperCase() }}</button>
        </div>
        <p v-if="layer === 'mask'">Cream is other cover. <span v-if="analysis !== 'water'">Green marks vegetation. </span><span v-if="analysis !== 'vegetation'">Blue marks water. </span><span v-if="analysis === 'combined'">Orange marks uncertain cover.</span></p>
        <p v-else-if="layer !== 'rgb'">Brown −1 · cream 0 · {{ layer === 'ndvi' ? 'green' : 'blue' }} +1</p>
      </template>
    </template>
    <Teleport :to="map.getCanvasContainer()">
      <div v-if="days.length && !error && !pictures.length" class="preview-loading" role="status"
        :style="{ left: box.x + box.w / 2 + 'px', top: box.y + box.h / 2 + 'px' }">
        <span class="loading loading-spinner loading-xs" /> Loading Q{{ quarter }} preview…
      </div>
      <div v-if="pictures.length && pair" class="pair" :style="{ ...position, '--split': split + '%' }">
        <img v-for="(src,i) in pictures" :key="i" :src="src" :alt="days[i] + ' ' + layer"
          :style="i ? { clipPath: 'inset(0 0 0 ' + split + '%)' } : {}">
        <span v-if="split > 30" class="stamp left-2">{{ days[0] }}</span>
        <span v-if="split < 70" class="stamp right-2">{{ days[1] }}</span>
        <span class="handle" :style="{ left: split + '%' }">‹ ›</span>
        <input v-model.number="split" type="range" min="0" max="100" step="0.5" aria-label="Image divider"
          @mousedown.stop @touchstart.stop @pointerdown.stop @keydown.stop @dblclick.stop>
      </div>
    </Teleport>
  </section>
</template>

<style scoped>
.preview-loading { position: absolute; translate: -50% -50%; padding: 9px 14px; display: flex; align-items: center; gap: 8px; white-space: nowrap; background: #101214ed; color: white; border-radius: 6px; pointer-events: none; }
.pair { position: absolute; pointer-events: none; box-shadow: 0 0 0 1px #fff8; }
.stamp { position: absolute; top: 8px; padding: 4px 8px; background: #0c161cdb; border-radius: 6px; color: white; font: 500 12px/16px system-ui; }
.pair img, .pair input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; }
.pair input { pointer-events: auto; cursor: ew-resize; touch-action: none; opacity: 0; }
.handle { position: absolute; top: 50%; translate: -50% -50%; background: white; color: #142d30; border-radius: 100%; width: 38px; height: 38px; text-align: center; font: bold 21px/36px sans-serif; box-shadow: 0 2px 10px #0006; }
.pair:focus-within .handle { outline: 3px solid #14b8a6; }
.pair::before { content: ''; position: absolute; inset-block: 0; left: var(--split); width: 2px; background: white; box-shadow: 0 0 5px #0009; z-index: 1; }
.handle { z-index: 2; }
</style>
