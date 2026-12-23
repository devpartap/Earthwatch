<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Square } from '../utils/square'

const { map, square, name, processing } = defineProps<{ map: LibreMap, square: Square, name: string, processing: boolean }>()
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
    <div class="flex items-center gap-2 px-4 py-3">
      <button class="flex-1 min-w-0 text-left" :aria-expanded="!collapsed" @click="collapsed = !collapsed">
        <span class="block truncate text-base font-semibold" :title="name">{{ name }}</span>
        <span class="block text-xs text-neutral mt-0.5">
          <slot name="subtitle" />
        </span>
      </button>
      <button class="tool" aria-label="Fit selected area" title="Fit selected area" @click="frame">
        <svg viewBox="0 0 24 24"><path d="M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5"/><circle cx="12" cy="12" r="3"/></svg>
      </button>
      <button class="tool" :aria-label="collapsed ? 'Expand report' : 'Collapse report'" :aria-expanded="!collapsed" @click="collapsed = !collapsed">
        <svg viewBox="0 0 24 24" :class="{ 'rotate-180': collapsed }"><path d="m6 9 6 6 6-6"/></svg>
      </button>
    </div>
    <div v-show="!collapsed" ref="body" class="overflow-y-auto overscroll-contain px-4 pb-4">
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
.observation .layers.extended { display: grid; grid-template-columns: repeat(3, 1fr); border-radius: 18px; }
.observation .layers button { flex: 1; border-radius: inherit; min-height: 40px; font-weight: 550; transition: background .2s, color .2s; }
.observation .layers [aria-pressed=true] { background: white; color: #080808; }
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
    .observation.processing { max-height: 31dvh; }
    .observation.processing .summary { display: none; }
    .observation.processing .bubble { margin-bottom: 6px; padding: 5px 10px; }
  }
}
@media (max-height: 520px) and (orientation: landscape) {
  main.active .composer:has(.observation) { left: 8px; bottom: 30px; }
  .observation { max-height: calc(100dvh - 158px); }
}
</style>
