<script setup lang="ts">
import type { Square } from '../utils/square'
import type { Map as LibreMap } from 'maplibre-gl'
import type { MapTarget, Region, Scope } from '../composables/usePreflight'

const { map, region, target } = defineProps<{ map: LibreMap, region: Region, target: MapTarget }>()
const { requested } = inject(chatKey)!
const scope = inject<Ref<Scope>>('scope')!
const annual = computed(() => scope.value?.first_year != null ? scope.value : undefined)
const landIndices = ref(false)
const analysis = ref(scope.value.analysis)
const corners = ['nw', 'ne', 'se', 'sw']
const emit = defineEmits<{ reset: [bounds?: Square['bounds']] }>()
const confirmed = shallowRef<Square>()
const details = ref(false)
const processing = ref(false)
const { latitude, longitude, side_meters, bounds } = region
const initial = { latitude, longitude, side_meters, bounds: { ...bounds } }
const selection = shallowRef<Square>(initial)
const maxSideKm = region.max_side_km
const oversized = computed(() => selection.value.side_meters > maxSideKm * 1000)
const dimensions = computed(() => {
  const side = selection.value.side_meters
  const length = side < 1000 ? side : side / 1000
  const area = (side / 1000) ** 2
  return `${length} × ${length} ${side < 1000 ? 'm' : 'km'} · ${area.toLocaleString('en', { maximumSignificantDigits: 6 })} km²`
})
const credits = [...new Set([
  target.cached && 'Cached coordinates', region.cached && 'Cached bounds',
  target.attribution, region.attribution,
].filter(Boolean))].join(' · ').replace(' · https://www.openstreetmap.org/copyright', '')
const rect = ref({ x: 0, y: 0, w: 0, h: 0 })
const boxStyle = computed(() => ({
  left: rect.value.x + 'px', top: rect.value.y + 'px',
  width: rect.value.w + 'px', height: rect.value.h + 'px',
}))

function project() {
  const { west, east, north, south } = selection.value.bounds
  const a = map.project([west, north])
  const b = map.project([east, south])
  rect.value = { x: a.x, y: a.y, w: b.x - a.x, h: b.y - a.y }
}

function edit() {
  processing.value = false
  confirmed.value = undefined
  emit('reset', selection.value.bounds)
}
function reset() {
  drag = undefined
  selection.value = initial
  edit()
}

interface Drag {
  id: number
  x: number
  y: number
  corner: string
  original: Square
  box: typeof rect.value
}
let drag: Drag | undefined
function start(e: PointerEvent, corner = '') {
  if (confirmed.value || drag || e.button !== 0) return
  map.stop()
  const handle = e.currentTarget as HTMLElement
  handle.setPointerCapture(e.pointerId)
  drag = { id: e.pointerId, x: e.clientX, y: e.clientY, corner, box: rect.value, original: selection.value }
}
function change(box: Drag['box'], original: Square, dx: number, dy: number, corner: string) {
  let next: Square
  if (corner) {
    const sx = corner.includes('w') ? -1 : 1
    const sy = corner.includes('n') ? -1 : 1
    const scale = 1 + (sx * dx / box.w + sy * dy / box.h) / 2
    next = resizeSquare(original, corner, Math.max(1, Math.round(original.side_meters * scale)))
  } else {
    const centre = map.project([original.longitude, original.latitude])
    const { lat, lng } = map.unproject([centre.x + dx, centre.y + dy])
    next = squareAt(lat, lng, original.side_meters)
  }
  const { west, east, south, north } = next.bounds
  if (south < -85 || north > 85 || west < -180 || east > 180) return
  selection.value = next
}
function move(e: PointerEvent) {
  if (!drag || drag.id !== e.pointerId || confirmed.value) return
  change(drag.box, drag.original, e.clientX - drag.x, e.clientY - drag.y, drag.corner)
}
function nudge(e: KeyboardEvent, corner = '') {
  if (confirmed.value || !e.key.startsWith('Arrow')) return
  e.preventDefault()
  e.stopPropagation()
  const step = e.shiftKey ? 20 : 4
  change(rect.value, selection.value,
    e.key === 'ArrowLeft' ? -step : e.key === 'ArrowRight' ? step : 0,
    e.key === 'ArrowUp' ? -step : e.key === 'ArrowDown' ? step : 0, corner)
}
watch(selection, project)
onMounted(() => {
  project()
  map.on('move', project)
  map.on('resize', project)
})
onBeforeUnmount(() => {
  map.off('move', project)
  map.off('resize', project)
})
</script>

<template>
  <!-- Keep wheel zoom on the map, but isolate selection drags from its pan handlers. -->
  <Teleport :to="map.getCanvasContainer()">
    <div class="region-box" :class="{ confirmed, processing }" :style="boxStyle"
      @mousedown.stop @touchstart.stop @dblclick.stop @pointermove="move" @lostpointercapture="drag = undefined">
      <svg class="region-outline" aria-hidden="true">
        <rect width="100%" height="100%" pathLength="1" />
      </svg>
      <div v-if="processing" class="satellite-scan" aria-hidden="true">
        <svg viewBox="0 0 320 320" width="100%" height="100%" preserveAspectRatio="none">
          <defs>
            <pattern id="survey-grid" width="20" height="20" patternUnits="userSpaceOnUse">
              <path d="M20 0H0V20" fill="none" stroke="#88ffdf" stroke-opacity=".32" />
            </pattern>
            <linearGradient id="trail" x2="0" y2="1">
              <stop stop-color="#57f9d1" stop-opacity="0" />
              <stop offset="1" stop-color="#57f9d1" stop-opacity=".38" />
            </linearGradient>
          </defs>
          <g transform="rotate(19 160 160)">
            <path d="M160 -80V400" stroke="white" stroke-opacity=".55" stroke-dasharray="3 5" />
            <g class="flyby">
              <path d="M-50 -420H370V0H-50Z" fill="url(#survey-grid)" />
              <path d="M-50 -140H370V0H-50Z" fill="url(#trail)" />
              <path d="M-50 0H370" stroke="#caffed" stroke-width="1.5" />
              <path d="M160 -52L60 0H260Z" fill="#abffea" opacity=".23" />
              <g transform="translate(160 -56)" stroke="#d6efff" stroke-linejoin="round">
                <path d="M-42 0H42" stroke-width="3"/>
                <path d="M-47 -8H-14V8H-47Z M14 -8H47V8H14Z" fill="#16437a"/>
                <path d="M-36 -8V8M-25 -8V8M25 -8V8M36 -8V8M-47 0H-14M14 0H47" opacity=".65"/>
                <path d="M-10 -10H10V8L5 13H-5L-10 8Z" fill="#dfa849"/>
                <path d="M-10 -10L-6 -15H9L10 -10Z" fill="#fff4dc"/>
                <circle r="6" fill="#113047"/><circle r="2" fill="#84ffe4"/>
              </g>
            </g>
          </g>
        </svg>
      </div>
      <template v-if="!confirmed">
        <button class="interior" aria-label="Move selection with arrow keys" @pointerdown="start($event)" @keydown="nudge($event)" />
        <button v-for="corner in corners" :key="corner" class="handle" :class="corner"
          :aria-label="'Resize ' + corner.toUpperCase() + ' corner with arrow keys'"
          @pointerdown="start($event, corner)" @keydown="nudge($event, corner)" />
      </template>
    </div>
  </Teleport>
  <Teleport to=".preview-stack">
    <section v-if="!confirmed" class="region-panel conversation text-sm" :class="{ expanded: details }" aria-label="Study area">
      <div class="flex items-center justify-between gap-2 text-xs text-neutral">
        <span class="truncate" :title="target.name">{{ target.name }}</span>
        <button class="shrink-0 hover:text-white underline underline-offset-2" :aria-expanded="details" @click="details = !details">
          {{ details ? 'Hide details' : 'Preview details' }}
        </button>
      </div>
      <h2 class="font-semibold mt-1" role="status">
        <template v-if="requested === 'recent'">Find a clear view from the last three months?</template>
        <template v-else-if="requested">Measure this square on {{ requested }} UTC?</template>
        <template v-else-if="annual">Compare quarters in this square, {{ periodLabel(annual) }} · {{ annual.quarters }} quarters?</template>
      </h2>
      <label class="flex items-center justify-between mt-2 gap-2 text-xs">Measure
        <select v-model="analysis" class="select select-sm rounded-xl w-auto bg-neutral-900 text-white">
          <option value="water">Water · NDWI</option>
          <option value="vegetation">Green cover · NDVI</option>
          <option value="combined">Water + green cover</option>
        </select>
      </label>
      <label v-if="!annual" class="flex items-center gap-2 mt-2 text-xs cursor-pointer">
        <input v-model="landIndices" type="checkbox" class="checkbox checkbox-xs">
        Experimental B11 layers · water, vegetation moisture, built-up and bare soil
      </label>
      <div class="flex flex-wrap justify-between items-center gap-2 mt-2">
        <span class="tabular-nums text-sky-200">{{ dimensions }}</span>
        <div class="flex gap-1 ml-auto">
          <button class="btn btn-sm btn-ghost rounded-full" @click="reset">Reset</button>
          <button class="btn btn-sm btn-primary rounded-full px-5" :disabled="oversized || selection.side_meters < 10" @click="confirmed = selection; details = false">
            Confirm area
          </button>
        </div>
      </div>
      <div class="text-xs mt-2">
        <p v-if="oversized" role="alert" class="text-amber-200">Too large. Drag a corner to resize to {{ maxSideKm }} km per side or less.</p>
        <p v-if="region.source === 'fallback'">Approximate area. Please check the square.</p>
        <p v-if="credits" class="text-neutral">{{ credits }}</p>
        <p v-if="selection.side_meters < 10" role="alert">Choose at least 10 m per side.</p>
      </div>
    </section>
    <WaterHistory :analysis="analysis" :map="map" :credits="credits" v-if="confirmed && annual" :square="confirmed" :years="annual" :name="target.name"
      :dimensions="dimensions" @edit="edit" @processing="processing = $event" />
    <WaterObservation :land-indices="landIndices" :analysis="analysis" v-else-if="confirmed" :square="confirmed" :map="map" :name="target.name"
      :dimensions="dimensions" :credits="credits" @edit="edit" @reset="reset" @processing="processing = $event" />
  </Teleport>
</template>

<style>
.preview-stack:has(.region-panel:not(.expanded)) [role="log"] { display: none; }
.region-panel { padding: 14px 18px; animation: panel-in .32s ease-out backwards; }

.region-panel button:enabled { cursor: pointer; }
@keyframes panel-in { from { opacity: 0; translate: 0 10px; } }
.region-box {
  position: absolute;
  pointer-events: none;
  color: white;
  background: #38bdf821;
  animation: region-fill .65s ease-out .35s backwards;
  transition: background .3s, color .3s;
}
.region-outline {
  position: absolute;
  width: 100%;
  height: 100%;
  overflow: visible;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  filter: drop-shadow(0 1px 2px #082f49);
}
.region-outline rect {
  stroke-dasharray: 1;
  animation: region-trace .85s cubic-bezier(.35,0,.2,1) .25s backwards;
}
@keyframes region-trace { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } }
@keyframes region-fill { from { background: transparent; } }
.region-box.confirmed { color: #7fffd5; background: transparent; }
.destination:has(.confirmed) .destination-point { visibility: hidden; }
.region-box.confirmed rect { animation: none; }
.satellite-scan {
  position: absolute; inset: 0; overflow: hidden; pointer-events: none;
}
.flyby { transform: translateY(190px); filter: drop-shadow(0 3px 4px #00182a66); }
@media (prefers-reduced-motion: no-preference) {
  .flyby { animation: survey 6s -2s linear infinite; }
}
@keyframes survey {
  0% { transform: translateY(-50px); }
  88% { opacity: 1; }
  100% { transform: translateY(475px); opacity: 0; }
}
.region-box button { position: absolute; pointer-events: auto; touch-action: none; }
.region-box button:focus-visible { outline: 3px solid #38bdf8; }
.region-box .interior { inset: 0; cursor: move; }
.region-box .handle { width: min(40px, 65%); height: min(40px, 65%); translate: -50% -50%; }
.region-box .handle::after {
  content: ''; display: block; margin: auto; width: min(15px, 85%); aspect-ratio: 1;
  background: white; border-radius: 50%; box-shadow: 0 1px 5px #0009;
  animation: handle-in .3s ease-out .96s backwards;
  transition: scale .2s;
}
@keyframes handle-in { from { opacity: 0; scale: .5; } }
.region-box .handle:is(:hover, :active)::after { scale: 1.25; }
.region-box .nw { left: 0; top: 0; cursor: nwse-resize; }
.region-box .ne { left: 100%; top: 0; cursor: nesw-resize; }
.region-box .sw { left: 0; top: 100%; cursor: nesw-resize; }
.region-box .se { left: 100%; top: 100%; cursor: nwse-resize; }
.active .composer:has(.region-panel) { bottom: max(6%, 46px); }
@media (max-height: 520px) and (orientation: landscape) {
  .active .composer:has(.region-panel) { left: 74%; width: 48vw; bottom: 36px; }
}
</style>
