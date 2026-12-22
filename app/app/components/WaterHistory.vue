<script setup lang="ts">
import type { Square } from '../utils/square'

const props = defineProps<{ square: Square, years: { first_year: number, last_year: number }, name: string, dimensions: string }>()
const emit = defineEmits<{ edit: [], processing: [boolean] }>()
type Row = { year: number, quarter: number, day?: string, scenes?: string[], pixels: number, water_km2?: number,
  rejected: { day: string, reason: string, scenes: string[], pixels?: number }[] }
type Result = { type: 'complete', means: Record<string, number>, minima: number[], matched: Record<number, number>,
  quarters: number[], common_pixels: number, verified: boolean, citations?: string[] }
type Frame = Result | { type: 'started', rows: Row[], token: string, total: number, epsg: number }
  | { type: 'quarter', row: Row } | { type: 'error', message: string, retryable?: boolean }
const { apiBase } = useRuntimeConfig().public
const rows = ref<Row[]>([])
const result = ref<Result>()
const total = ref(0)
const epsg = ref(0)
const running = ref(false)
const message = ref('')
const retryable = ref(true)
let resume: string | undefined
let controller: AbortController | undefined

async function run() {
  const { latitude, longitude, side_meters } = props.square
  const { first_year, last_year } = props.years
  controller = new AbortController()
  const { signal } = controller
  running.value = true
  emit('processing', true)
  message.value = ''
  try {
    const response = await fetch(apiBase.replace(/\/$/, '') + '/api/v1/water-series', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, signal,
      body: JSON.stringify({ latitude, longitude, side_meters, first_year, last_year, resume }),
    })
    if (!response.ok || !response.body) throw Error()
    for await (const event of readEvents(response.body, (s): Frame => JSON.parse(s))) {
      if (signal.aborted) return
      if (event.type === 'started') {
        resume = event.token
        total.value = event.total
        epsg.value = event.epsg
        rows.value = event.rows
      } else if (event.type === 'quarter') rows.value.push(event.row)
      else if (event.type === 'error') {
        retryable.value = event.retryable !== false
        message.value = event.message
        return
      }
      else { result.value = event; return }
    }
    throw Error()
  } catch {
    message.value = signal.aborted ? 'Paused. Resume from the last completed quarter.' : 'History interrupted. Please retry.'
  } finally {
    running.value = false
    emit('processing', false)
  }
}
onMounted(run)
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <section class="region-panel conversation text-sm overflow-y-auto max-h-[48dvh]">
    <div class="flex justify-between items-center gap-2">
      <strong>{{ name }} · {{ years.first_year }}–{{ years.last_year }}</strong>
      <button class="underline shrink-0" @click="emit('edit')">Edit area</button>
    </div>
    <p class="text-xs text-sky-200">Selected square · {{ dimensions }}</p>
    <div v-if="!result" class="flex justify-between items-center my-2 gap-2" role="status">
      <span>{{ message || 'Checking Sentinel-2' }} · {{ rows.length }}/{{ 4 * (years.last_year - years.first_year + 1) }} quarters</span>
      <button v-if="retryable" class="btn btn-sm rounded-full" @click="running ? controller?.abort() : run()">{{ running ? 'Cancel' : resume ? 'Resume' : 'Retry' }}</button>
    </div>
    <template v-else>
      <p class="font-semibold mt-2" role="status">
        {{ result.minima.length ? 'Lowest provisional annual mean · ' + result.minima.join(' & ') : 'No annual minimum. Need multiple years, all quarters and 80% shared coverage.' }}
      </p>
      <p class="text-xs">Shared pixels · {{ result.common_pixels }} / {{ total }} · {{ result.quarters.map(q => 'Q' + q).join(', ') || 'No matched seasons' }}</p>
      <p v-if="Object.keys(result.means).length" class="text-xs">{{ result.quarters.length === 4 ? 'Annual means' : 'Matched-season means only' }} · candidate water</p>
      <div v-for="(mean, year) in result.means" :key="year" class="flex items-center gap-3 tabular-nums">
        {{ year }} <div class="flex-1"><div class="h-2 bg-teal-300 rounded" :style="{ width: mean / Math.max(...Object.values(result.means), .000001) * 100 + '%' }" /></div>
        {{ mean }} km²
      </div>
      <p class="text-xs">{{ result.verified ? 'Model finding verified against Python' : 'Python comparison' }} <span v-if="result.citations">· {{ result.citations.join(' · ') }}</span></p>
    </template>
    <p class="text-xs my-2">Candidate water · NDWI &gt; 0, SCL 4–6 · 10 m · EPSG {{ epsg || '…' }}. Seasonal threshold unvalidated. Samples cannot establish drought or volume.</p>
    <details v-for="(row,i) in rows" :key="i" class="border-t border-white/15 py-1 text-xs break-all">
      <summary class="cursor-pointer tabular-nums">{{ row.year }} Q{{ row.quarter }} · {{ row.day || 'Gap' }} · {{ result?.matched[i] != null ? result.matched[i] + ' km² matched' : row.pixels + ' usable pixels' }}</summary>
      <p>{{ row.pixels }} / {{ total }} usable · {{ row.water_km2 ?? '—' }} km² before matching</p>
      <a v-for="scene in row.scenes" :key="scene" class="block text-sky-200 underline" target="_blank" rel="noopener noreferrer"
        :href="'https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/' + encodeURIComponent(scene)">{{ scene }}</a>
      <details v-if="row.rejected.length"><summary class="cursor-pointer">{{ row.rejected.length }} rejected</summary>
        <p v-for="(r,j) in row.rejected" :key="j">{{ r.day }} · {{ r.reason }} · {{ r.pixels ?? 'unscreened' }} · {{ r.scenes.join(', ') }}</p>
      </details>
    </details>
    <p class="text-xs">Contains modified Copernicus Sentinel-2 data via Earth Search.</p>
  </section>
</template>
