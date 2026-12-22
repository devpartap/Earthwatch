<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Square } from '../utils/square'

const { map, square, dimensions, name, credits } = defineProps<{
  map: LibreMap, square: Square, dimensions: string, name: string, credits: string
}>()
const emit = defineEmits<{ edit: [], reset: [], processing: [value: boolean] }>()
const { day, result, pending, error, nearby, measure, clear } = useObservation(square)
const { layer, opacity, visible, status } = useObservationLayers(map, result)
const layers = { rgb: 'True Colour', ndwi: 'NDWI', mask: 'Water Mask' }
const today = new Date().toISOString().slice(0, 10)
const date = new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' })
const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 2, minimumFractionDigits: 2 })
const formatDay = (value: string) => date.format(new Date(value))
const collapsed = ref(false)
const panel = useTemplateRef('panel')
const body = useTemplateRef('body')
watch(pending, value => emit('processing', value))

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
        <div class="flex justify-between"><span>Sentinel-2{{ result?.scene_id.match(/^S2([A-Z])_/)?.[1] }} L2A</span><strong>{{ result?.grid.transform[0] ?? 10 }} m grid</strong></div>
      </div>
      <form v-if="!result" @submit.prevent="measure">
        <label class="block text-sm">Observation date · UTC
          <input v-model="day" type="date" required min="2016-01-01" :max="today" :disabled="pending">
        </label>
        <div v-if="error" role="alert" class="text-amber-100 my-3">
          {{ error }}
          <div v-if="nearby.length" class="flex flex-wrap items-center gap-2 mt-2 text-white">
            Try a nearby acquisition
            <button v-for="value in nearby" :key="value" type="button" class="chip" @click="day = value">{{ formatDay(value) }}</button>
          </div>
        </div>
        <div v-if="pending" role="status" class="busy reveal"><span class="orbit motion-safe:animate-spin"/>Processing Sentinel-2 imagery…</div>
        <button v-else class="btn btn-primary rounded-full w-full h-11 mt-3" :disabled="!day">Measure water</button>
      </form>
      <div v-else class="text-[#c3c7cb] leading-relaxed">
        <p>The square may include nearby rivers and ponds. Vegetation can hide water. Excluded pixels are unknown.</p>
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
        <button v-if="result" class="chip flex-1" @click="clear">Change date</button>
        <button class="chip" @click="emit('edit')">Edit area</button>
        <button class="chip" @click="emit('reset')">Reset</button>
      </div>
      <p v-if="credits" class="mt-3 text-neutral">{{ credits }}</p>
    </div>
  </section>
</template>

<style>
@keyframes observation-in { from { opacity: 0; transform: translateY(12px); } }
@media (min-width: 365px) and (max-width: 440px) {
  .destination:has(.observation) .map-switch { top: 12px; right: 50px; }
  .destination:has(.observation) .map-switch button { padding-inline: 9px; }
  main:has(.observation) .brand { font-size: 15px; padding-inline: 10px; }
}
main:has(.observation) .composer { display: none; }
.observation {
  position: absolute; left: 24px; top: max(76px, 11%); width: min(362px, 45vw); max-height: min(89dvh - 50px, 100dvh - 126px);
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
.observation .busy { display: flex; gap: 12px; align-items: center; justify-content: center; height: 44px; margin-top: 12px; color: #99f6da; }
.busy .orbit { width: 20px; border-top-color: currentColor; }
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
  .observation { top: auto; bottom: 44px; left: 50%; translate: -50% 0; width: min(430px,96vw); max-height: 46dvh; }
}
@media (max-height: 520px) and (orientation: landscape) {
  .observation { top: 60px; left: 8px; max-height: calc(100dvh - 96px); }
}
</style>
