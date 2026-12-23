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
provide('regionRect', rect)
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
    <div class="region-box" :class="{ confirmed }" :style="boxStyle"
      @mousedown.stop @touchstart.stop @dblclick.stop @pointermove="move" @lostpointercapture="drag = undefined">
      <svg class="region-outline" aria-hidden="true">
        <rect width="100%" height="100%" pathLength="1" />
      </svg>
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
      :dimensions="dimensions" @edit="edit" />
    <WaterObservation :land-indices="landIndices" :analysis="analysis" v-else-if="confirmed" :square="confirmed" :map="map" :name="target.name"
      :dimensions="dimensions" :credits="credits" @edit="edit" @reset="reset" />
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
  background: #ffffff18;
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
.region-box.confirmed { background: transparent; }
.destination:has(.confirmed) .destination-point { visibility: hidden; }
.region-box.confirmed rect { animation: none; stroke-width: 2.5; }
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
