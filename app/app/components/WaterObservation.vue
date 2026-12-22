<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Analysis } from '../composables/usePreflight'
import type { Layer } from '../composables/useObservation'
import type { Square } from '../utils/square'

const { analysis, map, square, dimensions, name, credits } = defineProps<{
  analysis: Analysis, map: LibreMap, square: Square, dimensions: string, name: string, credits: string
}>()
const emit = defineEmits<{ edit: [], reset: [], processing: [value: boolean] }>()
const { day, result, pending, error, nearby, measure } = useObservation(square, analysis)
const { layer, opacity, visible, status } = useObservationLayers(map, result)
const layers: Partial<Record<Layer, string>> = {
  rgb: 'True Colour',
  ...(analysis !== 'vegetation' && { ndwi: 'NDWI' }),
  ...(analysis !== 'water' && { ndvi: 'NDVI' }),
  mask: analysis === 'water' ? 'Water Mask' : 'Cover Mask',
}
const today = new Date().toISOString().slice(0, 10)
const date = new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' })
const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 2, minimumFractionDigits: 2 })
const formatDay = (value: string) => date.format(new Date(value))
const report = useTemplateRef('report')
const editingDate = ref(false)
const dateInput = useTemplateRef('dateInput')
const { chat, ask, thinking, turns, archive, selectionReason } = useFollowUp(name, result, choose, rerun)
const { currentQuestion } = chat
watch(pending, value => emit('processing', value))
watchEffect(() => {
  chat.busy.value = pending.value || thinking.value
  chat.follow.value = result.value ? ask : undefined
})
watch(() => turns.value.length, length => {
  if (!length) return
  report.value?.showLatest()
})

function rerun(value: string) {
  editingDate.value = false
  day.value = value
  chat.requested.value = value || 'recent'
  measure()
}

function submitDate() {
  chat.remember(result.value)
  currentQuestion.value = day.value ? `Measure cover on ${day.value} UTC` : 'Find a recent clear view'
  rerun(day.value)
}

async function changeDate() {
  editingDate.value = !editingDate.value
  if (!editingDate.value) return
  day.value = result.value?.selection.day ?? ''
  await nextTick()
  dateInput.value?.focus()
}

function choose(key: keyof typeof layers) {
  layer.value = key
  visible.value = true
  if (!opacity.value) opacity.value = 100
}

watch([result, error], () => report.value?.refresh(), { flush: 'post' })
onMounted(() => {
  const observation = chat.requested.value
  if (!observation) currentQuestion.value = 'Find a recent clear view'
  rerun(!observation || observation === 'recent' ? '' : observation)
})
</script>

<template>
  <WaterPanel ref="report" :map="map" :square="square" :name="name">
    <template #subtitle>
      {{ result ? formatDay(result.acquired) + ' · ' + (visible && opacity ? layers[layer] : 'Overlay hidden') : pending ? 'Measuring cover…' : error ? 'Observation unavailable' : 'Single observation' }}
    </template>
    <details v-if="archive.length" class="mb-3">
      <summary class="cursor-pointer text-neutral">Earlier messages</summary>
      <p v-for="(text, i) in archive" :key="i" class="mt-2">{{ text }}</p>
    </details>
    <p class="bubble">{{ currentQuestion }}</p>
    <p class="text-xs text-teal-200 mb-2 font-semibold">EarthWatch</p>
    <div v-if="result" class="reveal">
      <div class="reading" role="status">
        <div class="grid gap-2" :class="{ 'grid-cols-2': analysis === 'combined' }">
          <div v-if="result.water_km2 != null" class="text-sky-200">Candidate water
            <p class="text-xl font-medium text-white">{{ result.water_km2 }} km²</p>
          </div>
          <div v-if="result.green_km2 != null" class="text-emerald-200">Candidate green cover
            <p class="text-xl font-medium text-white">{{ result.green_km2 }} km²</p>
          </div>
        </div>
        <p v-if="analysis === 'combined'" class="mt-2">Water / green · {{ result.water_to_green?.toPrecision(3) ?? 'No green cover' }} · {{ result.unclear_km2 }} km² unclear</p>
        <p v-if="result.green_threshold != null">Provisional NDVI &gt; {{ result.green_threshold }} · Greenness alone cannot identify forests or plant health.</p>
        <div class="track"><div :style="{ width: result.coverage * 100 + '%' }" /></div>
        <div class="flex justify-between gap-1 flex-wrap">
          <span>{{ percent.format(result.coverage) }} usable</span>
          <span class="text-amber-100">{{ result.missing_km2 }} km² excluded</span>
        </div>
      </div>
      <div role="group" aria-label="Observation layer" class="layers">
        <button v-for="(label, key) in layers" :key="key" :aria-pressed="layer === key"
          @click="choose(key)">{{ label }}</button>
      </div>
      <div :key="layer" class="legend reveal">
        <template v-if="layer === 'rgb'"><i class="rgb" />B04 · B03 · B02 <i />No data</template>
        <template v-else-if="layer === 'mask'"><template v-if="analysis !== 'vegetation'"><i style="background:#00a0eb"/>Water</template>
          <template v-if="analysis !== 'water'"><i style="background:#23af57"/>Green</template>
          <template v-if="analysis === 'combined'"><i style="background:#f5992f"/>Unclear</template> <i style="background:#f4ebd5"/>Other usable <i/>Excluded</template>
        <template v-else>−1 <i class="ramp"/> 0 <i class="ramp" :class="layer === 'ndvi' ? 'green' : 'blue'"/> +1 <i/>Excluded</template>
      </div>
      <div class="flex items-center gap-2">
        <button class="tool" :aria-label="visible ? 'Hide layer' : 'Show layer'" :aria-pressed="visible" @click="visible = !visible">
          <svg viewBox="0 0 24 24"><path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3"/><path v-if="!visible" d="M3 3l18 18"/></svg>
        </button>
        <input v-model.number="opacity" type="range" class="min-w-0 flex-1 h-10 accent-white" aria-label="Layer opacity" :disabled="!visible" min="0" max="100">
        <span class="w-10 text-center">{{ opacity }}%</span>
        <a class="tool" :href="result.images[layer]" :download="result.scene_id + '-' + layer + '.png'" :aria-label="'Download ' + layers[layer] + ' PNG'" title="Download original PNG">
          <svg viewBox="0 0 24 24"><path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/></svg>
        </a>
      </div>
      <p v-if="status === 'loading'" role="status">Aligning imagery…</p>
      <p v-if="status === 'failed'" role="alert">Overlay unavailable. Download the PNG to inspect it.</p>
      <MapDownload :bytes="result.downloaded_bytes" />
      <p v-if="result.preview_stride > 1">Preview sampled every {{ result.preview_stride }} pixels. Counts use the full grid.</p>
    </div>
    <div class="summary">
      <div class="flex flex-wrap justify-between gap-1"><span>Selected square</span><strong>{{ dimensions }}</strong></div>
      <div class="flex justify-between"><span>Sentinel-2{{ result?.scene_id.match(/^S2([A-Z])_/)?.[1] }} L2A{{ pending ? ' archive' : '' }}</span><strong>{{ result?.grid.transform[0] ?? 10 }} m grid</strong></div>
    </div>
    <form v-if="!result || editingDate" @submit.prevent="submitDate">
      <label v-if="!pending && (editingDate || day)" class="block text-sm">Observation date · UTC
        <input ref="dateInput" v-model="day" type="date" min="2016-01-01" :max="today" :disabled="thinking">
      </label>
      <div v-if="error" role="alert" class="text-amber-100 my-3">
        {{ error }}
        <div v-if="nearby.length" class="flex flex-wrap items-center gap-2 mt-2 text-white">
          Try a nearby acquisition
          <button v-for="value in nearby" :key="value" type="button" class="chip" @click="day = value">{{ formatDay(value) }}</button>
        </div>
      </div>
      <div v-if="pending" role="status" class="acquisition reveal">
        <p class="font-medium text-sm">{{ day ? 'Retrieving satellite imagery…' : 'Searching the satellite archive…' }}</p>
        <p class="text-neutral mt-1">{{ day ? day + ' UTC' : 'Last 3 months' }}</p>
        <dl class="spectral-bands">
          <dt>Visible</dt><dd>B02 Blue · B03 Green · B04 Red</dd>
          <dt>Infrared</dt><dd>B08 Near-infrared</dd>
          <dt>Quality</dt><dd>SCL scene classification</dd>
        </dl>
      </div>
      <div v-else class="flex gap-2 mt-3">
        <button class="btn btn-primary rounded-full flex-1 h-11" :disabled="thinking">{{ day ? 'Measure cover' : error ? 'Retry recent search' : 'Find a clear view' }}</button>
        <button v-if="!day && !editingDate" class="chip" type="button" :disabled="thinking" @click="changeDate">Choose date</button>
        <button v-if="day" class="chip" type="button" :disabled="thinking" @click="day = ''; submitDate()">Last 3 months</button>
      </div>
    </form>
    <div v-if="result && !editingDate" class="text-[#c3c7cb] leading-relaxed">
      <p v-if="result.coverage < 0.5" class="mb-2 text-amber-100">Most of this square is unknown. This is a partial view.</p>
      <p class="mb-2">{{ selectionReason }}</p>
      <p>The square can include nearby features or miss parts of the named place. <template v-if="analysis !== 'vegetation'">Vegetation can hide water. </template>Excluded pixels are unknown.</p>
      <details class="mt-2">
        <summary class="py-2 cursor-pointer text-white font-medium">Technical details</summary>
        <div class="grid gap-2 reveal">
          <p>{{ result.acquired }}<br><a class="underline text-sky-200" :href="result.source" target="_blank" rel="noopener noreferrer">{{ result.scene_id }} ↗</a></p>
          <p>{{ result.method }}</p>
          <p v-if="analysis !== 'water'">NDWI = (B03 − B08) / (B03 + B08). The provisional rule counts NDWI &gt; {{ result.threshold }}.</p>
          <p v-if="analysis !== 'water'">NDVI = (B08 − B04) / (B08 + B04). The provisional cutoff is {{ result.green_threshold }}.</p>
          <p v-if="analysis === 'combined'">Pixels above both thresholds are unclear and excluded from both areas.</p>
          <p>20 m scene classes {{ result.scl_classes.join(', ') }} aligned to the 10 m grid. Each requested index needs valid reflectances and a positive denominator. RGB can show clouds and shadows.</p>
          <p>{{ result.usable_pixels.toLocaleString() }} usable ({{ result.usable_km2 }} km²) · {{ result.square_pixels.toLocaleString() }} in the square.</p>
          <p>EPSG:{{ result.grid.epsg }} · {{ result.grid.shape.join(' × ') }} pixels</p>
          <p>{{ result.attribution }}</p>
        </div>
      </details>
    </div>
    <div class="flex gap-2 mt-3 justify-between">
      <button v-if="result" class="chip flex-1" :disabled="thinking" :aria-expanded="editingDate" @click="changeDate">{{ editingDate ? 'Cancel' : 'Change date' }}</button>
      <button class="chip" @click="chat.remember(result); emit('edit')">Edit area</button>
      <button class="chip" @click="chat.clear(); emit('reset')">Reset</button>
    </div>
    <p v-if="credits" class="mt-3 text-neutral">{{ credits }}</p>
    <div role="log" aria-label="Follow-ups" class="text-sm">
      <p v-for="(text, i) in turns" :key="i" :class="i % 2 ? 'leading-relaxed' : 'bubble'">{{ text }}</p>
      <p v-if="thinking" role="status" class="text-teal-200">Checking your question…</p>
    </div>
  </WaterPanel>
</template>
