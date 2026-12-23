<script setup lang="ts">
const { panel } = defineProps<{ panel: HTMLElement }>()
const box = inject<Ref<{ x: number, y: number, w: number, h: number }>>('regionRect')!
const overlay = useTemplateRef('overlay')
const time = ref(0)
const destination = shallowRef<DOMRect>()
const viewport = shallowRef({ width: 0, height: 0 })
const resize = new ResizeObserver(() => {
  viewport.value = overlay.value!.getBoundingClientRect()
  destination.value = panel.getBoundingClientRect()
})
let frame = 0
let timer: ReturnType<typeof setTimeout>
let motion: MediaQueryList

// Seconds from entry. Sleep between passes, including while the map fits the square.
function start() {
  clearTimeout(timer)
  cancelAnimationFrame(frame)
  time.value = 0
  if (!motion.matches || document.hidden) return
  destination.value = panel.getBoundingClientRect()
  const begin = performance.now()
  function tick(now: number) {
    const t = (now - begin) / 1000
    if (t >= 4.8) {
      time.value = 0
      timer = setTimeout(start, 3000)
      return
    }
    time.value = t
    frame = requestAnimationFrame(tick)
  }
  frame = requestAnimationFrame(tick)
}

onMounted(() => {
  resize.observe(overlay.value!)
  resize.observe(panel)
  motion = matchMedia('(prefers-reduced-motion: no-preference)')
  motion.addEventListener('change', start)
  document.addEventListener('visibilitychange', start)
  timer = setTimeout(start, 480)
})
onBeforeUnmount(() => {
  clearTimeout(timer)
  cancelAnimationFrame(frame)
  resize.disconnect()
  motion.removeEventListener('change', start)
  document.removeEventListener('visibilitychange', start)
})

const clamp = (v: number) => Math.min(1, Math.max(0, v))
function smooth(value: number) {
  const t = clamp(value)
  return t * t * (3 - 2 * t)
}

const flight = computed(() => {
  const t = time.value
  if (!t || !overlay.value) return
  const { width: w, height: h } = viewport.value
  const size = Math.min(222, w * .38, h * .32)
  const area = box.value
  const center = Math.min(w - size / 2, Math.max(size / 2, area.x + area.w / 2))
  // Slow down over the selected area, then accelerate away.
  const angle = (t - 2.4) * .18 - 1.2 * clamp(1 - t) ** 3 + 1.2 * clamp(t - 3.8) ** 3
  const radius = Math.max(center, w - center) + size
  const x = center + radius * Math.sin(angle)
  // Center the arc in the map space above the phone sheet or beside the sidebar.
  const panel = destination.value
  const bottom = panel && panel.right >= w / 2 ? panel.top : h
  const top = bottom < h ? Math.min(h * .28, w < 365 ? 165 : 100) : 0
  const span = bottom - top
  const offset = (x - center) / (x < center ? center : w - center)
  const y = top + span * (.57 - .11 * offset ** 2) + size * .07
  const scan = (t - 1) / 2
  // Continue moving the fade mask for one second after the beam switches off.
  const line = area.y + area.h * scan
  return { x, y, size, line, scan, light: clamp(Math.min(scan, 1 - scan) * 10) }
})

const antenna = computed(() => {
  const target = destination.value
  const t = time.value
  if (!target || t <= 2.65 || t >= 4.75) return
  const side = target.right < viewport.value.width / 2
  const x = side ? target.right - 48 : target.left + target.width / 2
  const angle = side ? 40 : 12
  const tilt = angle * Math.PI / 180
  const lift = smooth((t - 2.65) / .55) * smooth((4.75 - t) / .45)
  return {
    x, y: target.top, angle, lift,
    // The feed sits 11px above the dish pivot in its rotated coordinates.
    feedX: x + 11 * Math.sin(tilt),
    feedY: target.top - 17 - 11 * Math.cos(tilt),
    received: smooth((t - 3.95) / .16) * smooth((4.4 - t) / .22),
  }
})

const packet = computed(() => {
  const dish = antenna.value
  const sat = flight.value
  if (!dish || !sat || time.value < 3.1 || time.value >= 4.2) return
  const p = smooth((time.value - 3.1) / .95)
  const fade = smooth((time.value - 3.94) / .26)
  return {
    x: sat.x + (dish.feedX - sat.x) * p,
    y: sat.y + (dish.feedY - sat.y) * p - 24 * p * (1 - p),
    scale: 1 - fade * .85,
    opacity: smooth((time.value - 3.1) / .1) * (1 - fade),
  }
})
</script>

<template>
  <svg ref="overlay" class="satellite-pass" aria-hidden="true">
    <defs>
      <linearGradient id="beam" x2="0" y2="1">
        <stop stop-color="white" stop-opacity=".04" />
        <stop offset="1" stop-color="white" stop-opacity=".2" />
      </linearGradient>
      <linearGradient id="grid-fade" x2="0" y2="1">
        <stop stop-color="white" stop-opacity="0" />
        <stop offset="1" stop-color="white" />
      </linearGradient>
      <mask v-if="flight" id="scan-trail" maskUnits="userSpaceOnUse"
        :x="box.x" :y="box.y" :width="box.w" :height="box.h">
        <rect :x="box.x" :y="flight.line - box.h / 2" :width="box.w" :height="box.h / 2" fill="url(#grid-fade)" />
      </mask>
      <pattern id="survey-grid" width="26" height="26" patternUnits="userSpaceOnUse">
        <path d="M26 0H0V26" fill="none" stroke="white" stroke-opacity=".8" />
      </pattern>
    </defs>
    <g v-if="flight">
      <rect v-if="flight.scan > 0 && flight.scan < 1.5" :x="box.x" :y="box.y" :width="box.w" :height="box.h"
        fill="url(#survey-grid)" mask="url(#scan-trail)" />
      <g v-if="flight.light" :opacity="flight.light">
        <path :d="`M${box.x} ${flight.line} L${flight.x} ${flight.y} L${box.x + box.w} ${flight.line}`"
          fill="url(#beam)" stroke="white" stroke-opacity=".85" />
        <path :d="`M${box.x} ${flight.line}h${box.w}`" stroke="white" stroke-width="6" opacity=".35" />
        <path :d="`M${box.x} ${flight.line}h${box.w}`" stroke="white" stroke-width="2" />
      </g>
      <image href="/orbiter.webp" :x="flight.x - flight.size * .485" :y="flight.y - flight.size * .235"
        :width="flight.size" :height="flight.size / 3" />
    </g>
  </svg>
  <Teleport to="body">
    <svg v-if="antenna" class="antenna" width="48" height="44" viewBox="-24 -44 48 44" aria-hidden="true"
      :style="{ transform: `translate(${antenna.x}px, ${antenna.y}px) scaleY(${antenna.lift})`, opacity: antenna.lift }">
      <path d="M-5 0L-2 -16H2L5 0" fill="#434951" stroke="#17191d" />
      <path d="M-10 0V-2Q-10 -4 -8 -4H8Q10 -4 10 -2V0" fill="#24272c" stroke="#9299a1" />
      <g :transform="`translate(0 -17) rotate(${antenna.angle})`">
        <path d="M-9 -2L0 -11L9 -2" stroke="#a4acb6" stroke-width="1.4" fill="none" />
        <path d="M-14 -3Q0 18 14 -3Z" fill="#3c424b" stroke="#14171b" />
        <ellipse cy="-3" rx="14" ry="2.5" fill="#15181d" stroke="#a9b0ba" />
        <path d="M0 -3V-11" stroke="#9aa3ad" stroke-width="1.5" />
        <circle cy="-11" r="2.5" fill="#c4c9ce" stroke="#24272c" />
        <path d="M-5 -16Q0 -20 5 -16M-8 -20Q0 -26 8 -20" fill="none" stroke="white"
          stroke-width="1.5" stroke-linecap="round" :opacity="antenna.received" />
      </g>
    </svg>
    <svg v-if="packet" class="data-packet" aria-hidden="true" width="22" height="16"
      :style="{ transform: `translate(${packet.x}px, ${packet.y}px) scale(${packet.scale})`, opacity: packet.opacity }">
      <rect x="1" y="1" width="20" height="14" rx="3" fill="white" stroke="#17191d" stroke-width="1.5" />
      <path d="M5 5h12M5 8h7m2 0h3M5 11h10" stroke="#17191d" stroke-width="1.4" />
    </svg>
  </Teleport>
</template>

<style scoped>
.satellite-pass image { filter: brightness(.62) contrast(1.1) drop-shadow(0 1px 1px #0006); }
.antenna, .data-packet { position: fixed; z-index: 10; pointer-events: none; }
.antenna { top: -44px; left: -24px; transform-origin: bottom center; }
.data-packet { top: -8px; left: -11px; }
.satellite-pass { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
</style>
