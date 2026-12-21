<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

const props = defineProps<{ target: { latitude: number, longitude: number, name: string } }>()
const emit = defineEmits<{ ready: [], failed: [] }>()
const container = useTemplateRef('container')
let map: LibreMap | undefined
let timeout: ReturnType<typeof setTimeout>
let disposed = false
let ready = false

function fail() {
  if (disposed) return
  logger.withTag('map').warn('Destination map unavailable')
  emit('failed')
}

onMounted(async () => {
  timeout = setTimeout(fail, 15000)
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
    })
    function frameTarget() {
      map?.setPadding({ bottom: Math.round(element.clientHeight * .24) })
    }
    frameTarget()
    map.on('resize', frameTarget)
    map.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    const point = document.createElement('div')
    point.className = 'destination-point'
    point.setAttribute('aria-label', name)
    new Marker({ element: point }).setLngLat([longitude, latitude]).addTo(map)
    map.on('error', () => {
      if (!ready) fail()
      else logger.withTag('map').warn('Map resource unavailable')
    })
    map.on('webglcontextlost', fail)
    // "load" can precede the last tile or label. Wait for the settled viewport.
    map.once('idle', () => {
      if (disposed) return
      clearTimeout(timeout)
      ready = true
      emit('ready')
    })
  } catch {
    fail()
  }
})

onBeforeUnmount(() => {
  disposed = true
  clearTimeout(timeout)
  map?.remove()
})
</script>

<template>
  <div ref="container" class="destination" :aria-label="target.name" />
</template>

<style>
.destination.maplibregl-map, .destination {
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
.destination-point {
  width: 16px;
  height: 16px;
  background: #0369a1;
  border: 3px solid white;
  border-radius: 50%;
  box-shadow: 0 1px 6px #0008, 0 0 0 7px #0369a133;
}
.destination .maplibregl-ctrl-attrib {
  font-size: clamp(9px, 2.6vw, 12px);
  background: #fffe;
  color: #222;
}
</style>
