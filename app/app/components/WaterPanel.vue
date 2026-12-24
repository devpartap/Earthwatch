<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Square } from '../utils/square'

const { map, square, name, processing, bytes, resolution } = defineProps<{ map: LibreMap, square: Square, name: string, processing: boolean, bytes?: number, resolution?: number }>()
const hectares = defineModel<boolean>('hectares', { required: true })
const collapsed = ref(false)
const panel = useTemplateRef('panel')
const body = useTemplateRef('body')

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
      bottom: (side ? 52 : h - space.top + (processing ? 56 : 18)) - (map.getPadding().bottom ?? 0),
    },
  })
}
function refresh() {
  body.value?.scrollTo(0, 0)
  frame()
}
async function showLatest() {
  collapsed.value = false
  await nextTick()
  body.value?.scrollTo(0, body.value.scrollHeight)
}
defineExpose({ refresh, showLatest })
watch(() => processing, active => { if (active) refresh() }, { flush: 'post' })
watch(collapsed, refresh, { flush: 'post' })
onMounted(() => {
  frame()
  map.on('resize', frame)
})
onBeforeUnmount(() => { map.off('resize', frame) })
</script>

<template>
  <section ref="panel" class="observation" :class="{ processing }" aria-label="Satellite report">
    <div class="flex items-center gap-1 px-4 pt-3 pb-1">
      <button class="flex-1 min-w-0 text-left" :aria-expanded="!collapsed" @click="collapsed = !collapsed">
        <span class="block truncate text-base font-semibold" :title="name">{{ name }}</span>
        <span class="block text-xs text-neutral mt-0.5">
          <slot name="subtitle" />
          <span v-if="resolution" class="whitespace-nowrap text-sky-200"> · {{ resolution }} m grid</span>
          <span v-if="bytes != null" class="whitespace-nowrap" :title="'Sentinel-2 imagery and catalogue · ' + bytes.toLocaleString() + ' bytes downloaded'">
            · ↓ {{ (bytes / 1e6).toFixed(2) }} MB
          </span>
        </span>
      </button>
      <button v-if="bytes != null && !processing" class="action" :aria-label="hectares ? 'Show square kilometres' : 'Show hectares'"
        :title="hectares ? 'Show square kilometres' : 'Show hectares'" @click="hectares = !hectares">{{ hectares ? 'ha' : 'km²' }} ⇄</button>
      <button class="tool" aria-label="Fit selected area" title="Fit selected area" @click="frame">
        <svg viewBox="0 0 24 24"><path d="M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5"/><circle cx="12" cy="12" r="3"/></svg>
      </button>
      <button class="tool" :aria-label="collapsed ? 'Expand report' : 'Collapse report'" :aria-expanded="!collapsed" @click="collapsed = !collapsed">
        <svg viewBox="0 0 24 24" :class="{ 'rotate-180': collapsed }"><path d="m6 9 6 6 6-6"/></svg>
      </button>
    </div>
    <div v-show="!collapsed" ref="body" class="overflow-y-auto overscroll-contain px-4 py-4">
      <p v-if="resolution && resolution > 10" class="mb-2 text-xs text-neutral">
        {{ resolution / 10 }}× overview · Small features may be missed.
      </p>
      <slot />
    </div>
  </section>
  <Teleport v-if="processing && panel" :to="map.getCanvasContainer()">
    <SatellitePass :panel="panel" />
  </Teleport>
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
.observation .follow-ups { display: grid; gap: 12px; margin-top: 16px; border-top: 1px solid #ffffff20; padding-top: 16px; }
.observation .follow-ups .bubble { margin: 0 0 0 auto; }
.observation .bubble:first-child { margin-top: 0; }
.observation {
  width: 100%; max-height: calc(100dvh - 195px); min-height: 0;
  display: flex; flex-direction: column;
  font-size: 13px; line-height: 1.5; font-variant-numeric: tabular-nums;
  color: #fafafa; background: rgb(12 14 16 / 97%); backdrop-filter: blur(22px);
  border: 1px solid #ffffff30; border-radius: 24px; box-shadow: 0 12px 48px #0005;
  animation: observation-in .34s cubic-bezier(.2,.8,.2,1); overflow-wrap: anywhere;
  scrollbar-width: thin; scrollbar-color: #fff3 transparent;
}
.observation button:enabled, .observation input:enabled { cursor: pointer; }
.observation .tool, .observation .action {
  display: grid; place-items: center; min-height: 36px; min-width: 36px; background: transparent;
}
.observation .action { color: #bce8df; white-space: nowrap; }
.observation :is(.action,.tool):hover { color: white; background: #ffffff10; }
.observation svg { width: 18px; height: 18px; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; fill: none; transition: transform .25s; }
.observation .summary { display: grid; gap: 6px; margin: 14px 0 0; color: #bfc5c9; }
.observation strong { color: white; font-weight: 500; }
.observation input[type=date] { display: block; width: 100%; min-width: 0; padding: 10px 14px; margin-top: 8px; color-scheme: dark; background: #ffffff0d; border-radius: 14px; border: 1px solid #fff3; font-size: 16px; }
.observation .report-info { color: #bfc5c9; line-height: 1.6; }
.observation .report-toggle { cursor: pointer; color: #bae6fd; padding: 9px 0; font-size: 14px; line-height: 20px; }
.observation .edit-area { display: block; margin-left: auto; padding: 0 14px; min-height: 36px; border: 1px solid #ffffff38; border-radius: 8px; background: #ffffff0a; }
.observation .edit-area:hover { background: #ffffff18; }
.observation .report-info > p { margin-bottom: 8px; }
.spectral-bands { display: grid; grid-template-columns: auto 1fr; gap: 5px 14px; margin-top: 12px; }
.spectral-bands dt { color: #bfc5c9; }
.spectral-bands dd { margin: 0; }
.observation .reveal { animation: reveal .28s ease-out; }
.observation .track { height: 4px; border-radius: 5px; background: #ffe6b7; margin: 12px 0 6px; overflow: hidden; }
.observation .track div { height: 100%; background: #7fffd5; }
.observation .layers { display: flex; gap: 4px; margin: 8px 0; }
.observation .layers.extended { display: grid; grid-template-columns: repeat(3, 1fr); }
.observation .layers button { flex: 1; min-height: 40px; color: #bbc4ca; border-bottom: 2px solid transparent; }
.observation .layers button:hover { color: white; }
.observation .layers [aria-pressed=true] { color: #9bf5dd; border-color: currentColor; }
.observation .legend { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 5px; margin-bottom: 8px; font-size: 11px; }
.legend i { width: 11px; height: 11px; background: #3c414b; border-radius: 3px; margin-left: 6px; }
.legend .rgb { width: 30px; background: linear-gradient(90deg,#ff7169 33%,#77dba0 33% 66%,#60a5fa 66%); }
.legend .ramp { width: 20%; background: linear-gradient(90deg,#914b14,#fffae6); margin: 0; }
.legend .green { background: linear-gradient(90deg,#fffae6,#007832); }
.legend .blue { background: linear-gradient(90deg,#fffae6,#0069b9); }
@media (max-width: 799px) and (min-height: 521px), (orientation: portrait) and (max-width: 799px) {
  main.active .composer:has(.observation) { left: 50%; translate: -50% 0; width: min(430px,96vw); }
  .observation { max-height: 43dvh; }
  @media (max-height: 740px) {
    .observation.processing { max-height: 43dvh; }
    .observation.processing .bubble { margin-bottom: 6px; padding: 5px 10px; }
  }
}
@media (max-height: 520px) and (orientation: landscape) {
  main.active .composer:has(.observation) { left: 8px; bottom: 30px; }
  .observation { max-height: calc(100dvh - 158px); }
}
</style>
