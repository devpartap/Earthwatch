<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Analysis } from '../composables/usePreflight'
import type { Layer, Observation } from '../composables/useObservation'
import type { Square } from '../utils/square'

const { landIndices = false, analysis: initialAnalysis, map, square, dimensions, name, credits } = defineProps<{
  landIndices?: boolean, analysis: Analysis, map: LibreMap, square: Square, dimensions: string, name: string, credits: string
}>()
const emit = defineEmits<{ edit: [], reset: [] }>()
const { mode: analysis, day, result, pending, phase, resolution, downloaded, error, nearby, measure } = useObservation(square, initialAnalysis, landIndices)
const stages = Object.values(observationStages)
const step = computed(() => stages.indexOf(phase.value))
const { layer, opacity, visible, status } = useObservationLayers(map, result)
const { hectares, area } = useArea()
const layers = computed<Partial<Record<Layer, string>>>(() => ({
  rgb: 'True Colour',
  ...(analysis.value !== 'vegetation' && { ndwi: 'NDWI' }),
  ...(analysis.value !== 'water' && { ndvi: 'NDVI' }),
  ...(landIndices && { mndwi: 'MNDWI', ndwi20: 'Paired NDWI', ndmi: 'NDMI', ndbi: 'NDBI', bsi: 'BSI' }),
  mask: analysis.value === 'water' ? 'Water Mask' : 'Cover Mask',
}))
const today = new Date().toISOString().slice(0, 10)
const date = new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' })
const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 2, minimumFractionDigits: 2 })
const formatDay = (value: string) => date.format(new Date(value))
const report = useTemplateRef('report')
const editingDate = ref(false)
const dateInput = useTemplateRef('dateInput')
const { chat, ask, thinking, turns, archive, selectionReason } = useFollowUp(name, result, choose, rerun)
const { currentQuestion } = chat
watchEffect(() => {
  chat.busy.value = pending.value || thinking.value
  chat.follow.value = result.value ? ask : undefined
})
watch(() => turns.value.length, length => {
  if (!length) return
  report.value?.showLatest()
})

function rerun(value: string, add?: 'ndvi' | 'ndwi' | 'combined') {
  if (add) {
    analysis.value = 'combined'
    choose(add === 'combined' ? 'mask' : add)
  }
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

function choose(key: Layer) {
  layer.value = key
  visible.value = true
  if (!opacity.value) opacity.value = 100
}

const library = inject(libraryKey)!
const observations = shallowRef<Observation[]>(library.get<Observation[]>('observations') ?? [])
const active = ref(library.get<number>('active') ?? -1)
function view(index: number) {
  const data = observations.value[index]
  if (!data) return
  if (result.value === data) return
  if (result.value) chat.remember(result.value)
  active.value = index
  analysis.value = data.selection.analysis ?? initialAnalysis
  result.value = data
  day.value = data.selection.day
  resolution.value = data.grid.transform[0]
  error.value = ''
  chat.requested.value = day.value
  currentQuestion.value = 'View observation · ' + day.value
}
const restored = observations.value[active.value]
if (restored) {
  analysis.value = restored.selection.analysis ?? initialAnalysis
  result.value = restored
  resolution.value = restored.grid.transform[0]
  day.value = restored.selection.day
}
watch([result, error], () => report.value?.refresh(), { flush: 'post' })
library.bind({ observationAnalysis: analysis, active, observations, layer, visible, opacity, hectares })
watch(result, data => {
  if (!data) active.value = -1
  else if (!observations.value.includes(data)) {
    observations.value = [...observations.value, data]
    active.value = observations.value.length - 1
    library.thumbnail(data.images.rgb)
    library.save({ layer: layer.value, opacity: opacity.value, visible: visible.value })
  }
})
onMounted(() => {
  if (restored) return
  const observation = chat.requested.value
  if (!observation) currentQuestion.value = 'Find a recent clear view'
  if (library.get('measuring')) {
    day.value = observation === 'recent' ? '' : observation || ''
    nextTick(() => { error.value = 'No completed result for this request. Retry to measure this area.' })
    return
  }
  library.save({ measuring: true })
  rerun(!observation || observation === 'recent' ? '' : observation)
})
</script>

<template>
  <WaterPanel :resolution="resolution" v-model:hectares="hectares" :bytes="result?.downloaded_bytes ?? (pending ? downloaded : undefined)" ref="report" :processing="pending" :map="map" :square="square" :name="name">
    <template #subtitle>
      <span aria-live="polite">{{ result ? formatDay(result.acquired) + ' · ' + (visible && opacity ? layers[layer] : 'Overlay hidden') : pending ? phase : error ? 'Observation unavailable' : 'Single observation' }}</span>
    </template>
    <select v-if="observations.length > 1 || (!result && observations.length)" aria-label="Saved observations" class="mb-3 bg-zinc-800 rounded-lg p-2 w-full" :disabled="pending || thinking" :value="active" @change="view(Number(($event.target as HTMLSelectElement).value))">
      <option disabled value="-1">Open a saved observation</option>
      <option v-for="(item,i) in observations" :key="i" :value="i">{{ item.selection.day }} · {{ item.selection.analysis ?? initialAnalysis }} · {{ item.scene_id }}</option>
    </select>
    <details v-if="archive.length" class="mb-3">
      <summary class="cursor-pointer text-neutral">Earlier messages</summary>
      <p v-for="(text, i) in archive" :key="i" class="mt-2">{{ text }}</p>
    </details>
    <p class="bubble">{{ currentQuestion }}</p>
    <div v-if="result" class="reveal">
      <div role="status">
        <div class="grid gap-2" :class="{ 'grid-cols-2': analysis === 'combined' }">
          <div v-if="result.water_km2 != null" class="text-sky-200">Candidate water
            <p class="text-xl font-medium text-white">{{ area(result.water_km2!) }}</p>
          </div>
          <div v-if="result.green_km2 != null" class="text-emerald-200">Candidate green cover
            <p class="text-xl font-medium text-white">{{ area(result.green_km2!) }}</p>
          </div>
        </div>
        <p v-if="analysis === 'combined'" class="mt-2">Water / green · {{ result.water_to_green?.toPrecision(3) ?? 'No green cover' }} · {{ area(result.unclear_km2!) }} unclear</p>
        <div class="track"><div :style="{ width: result.coverage * 100 + '%' }" /></div>
        <div class="flex justify-between gap-1 flex-wrap">
          <span>{{ percent.format(result.coverage) }} usable</span>
          <span class="text-amber-100">{{ area(result.missing_km2!) }} excluded</span>
        </div>
      </div>
      <div role="group" aria-label="Observation layer" class="layers" :class="{ extended: landIndices }">
        <button v-for="(label, key) in layers" :key="key" :aria-pressed="layer === key"
          @click="choose(key)">{{ label }}</button>
      </div>
      <div :key="layer" class="legend reveal">
        <template v-if="layer === 'rgb'"><i class="rgb" />B04 · B03 · B02 <i />No data</template>
        <template v-else-if="layer === 'mask'"><template v-if="analysis !== 'vegetation'"><i style="background:#00a0eb"/>Water</template>
          <template v-if="analysis !== 'water'"><i style="background:#23af57"/>Green</template>
          <template v-if="analysis === 'combined'"><i style="background:#f5992f"/>Unclear</template> <i style="background:#f4ebd5"/>Other usable <i/>Excluded</template>
        <template v-else>−1 <i class="ramp"/> 0 <i class="ramp" :class="['ndwi', 'ndwi20', 'mndwi'].includes(layer) ? 'blue' : 'green'"/> +1 <i/>Excluded</template>
      </div>
      <p v-if="result.land && layer === 'ndmi'" class="text-amber-100 mb-2">
        Experimental NDMI · {{ result.land.vegetated }} usable {{ result.land.resolution_m }} m cells with NDVI &gt; {{ result.land.threshold }}.
        Grey includes non-green cells. This moisture signal cannot diagnose plant stress.
      </p>
      <p v-if="result.land && (layer === 'ndwi20' || layer === 'mndwi')" class="text-amber-100 mb-2">
        Experimental · {{ result.land.paired }} shared {{ result.land.resolution_m }} m cells.
        <template v-if="result.land.paired">NDWI and MNDWI disagree on {{ result.land.different }} at a zero cutoff. Check true colour near buildings.</template>
      </p>
      <div v-if="result.land && (layer === 'ndbi' || layer === 'bsi')" class="text-xs space-y-1 mb-2">
        <p class="text-amber-200">Experimental · {{ result.land.resolution_m }} m · {{ layer === 'ndbi' ? 'High NDBI can indicate buildings or bare soil.' : 'High BSI suggests exposed soil. Compare with NDBI and true colour.' }}</p>
        <p v-if="result.land.usable_cells">{{ result.land.usable_cells }} usable cells in the square.
          Of {{ result.land.positive_ndbi }} with positive NDBI, {{ result.land.both_positive }} also have positive BSI.</p>
        <p v-else>No complete usable {{ result.land.resolution_m }} m cells in this square.</p>
        <p>Seasonal validation is pending. These signals cannot establish urban growth.</p>
      </div>
      <div class="flex items-center gap-2">
        <button class="tool" :aria-label="visible ? 'Hide layer' : 'Show layer'" :aria-pressed="visible" @click="visible = !visible">
          <svg viewBox="0 0 24 24"><path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3"/><path v-if="!visible" d="M3 3l18 18"/></svg>
        </button>
        <input v-model.number="opacity" type="range" class="min-w-0 flex-1 h-10 accent-white" aria-label="Layer opacity" :disabled="!visible" min="0" max="100">
        <span class="w-10 text-center">{{ opacity }}%</span>
        <a class="tool" :href="result.images[layer]" :download="result.scene_id + '-' + layer + '.jpg'" :aria-label="'Download ' + layers[layer] + ' JPEG'" title="Download original JPEG">
          <svg viewBox="0 0 24 24"><path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/></svg>
        </a>
      </div>
      <p v-if="status === 'loading'" role="status">Aligning imagery…</p>
      <p v-if="status === 'failed'" role="alert">Overlay unavailable. Download the JPEG to inspect it.</p>
    </div>
    <form v-if="!result || editingDate" @submit.prevent="submitDate">
      <label v-if="!pending && (editingDate || day)" class="block text-sm">Observation date · UTC
        <input ref="dateInput" v-model="day" type="date" min="2016-01-01" :max="today" :disabled="thinking">
      </label>
      <div v-if="error" role="alert" class="text-amber-100 my-3">
        {{ error }}
        <div v-if="nearby.length" class="flex flex-wrap items-center gap-2 mt-2 text-white">
          Try a nearby acquisition
          <button v-for="value in nearby" :key="value" type="button" class="action" @click="day = value">{{ formatDay(value) }}</button>
        </div>
      </div>
      <div v-if="pending" role="status" class="acquisition reveal">
        <progress class="progress progress-primary w-full mb-2" aria-label="Observation stages completed"
          :value="Math.max(0, step)" :max="stages.length" />
        <ol class="grid gap-1 mb-4">
          <li class="flex items-center gap-1" v-for="(label, i) in stages" :key="label" :aria-current="i === step ? 'step' : undefined"
            :class="i === step ? 'text-teal-200 font-medium' : 'text-[#bfc5c9]'">
            <span class="grid w-5 shrink-0 place-items-center">
              <span v-if="i === step" aria-hidden="true"
                class="size-3.5 rounded-full border-2 border-teal-200/30 border-t-teal-200 motion-safe:animate-spin" />
              <template v-else>{{ i < step ? '✓' : i + 1 }}</template>
            </span>
            {{ label }}
          </li>
        </ol>
        <p class="font-medium text-sm">{{ day ? 'Observation date' : 'Search window' }}</p>
        <p class="text-neutral mt-1">{{ day ? day + ' UTC' : 'Last 3 months' }}</p>
        <dl class="spectral-bands">
          <dt>Visible</dt><dd>B02 Blue · B03 Green · B04 Red</dd>
          <dt>Infrared</dt><dd>B08 Near-infrared{{ landIndices ? " · B11 Shortwave infrared" : "" }}</dd>
          <dt>Quality</dt><dd>SCL scene classification</dd>
        </dl>
      </div>
      <div v-else class="flex gap-2 mt-3">
        <button class="btn btn-primary rounded-lg flex-1 h-11" :disabled="thinking">{{ day ? 'Measure cover' : error ? 'Retry recent search' : 'Find a clear view' }}</button>
        <button v-if="!day && !editingDate" class="action" type="button" :disabled="thinking" @click="changeDate">Choose date</button>
        <button v-if="day" class="action" type="button" :disabled="thinking" @click="day = ''; submitDate()">Last 3 months</button>
      </div>
    </form>
    <div v-if="result && !editingDate" class="text-[#c3c7cb] leading-relaxed">
      <p v-if="result.coverage < 0.5" class="mb-2 text-amber-100">Most of this square is unknown. This is a partial view.</p>
      <details class="report-info">
        <summary class="report-toggle">Info</summary>
        <p>Selected square · {{ dimensions }}</p>
        <p>Sentinel-2{{ result.scene_id.match(/^S2([A-Z])_/)?.[1] }} L2A · {{ result.grid.transform[0] }} m grid</p>
        <p>{{ selectionReason }}</p>
        <p v-if="result.preview_stride > 1">Preview sampled every {{ result.preview_stride }} pixels. Counts use the full grid.</p>
        <p>The square can include nearby features or miss parts of the named place. <template v-if="analysis !== 'vegetation'">Vegetation can hide water. </template>Excluded pixels are unknown.</p>
        <p v-if="analysis !== 'water'">Greenness alone cannot identify forests or plant health.</p>
        <strong class="block mt-4 mb-2">Technical details</strong>
        <div class="grid gap-2 reveal">
          <p v-for="tile in result.sources ?? [result]" :key="tile.scene_id">
            {{ tile.acquired }}<br>
            <a class="underline text-sky-200" :href="tile.source" target="_blank" rel="noopener noreferrer">{{ tile.scene_id }} ↗</a>
          </p>
          <p>{{ result.method }}</p>
          <p v-if="result.land">Experimental layers use a {{ result.land.resolution_m }} m B11 grid.<template v-if="resolution === 10"> Four clear 10 m cells are averaged per B11 cell.</template> MNDWI uses B03 and B11 on the same cells as paired NDWI. NDMI uses B08 and B11 where NDVI exceeds {{ result.land.threshold }}. NDBI reverses that band order. BSI also uses B04 and B02.</p>
          <p v-if="analysis !== 'vegetation'">NDWI = (B03 − B08) / (B03 + B08). The provisional rule counts NDWI &gt; {{ result.threshold }}.</p>
          <p v-if="analysis !== 'water'">NDVI = (B08 − B04) / (B08 + B04). The provisional cutoff is {{ result.green_threshold }}.</p>
          <p v-if="analysis === 'combined'">Pixels above both thresholds are unclear and excluded from both areas.</p>
          <p>20 m scene classes {{ result.scl_classes.join(', ') }} aligned to the {{ resolution }} m grid. Each requested index needs valid reflectances and a positive denominator. RGB can show clouds and shadows.</p>
          <p>{{ result.usable_pixels.toLocaleString() }} usable ({{ area(result.usable_km2!) }}) · {{ result.square_pixels.toLocaleString() }} in the square.</p>
          <p>EPSG:{{ result.grid.epsg }} · {{ result.grid.shape.join(' × ') }} pixels</p>
          <p>{{ result.attribution }}</p>
          <p v-if="credits">{{ credits }}</p>
        </div>
      </details>
    </div>
    <div class="flex gap-4 mt-2 justify-between items-center">
      <button v-if="result" class="action" :disabled="thinking" :aria-expanded="editingDate" @click="changeDate">{{ editingDate ? 'Cancel' : 'Change date' }}</button>
      <button class="action" @click="chat.clear(); emit('reset')">Reset</button>
      <button class="edit-area" @click="chat.remember(result); emit('edit')">Edit area</button>
    </div>
    <div v-if="turns.length || thinking" role="log" aria-label="Follow-ups" class="follow-ups text-sm">
      <p v-for="(text, i) in turns" :key="i" :class="i % 2 ? 'leading-relaxed' : 'bubble'">{{ text }}</p>
      <p v-if="thinking" role="status" class="text-teal-200">Checking your question…</p>
    </div>
  </WaterPanel>
</template>
