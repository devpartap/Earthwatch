<script setup lang="ts">
import type { MapTarget, Region } from '../composables/usePreflight'
import { createRenderer } from './renderer'

const props = defineProps<{
  region?: Region
  submitted: boolean
  target?: MapTarget
}>()
const emit = defineEmits<{ ready: [], mapStatus: [status: string] }>()
const mapState = ref<'loading' | 'ready' | 'failed'>('loading')
const canvas = ref<HTMLCanvasElement>()
const fallback = ref(false)
const paused = ref(false)
const pointers = new Map<number, [number, number]>()
const defaultSpin = -.017
let spin = defaultSpin
let drag: { time: number, x: number }[] = []
let longitude = 1.88, latitude = .33, zoom = 1
let frame = 0, dirty = true, disposed = false
let observer: ResizeObserver | undefined

let fly: ((now: number) => void) | undefined
const atTarget = ref(false)
const diving = computed(() => atTarget.value && mapState.value === 'ready')

function stopFlight() {
  fly = undefined
  atTarget.value = false
}

watch(() => props.submitted, submitted => {
  if (submitted) return
  paused.value = matchMedia('(prefers-reduced-motion: reduce)').matches
  spin = defaultSpin
  zoom = 1
  dirty = true
})

watch(() => props.target, target => {
  stopFlight()
  mapState.value = 'loading'
  emit('mapStatus', target ? 'Loading map…' : '')
  if (!target) return
  paused.value = true
  if (fallback.value) {
    atTarget.value = true
    return
  }
  const start = performance.now()
  const fromLon = longitude, fromLat = latitude, fromZoom = zoom
  const radians = Math.PI / 180
  const delta = target.longitude * radians - fromLon
  // Take the shortest arc, even after several full turns.
  const arc = Math.atan2(Math.sin(delta), Math.cos(delta))
  const duration = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 1200
  fly = now => {
    const t = duration ? Math.max(0, Math.min(1, (now - start) / duration)) : 1
    const progress = t * t * (3 - 2 * t)
    longitude = fromLon + arc * progress
    latitude = fromLat + (target.latitude * radians - fromLat) * progress
    zoom = fromZoom + (1.15 - fromZoom) * progress
    // Keep approaching the target on slow style requests until the map takes over.
    if (t === 1 && duration) {
      zoom += .13 * (1 - Math.exp(-(now - start - duration) / 1800))
      if (mapState.value === 'loading') return
    }
    if (t === 1) {
      fly = undefined
      atTarget.value = true
    }
  }
})

function mapLoaded(success: boolean) {
  if (!props.target) return
  mapState.value = success ? 'ready' : 'failed'
  if (!success) emit('mapStatus', 'Detailed map unavailable. Showing the globe.')
}

watch(paused, value => { if (!value) stopFlight() })

function changeZoom(factor: number) {
  fly = undefined
  zoom = Math.min(1.28, Math.max(.65, zoom * factor))
  dirty = true
}
function press(event: PointerEvent) {
  canvas.value!.setPointerCapture(event.pointerId)
  pointers.set(event.pointerId, [event.offsetX, event.offsetY])
  // A pinch must never launch a spin when the second finger lifts.
  drag = pointers.size === 1 ? [{ time: event.timeStamp, x: event.offsetX }] : []
  stopFlight()
}
function radiansPerPixel() {
  return 3 / (canvas.value!.clientWidth * zoom)
}
function move({ pointerId, offsetX: x, offsetY: y, timeStamp: time }: PointerEvent) {
  const previous = pointers.get(pointerId)
  if (!previous) return
  const other = [...pointers].find(([id]) => id !== pointerId)?.[1]
  if (other) {
    const distance = Math.hypot(previous[0]-other[0], previous[1]-other[1])
    if (distance) changeZoom(Math.hypot(x-other[0], y-other[1])/distance)
  } else {
    longitude -= (x-previous[0]) * radiansPerPixel()
    if (drag.length) {
      drag.push({ time, x })
      // Sample the last 100 ms so a single jittery event can't set the speed.
      while (drag.length > 2 && time - drag[1]!.time > 100) drag.shift()
    }
  }
  pointers.set(pointerId, [x,y])
  dirty = true
}
function release(event: PointerEvent) {
  if (!pointers.has(event.pointerId) || drag.length < 2 || paused.value) return
  const first = drag[0]!, last = drag[drag.length - 1]!
  const distance = last.x - first.x
  const elapsed = Math.max(32, event.timeStamp - Math.max(first.time, last.time - 120))
  const speed = -distance * radiansPerPixel() * 1000 / elapsed
  // Holding before release restores the slow orbit. Soften very fast throws.
  spin = event.timeStamp - last.time > 100 || Math.abs(distance) < 5
    ? defaultSpin
    : 1.6 * Math.tanh(speed / 1.6)
}
function usePoster(reason: string) {
  logger.withTag('globe').warn(reason)
  cancelAnimationFrame(frame)
  observer?.disconnect()
  fallback.value = true
  if (props.target) atTarget.value = true
}

onMounted(async () => {
  const element = canvas.value!
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  paused.value = reduced.matches
  try {
    const draw = await createRenderer(element)
    if (disposed) return
    function resize() {
      const size = Math.min(1800, Math.round(element.clientWidth * devicePixelRatio))
      if (element.width === size) return
      element.width = element.height = size
      dirty = true
    }
    resize()
    observer = new ResizeObserver(resize)
    observer.observe(document.body)
    let last = performance.now()
    function render(now: number) {
      if (diving.value) {
        frame = requestAnimationFrame(render)
        return
      }
      const dt = Math.min(.05, (now-last)/1000)
      last = now
      const rotating = !paused.value && pointers.size === 0
      if (rotating || dirty || fly) {
        if (rotating) longitude += dt * spin
        fly?.(now)
        draw(longitude, latitude, zoom)
        dirty = false
      }
      frame = requestAnimationFrame(render)
    }
    render(last)
    await new Promise(requestAnimationFrame)
  } catch {
    usePoster('Renderer initialization failed, using Earth poster')
  }
  emit('ready')
})
onUnmounted(() => {
  disposed = true
  observer?.disconnect()
  cancelAnimationFrame(frame)
})
</script>

<template>
  <div class="globe" :class="{ diving, targeting: target }" :inert="!!target && mapState !== 'failed'">
    <img v-if="fallback" class="w-full" src="/poster.webp" alt="Earth from space">
    <canvas v-else ref="canvas" width="1000" height="1000"
      class="w-full touch-none cursor-grab active:cursor-grabbing rounded-full"
      tabindex="0" role="button" aria-label="Pause globe rotation" :aria-pressed="paused"
      @keydown.space.prevent="paused = !paused" @keydown.enter.prevent="paused = !paused"
      @dblclick="paused = false" @wheel.prevent="changeZoom(Math.exp(-$event.deltaY*.001))"
      @pointerdown="press" @pointermove="move" @pointerup="release"
      @lostpointercapture="pointers.delete($event.pointerId)"
      @webglcontextlost="usePoster('WebGL context lost, using Earth poster')" />
    <span v-if="atTarget && !fallback && mapState === 'failed'" aria-hidden="true"
      class="pointer-events-none absolute top-1/2 left-1/2 -translate-1/2 size-3 rounded-full border-2 border-white shadow-[0_0_6px_black]" />
  </div>
  <DestinationMap v-if="target && mapState !== 'failed'" :target="target"
    :region="region" :active="diving" :inert="!diving" :class="{ visible: diving }"
    @ready="mapLoaded(true)" @landed="emit('mapStatus', '')" @failed="mapLoaded(false)" />
</template>
