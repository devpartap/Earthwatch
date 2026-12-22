<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Square } from '../utils/square'

const { map, square, dimensions, name, credits } = defineProps<{
  map: LibreMap, square: Square, dimensions: string, name: string, credits: string
}>()
const emit = defineEmits<{ edit: [], reset: [], processing: [value: boolean] }>()
const { day, result, pending, error, nearby, measure } = useObservation(square)
const { layer, opacity, visible, status } = useObservationLayers(map, result)
const layers = { rgb: 'True Colour', ndwi: 'NDWI', mask: 'Water Mask' }
const today = new Date().toISOString().slice(0, 10)
const date = new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' })
const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 2, minimumFractionDigits: 2 })
const formatDay = (value: string) => date.format(new Date(value))
const collapsed = ref(false)
const editingDate = ref(false)
const dateInput = useTemplateRef('dateInput')
const panel = useTemplateRef('panel')
const body = useTemplateRef('body')
const { chat, ask, thinking, turns, archive, selectionReason } = useFollowUp(name, result, choose, rerun)
const { currentQuestion } = chat
watch(pending, value => emit('processing', value))
watchEffect(() => {
  chat.busy.value = pending.value || thinking.value
  chat.follow.value = result.value ? ask : undefined
})
watch(() => turns.value.length, async length => {
  if (!length) return
  collapsed.value = false
  await nextTick()
  body.value?.scrollTo(0, body.value.scrollHeight)
})

function rerun(value: string) {
  editingDate.value = false
  day.value = value
  chat.requested.value = value || 'recent'
  measure()
}

function submitDate() {
  chat.remember(result.value)
  currentQuestion.value = day.value ? `Measure water on ${day.value} UTC` : 'Find a recent clear view'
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

function frame() {
  if (!panel.value) return
  const { west, south, east, north } = square.bounds
  const { clientWidth: w, clientHeight: h } = map.getContainer()
  const side = w >= 800 || (h <= 520 && w > h)
  const space = panel.value.getBoundingClientRect()
  map.fitBounds([[west, south], [east, north]], {
    linear: true, duration: 480,
    padding: {
      top: Math.min(h * .28, w < 365 ? 165 : 100),
      left: side ? space.right + 30 : 22,
      right: side ? 46 : 22,
      // fitBounds adds the chat camera padding, which is no longer needed here.
      bottom: (side ? 52 : h - space.top + 18) - (map.getPadding().bottom ?? 0),
    },
  })
}
watch([collapsed, result, error], async () => {
  await nextTick()
  body.value?.scrollTo(0, 0)
  frame()
})
onMounted(() => {
  const observation = chat.requested.value
  if (!observation) currentQuestion.value = 'Find a recent clear water view'
  rerun(!observation || observation === 'recent' ? '' : observation)
  frame()
  map.on('resize', frame)
})
onBeforeUnmount(() => { map.off('resize', frame) })
</script>

<template>
  <section ref="panel" class="observation" aria-label="Water observation">
    <div class="flex items-center gap-2 px-4 py-3">
      <button class="flex-1 min-w-0 text-left" :aria-expanded="!collapsed" @click="collapsed = !collapsed">
        <span class="block truncate text-base font-semibold" :title="name">{{ name }}</span>
        <span class="block text-xs text-neutral mt-0.5">
          {{ result ? formatDay(result.acquired) + ' · ' + (visible && opacity ? layers[layer] : 'Overlay hidden') : pending ? 'Measuring water…' : error ? 'Observation unavailable' : 'Single observation' }}
        </span>
      </button>
      <button class="tool" aria-label="Fit selected area" title="Fit selected area" @click="frame">
        <svg viewBox="0 0 24 24"><path d="M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5"/><circle cx="12" cy="12" r="3"/></svg>
      </button>
      <button class="tool" :aria-label="collapsed ? 'Expand observation' : 'Collapse observation'" :aria-expanded="!collapsed" @click="collapsed = !collapsed">
        <svg viewBox="0 0 24 24" :class="{ 'rotate-180': collapsed }"><path d="m6 9 6 6 6-6"/></svg>
      </button>
    </div>
    <div v-show="!collapsed" ref="body" class="overflow-y-auto overscroll-contain px-4 pb-4">
      <details v-if="archive.length" class="mb-3">
        <summary class="cursor-pointer text-neutral">Earlier messages</summary>
        <p v-for="(text, i) in archive" :key="i" class="mt-2">{{ text }}</p>
      </details>
      <p class="bubble">{{ currentQuestion }}</p>
      <p class="text-xs text-teal-200 mb-2 font-semibold">EarthWatch</p>
      <div v-if="result" class="reveal">
        <div class="reading" role="status">
          <div class="flex items-center gap-2 text-sm">
            <svg viewBox="0 0 24 24"><path d="M12 2C9 7 5 11 5 15a7 7 0 0 0 14 0c0-4-4-8-7-13Z"/></svg>
            Candidate open water
          </div>
          <div class="text-[36px] tracking-tight font-medium leading-tight mt-1 text-white">{{ result.water_km2 }} <span class="text-xl">km²</span></div>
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
          <template v-else-if="layer === 'mask'"><i style="background:#00a0eb"/>Water <i style="background:#f4ebd5"/>Other usable <i/>Excluded</template>
          <template v-else>−1 <i class="ramp"/> 0 <i class="ramp blue"/> +1 <i/>Excluded</template>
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
          <button class="btn btn-primary rounded-full flex-1 h-11" :disabled="thinking">{{ day ? 'Measure water' : error ? 'Retry recent search' : 'Find a clear view' }}</button>
          <button v-if="!day && !editingDate" class="chip" type="button" :disabled="thinking" @click="changeDate">Choose date</button>
          <button v-if="day" class="chip" type="button" :disabled="thinking" @click="day = ''; submitDate()">Last 3 months</button>
        </div>
      </form>
      <div v-if="result && !editingDate" class="text-[#c3c7cb] leading-relaxed">
        <p v-if="result.coverage < 0.5" class="mb-2 text-amber-100">Most of this square is unknown. This is a partial view.</p>
        <p class="mb-2">{{ selectionReason }}</p>
        <p>The square may include nearby rivers, ponds and coastal water. Vegetation can hide water. Excluded pixels are unknown.</p>
        <details class="mt-2">
          <summary class="py-2 cursor-pointer text-white font-medium">Technical details</summary>
          <div class="grid gap-2 reveal">
            <p>{{ result.acquired }}<br><a class="underline text-sky-200" :href="result.source" target="_blank" rel="noopener noreferrer">{{ result.scene_id }} ↗</a></p>
            <p>{{ result.method }} · NDWI = (B03 − B08) / (B03 + B08). The provisional rule counts NDWI &gt; {{ result.threshold }}.</p>
            <p>20 m scene classes {{ result.scl_classes.join(', ') }} aligned to the 10 m grid. Only valid green and near-infrared reflectances with a positive sum count. RGB can show clouds and shadows.</p>
            <p>{{ result.water_pixels.toLocaleString() }} water pixels · {{ result.usable_pixels.toLocaleString() }} usable ({{ result.usable_km2 }} km²) · {{ result.square_pixels.toLocaleString() }} in the square.</p>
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
    </div>
  </section>
</template>

<style>
@keyframes observation-in { from { opacity: 0; transform: translateY(12px); } }
@media (min-width: 365px) and (max-width: 440px) {
  main:has(.observation) .map-switch { top: 12px; right: 50px; }
  main:has(.observation) .map-switch button { padding-inline: 9px; }
  main:has(.observation) .brand { font-size: 15px; padding-inline: 10px; }
}
main.active .composer:has(.observation) {
  left: 24px; bottom: 42px; translate: none; width: min(390px,45vw); transition: none;
}
.composer:has(.observation) .input { height: 54px; padding: 6px 7px 6px 16px; font-size: 16px; }
.preview-stack:has(.observation) > .conversation { display: none; }
.observation .bubble { background: #ffffff12; border-radius: 16px 16px 3px 16px; margin: 12px 0 12px auto; padding: 9px 13px; width: fit-content; max-width: 92%; font-size: 14px; }
.observation .bubble:first-child { margin-top: 0; }
.observation {
  width: 100%; max-height: calc(100dvh - 195px); min-height: 0;
  display: flex; flex-direction: column;
  font-size: 12px; line-height: 1.5; font-variant-numeric: tabular-nums;
  color: #fafafa; background: rgb(10 12 15 / 93%); backdrop-filter: blur(22px);
  border: 1px solid #ffffff30; border-radius: 24px; box-shadow: 0 12px 48px #0005;
  animation: observation-in .34s cubic-bezier(.2,.8,.2,1); overflow-wrap: anywhere;
  scrollbar-width: thin; scrollbar-color: #fff3 transparent;
}
.observation button:enabled, .observation input:enabled { cursor: pointer; }
.observation .tool, .observation .chip {
  display: grid; place-items: center; border-radius: 99px; background: #ffffff0d;
  border: 1px solid #ffffff19; min-height: 40px; padding: 0 12px; transition: background .16s;
}
.observation .tool { width: 40px; flex: none; padding: 0; }
.observation :is(.chip,.tool):hover { background: #fff2; }
.observation svg { width: 18px; height: 18px; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; fill: none; transition: transform .25s; }
.observation .summary { display: grid; gap: 6px; padding: 12px 0; margin: 8px 0 12px; border-block: 1px solid #fff2; color: #bfc5c9; }
.observation strong { color: white; font-weight: 500; }
.observation input[type=date] { display: block; width: 100%; min-width: 0; padding: 10px 14px; margin-top: 8px; color-scheme: dark; background: #ffffff0d; border-radius: 14px; border: 1px solid #fff3; font-size: 16px; }
.observation .acquisition { padding: 0 0 10px; border-bottom: 1px solid #fff2; }
.spectral-bands { display: grid; grid-template-columns: auto 1fr; gap: 5px 14px; margin-top: 12px; }
.spectral-bands dt { color: #bfc5c9; }
.spectral-bands dd { margin: 0; }
.observation .reveal { animation: reveal .28s ease-out; }
.observation .reading { background: linear-gradient(115deg,#123437,#141f27); border: 1px solid #7fffd526; padding: 13px 16px; border-radius: 16px; color: #9bf5dd; }
.observation .track { height: 4px; border-radius: 5px; background: #ffe6b7; margin: 12px 0 6px; overflow: hidden; }
.observation .track div { height: 100%; background: #7fffd5; }
.observation .layers { display: flex; gap: 2px; padding: 4px; border-radius: 99px; background: #fff1; margin: 14px 0 10px; }
.observation .layers button { flex: 1; border-radius: inherit; min-height: 40px; font-weight: 550; transition: background .2s, color .2s; }
.observation .layers [aria-pressed=true] { background: white; color: #080808; }
.observation .legend { display: flex; align-items: center; justify-content: center; gap: 5px; margin-bottom: 8px; font-size: 11px; }
.legend i { width: 11px; height: 11px; background: #3c414b; border-radius: 3px; margin-left: 6px; }
.legend .rgb { width: 30px; background: linear-gradient(90deg,#ff7169 33%,#77dba0 33% 66%,#60a5fa 66%); }
.legend .ramp { width: 20%; background: linear-gradient(90deg,#914b14,#fffae6); margin: 0; }
.legend .blue { background: linear-gradient(90deg,#fffae6,#0069b9); }
@media (max-width: 799px) and (min-height: 521px), (orientation: portrait) and (max-width: 799px) {
  main.active .composer:has(.observation) { left: 50%; translate: -50% 0; width: min(430px,96vw); }
  .observation { max-height: 43dvh; }
}
@media (max-height: 520px) and (orientation: landscape) {
  main.active .composer:has(.observation) { left: 8px; bottom: 30px; }
  .observation { max-height: calc(100dvh - 158px); }
}
</style>
