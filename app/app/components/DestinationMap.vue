<script setup lang="ts">
import type { MapTarget, Region } from '../composables/usePreflight'
import type { Map as LibreMap } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

const props = defineProps<{ active: boolean, region?: Region, target: MapTarget }>()
const emit = defineEmits<{ ready: [], landed: [], failed: [] }>()
const container = useTemplateRef('container')
const destination = useTemplateRef('destination')
const landed = ref(false)

// Draw the outline after the map fades in. Reduced motion has no animation to await.
watch(() => props.active, async active => {
  if (!active || !destination.value) return
  await Promise.allSettled(destination.value.getAnimations().map(animation => animation.finished))
  if (disposed || !props.active) return
  landed.value = true
  emit('landed')
}, { flush: 'post' })

let map: LibreMap | undefined
let mapTimeout: ReturnType<typeof setTimeout>
let imageryTimeout: ReturnType<typeof setTimeout>
let disposed = false
let ready = false
const view = ref<'map' | 'loading' | 'earth' | 'unavailable'>('map')
const earthSelected = computed(() => view.value === 'earth' || view.value === 'loading')

// Keep the existing chat offset and reserve room for the editor and controls.
function frameRegion(bounds = props.region?.bounds) {
  if (!map || !props.region || !bounds) return
  const { west, south, east, north } = bounds
  const { clientWidth: w, clientHeight: h } = map.getContainer()
  const landscape = h <= 520 && w > h
  const margin = Math.min(90, w * .14)
  const panelSpace = w < 560 && props.region.requires_resize ? 396 : 354
  map.fitBounds([[west, south], [east, north]], {
    padding: {
      top: Math.min(h * .28, w <= 440 ? 168 : 110),
      bottom: landscape ? 0 : Math.max(0, Math.min(h * .61, panelSpace) - (map.getPadding().bottom ?? 0)),
      left: margin, right: landscape ? w * .52 : margin,
    },
    linear: true,
    duration: props.active ? 700 : 0,
  })
}

watch(() => props.region, () => frameRegion())

function showMap() {
  clearTimeout(imageryTimeout)
  view.value = 'map'
  if (map?.getLayer('earth')) map.removeLayer('earth')
  if (map?.getSource('earth')) map.removeSource('earth')
}

function imageryUnavailable() {
  if (disposed || !earthSelected.value) return
  showMap()
  view.value = 'unavailable'
  logger.withTag('map').warn('Earth imagery unavailable')
}

function showEarth() {
  if (!map || disposed || earthSelected.value) return
  view.value = 'loading'
  imageryTimeout = setTimeout(imageryUnavailable, 10000)
  try {
    map.addSource('earth', {
      type: 'raster',
      tiles: ['https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/g/{z}/{y}/{x}.jpg'],
      tileSize: 256,
      maxzoom: 13,
      attribution: '<a href="https://maps.eox.at/">EOX</a> · Contains modified Copernicus Sentinel data 2025 · <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/">CC BY-NC-SA 4.0</a>',
    })
    // Retain place names above the imagery and hide street symbols beneath it.
    const labels = map.getStyle().layers.find(layer => layer.id.startsWith('label_'))
    map.addLayer({
      id: 'earth', type: 'raster', source: 'earth',
      paint: { 'raster-fade-duration': matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 250 },
    }, labels?.id ?? (map.getLayer('observation-rgb') ? 'observation-rgb' : undefined))
  } catch {
    imageryUnavailable()
  }
}

function fail() {
  if (disposed) return
  logger.withTag('map').warn('Destination map unavailable')
  emit('failed')
}

onMounted(async () => {
  mapTimeout = setTimeout(fail, 15000)
  try {
    const { Map, Marker, NavigationControl } = await import('maplibre-gl')
    if (disposed) return
    const { longitude, latitude, name } = props.target
    const element = container.value!
    map = new Map({
      container: element,
      style: 'https://tiles.openfreemap.org/styles/liberty',
      center: [longitude, latitude],
      zoom: Math.min(11.3, 11.1 + Math.log2(Math.min(element.clientWidth / 390, element.clientHeight / 700))),
      attributionControl: { compact: false },
      fadeDuration: 0,
      dragRotate: false,
      pitchWithRotate: false,
      maxPitch: 0,
      renderWorldCopies: false,
    })
    map.touchZoomRotate.disableRotation()
    map.keyboard.disableRotation()
    function frameTarget() {
      map?.setPadding({ bottom: Math.round(element.clientHeight * .24) })
    }
    frameTarget()
    frameRegion()
    map.on('resize', frameTarget)
    map.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    const point = document.createElement('div')
    point.className = 'destination-point'
    point.setAttribute('aria-label', name)
    new Marker({ element: point }).setLngLat([longitude, latitude]).addTo(map)
    // Hand off on the first styled frame, independent of tile completion and SSE.
    map.once('style.load', () => {
      showEarth()
      map?.once('render', () => {
        if (disposed) return
        clearTimeout(mapTimeout)
        ready = true
        emit('ready')
      })
    })
    map.on('sourcedata', event => {
      if (event.sourceId !== 'earth' || !event.isSourceLoaded || view.value !== 'loading') return
      clearTimeout(imageryTimeout)
      view.value = 'earth'
    })
    map.on('error', event => {
      if ('sourceId' in event && event.sourceId === 'earth') imageryUnavailable()
      else if (!ready) fail()
      else logger.withTag('map').warn('Map resource unavailable')
    })
    map.on('webglcontextlost', fail)
  } catch {
    fail()
  }
})

onBeforeUnmount(() => {
  disposed = true
  clearTimeout(mapTimeout)
  clearTimeout(imageryTimeout)
})
onUnmounted(() => map?.remove())
</script>

<template>
  <div ref="destination" class="destination">
    <div ref="container" class="size-full" :aria-label="target.name" />
    <RegionBox v-if="landed && region && map" :map="map" :region="region" :target="target" @reset="frameRegion" />
    <div class="map-switch">
      <div class="flex" role="group" aria-label="Background map">
        <button :aria-pressed="!earthSelected" @click="showMap">Map</button>
        <button :aria-pressed="earthSelected" @click="showEarth">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
            <circle cx="12" cy="12" r="10" />
            <path d="M2 12h20M12 2q-9 10 0 20 9-10 0-20Z" />
          </svg>
          Earth
        </button>
      </div>
      <p v-if="view !== 'map'" role="status">
        <template v-if="view === 'loading'">Loading imagery…</template>
        <template v-else-if="view === 'unavailable'">Imagery unavailable</template>
        <template v-else>Base · 2025 mosaic</template>
      </p>
    </div>
  </div>
</template>

<style>
.destination {
  position: absolute;
  inset: 0;
  isolation: isolate;
  opacity: 0;
  pointer-events: none;
  transform-origin: 50% 38%;
}
.destination.visible {
  pointer-events: auto;
  opacity: 1;
  animation: arrive 1s var(--ease) .55s backwards;
}
@keyframes arrive {
  from { opacity: 0; transform: scale(.72); }
  to { opacity: 1; transform: scale(1); }
}
.map-switch {
  position: absolute;
  top: 12px;
  right: 52px;
  display: grid;
  justify-items: end;
  gap: 5px;
}
.map-switch > * {
  background: rgb(12 12 12 / 90%);
  color: white;
  padding: 4px;
  border-radius: 30px;
  box-shadow: 0 2px 8px #0003;
}
.map-switch button {
  display: flex;
  align-items: center;
  gap: 6px;
  border-radius: inherit;
  padding: 7px 14px;
  font: 500 14px/1.4 var(--font-sans);
  cursor: pointer;
}
.map-switch button[aria-pressed="true"] { background: white; color: black; }
.map-switch button:focus-visible { outline: 2px solid #38bdf8; }
.map-switch p { font-size: 12px; padding: 4px 10px; }
@media (max-width: 440px) {
  .map-switch { top: 70px; right: 10px; }
}
.destination-point {
  pointer-events: none;
  width: 16px;
  height: 16px;
  background: #0369a1;
  border: 3px solid white;
  border-radius: 50%;
  box-shadow: 0 1px 6px #0008, 0 0 0 7px #0369a133;
}
/* Start the ripples when the globe-to-map zoom ends. */
@media (prefers-reduced-motion: no-preference) {
  .awaiting-region .destination.visible .destination-point::before,
  .awaiting-region .destination.visible .destination-point::after {
    content: '';
    position: absolute;
    inset: -42px;
    border-radius: 50%;
    border: 2px solid #bae6fd;
    background: #38bdf81a;
    box-shadow: 0 0 12px #0369a199;
    opacity: 0;
    animation: region-ripple 2s ease-out 1.55s infinite;
  }
  .awaiting-region .destination.visible .destination-point::after {
    animation-delay: 2.55s;
  }
}
@keyframes region-ripple {
  from { transform: scale(.18); opacity: 0; }
  15% { opacity: 1; }
  to { transform: scale(1); opacity: 0; }
}
.destination .maplibregl-ctrl-attrib {
  font-size: clamp(9px, 2.6vw, 12px);
  line-height: 1.35;
  background: #fffe;
  color: #222;
}
</style>
