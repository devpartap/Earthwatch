<script setup lang="ts">
import { createRenderer } from './renderer'

const props = defineProps<{ centered: boolean, composer: HTMLFormElement | null }>()
const emit = defineEmits<{ ready: [] }>()
const canvas = ref<HTMLCanvasElement>()
const fallback = ref(false)
const paused = ref(false)
const pointers = new Map<number, [number, number]>()
let longitude = 1.88, latitude = .33, zoom = 1
let frame = 0, spin = 0, dirty = true, disposed = false
let observer: ResizeObserver | undefined

watch(() => props.centered, centered => {
  spin = centered ? .72 : -.72
  zoom = 1
  dirty = true
})

function changeZoom(factor: number) {
  zoom = Math.min(1.28, Math.max(.65, zoom * factor))
  dirty = true
}
function press(event: PointerEvent) {
  canvas.value!.setPointerCapture(event.pointerId)
  pointers.set(event.pointerId, [event.clientX, event.clientY])
  spin = 0
}
function move({ pointerId, clientX: x, clientY: y }: PointerEvent) {
  const previous = pointers.get(pointerId)
  if (!previous) return
  const other = [...pointers].find(([id]) => id !== pointerId)?.[1]
  if (other) {
    const distance = Math.hypot(previous[0]-other[0], previous[1]-other[1])
    if (distance) changeZoom(Math.hypot(x-other[0], y-other[1])/distance)
  } else {
    const scale = 3 / (canvas.value!.clientWidth * zoom)
    longitude -= (x-previous[0]) * scale
    latitude = Math.max(-1.55, Math.min(1.55, latitude + (y-previous[1])*scale))
  }
  pointers.set(pointerId, [x,y])
  dirty = true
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
    let last = performance.now(), angle = 0
    function render(now: number) {
      const dt = Math.min(.05, (now-last)/1000)
      last = now
      const globe = element.getBoundingClientRect()
      const chat = props.composer!.getBoundingClientRect()
      const direction = Math.atan2(globe.y+globe.height/2-chat.y-chat.height/2,
        chat.x+chat.width/2-globe.x-globe.width/2)
      const rotating = !paused.value && pointers.size === 0
      if (rotating || dirty || spin || direction !== angle) {
        angle = direction
        if (rotating) longitude += dt*.017
        const delta = reduced.matches || Math.abs(spin)<.001 ? spin : spin*(1-Math.exp(-3*dt))
        longitude += delta
        spin -= delta
        draw(longitude, latitude, zoom, angle)
        dirty = false
      }
      frame = requestAnimationFrame(render)
    }
    render(last)
    await new Promise(requestAnimationFrame)
  } catch (error) {
    console.warn('Using Earth poster', error)
    fallback.value = true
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
  <div class="globe">
    <img v-if="fallback" class="w-full" src="/poster.webp" alt="Earth from space">
    <canvas v-else ref="canvas" width="1000" height="1000"
      class="w-full touch-none cursor-grab active:cursor-grabbing rounded-full"
      tabindex="0" role="button" aria-label="Pause globe rotation" :aria-pressed="paused"
      @keydown.space.prevent="paused = !paused" @keydown.enter.prevent="paused = !paused"
      @dblclick="paused = false" @wheel.prevent="changeZoom(Math.exp(-$event.deltaY*.001))"
      @pointerdown="press" @pointermove="move" @lostpointercapture="pointers.delete($event.pointerId)"
      @webglcontextlost="fallback = true" />
  </div>
</template>
