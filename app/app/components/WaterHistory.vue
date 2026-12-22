<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Square } from '../utils/square'

const props = defineProps<{ map: LibreMap, credits: string, square: Square, years: { first_year: number, last_year: number }, name: string, dimensions: string }>()
const emit = defineEmits<{ edit: [], processing: [boolean] }>()
type Row = { year: number, quarter: number, day?: string, scenes?: string[], pixels: number, water_km2?: number,
  rejected: { day: string, reason: string, scenes: string[], pixels?: number }[] }
type Result = { type: 'complete', means: Record<string, number>, minima: number[], matched: Record<number, number>,
  largest_change_quarter: number | null, quarter_change_km2: Record<number, number>, quarters: number[], common_pixels: number, verified: boolean, citations?: string[] }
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

const { currentQuestion } = inject(chatKey)!
const months = ['Jan–Mar', 'Apr–Jun', 'Jul–Sep', 'Oct–Dec']
const peak = computed(() => Math.max(.0001, ...Object.values(result.value?.matched ?? {})))
const charts = computed(() => months.map((label, index) => ({
  label, quarter: index + 1,
  change: result.value?.quarter_change_km2[index + 1],
  samples: rows.value.flatMap((row, i) => row.quarter === index + 1
    ? [{ ...row, area: result.value?.matched[i] }] : []),
})))
const report = useTemplateRef('report')
const selected = ref(1)
const detail = computed(() => charts.value[selected.value - 1]!)
watch(result, value => {
  selected.value = value?.largest_change_quarter ?? value?.quarters[0] ?? 1
  report.value?.refresh()
}, { flush: 'post' })

const colors = ['#7fffd5', '#ffbf85', '#8ccaff', '#d5adff', '#f997b2', '#e3e987']
const x = (index: number) => 68 + index * 80
const y = (area: number) => 124 - 110 * area / peak.value
const series = computed(() => Object.entries(result.value?.means ?? {}).map(([year, mean], index) => {
  const points = charts.value.map((chart, i) => {
    const area = chart.samples.find(sample => sample.year === Number(year))?.area
    return area == null ? null : { x: x(i), y: y(area) }
  })
  return {
    year, mean, color: colors[index % colors.length],
    points: points.filter(point => point !== null),
    path: points.map((point, i) => point ? (points[i - 1] ? 'L' : 'M') + point.x + ' ' + point.y : '').join(' '),
  }
}))
const area = (value: number) => value.toLocaleString('en', { maximumSignificantDigits: 4 }) + ' km²'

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
  <WaterPanel ref="report" :map="map" :square="square" :name="name">
    <template #subtitle>
      {{ years.first_year }}<template v-if="years.last_year !== years.first_year">–{{ years.last_year }}</template> · Quarterly NDWI
    </template>
    <p class="bubble">{{ currentQuestion }}</p>
    <div class="text-xs text-teal-200 mb-2 font-semibold">EarthWatch</div>
    <div v-if="!result" class="flex justify-between items-center my-2 gap-2" role="status">
      <span>{{ message || 'Checking Sentinel-2' }} · {{ rows.length }}/{{ 4 * (years.last_year - years.first_year + 1) }} quarters</span>
      <button v-if="retryable" class="btn btn-sm rounded-full" @click="running ? controller?.abort() : run()">{{ running ? 'Cancel' : resume ? 'Resume' : 'Retry' }}</button>
    </div>
    <template v-else>
      <div class="text-sm leading-relaxed" role="status">
        <p v-if="result.minima.length">
          <strong>{{ result.minima.join(' and ') }}</strong>
          {{ result.minima.length > 1 ? 'tied for' : 'had' }} the lowest average visible water area in your square.
          The four quarterly readings averaged <strong>{{ area(result.means[result.minima[0]!]!) }}</strong>.
        </p>
        <p v-else-if="!result.quarters.length">No quarter had usable observations across all requested years.</p>
        <p v-else-if="!Object.keys(result.means).length">I can’t compare water areas reliably. Less than 80% of the square was usable across the matched samples.</p>
        <p v-else-if="result.quarters.length < 4">I could only compare {{ result.quarters.map(q => 'Q' + q).join(', ') }}. Missing observations prevent an annual ranking.</p>
        <p v-else>I measured four quarters in {{ years.first_year }}. I need another year to compare annual averages.</p>
      </div>
      <figure v-if="series.length" class="reveal mt-3">
        <figcaption class="flex justify-between items-baseline">
          <strong class="text-sm">Visible water · km²</strong>
          <span class="text-neutral">{{ result.quarters.length === 4 ? 'Annual' : 'Matched quarter' }} averages</span>
        </figcaption>
        <div class="flex gap-x-4 gap-y-1 flex-wrap my-2">
          <span v-for="line in series" :key="line.year" :style="{ color: line.color }">
            <i class="inline-block w-3 h-0.5 align-middle mr-1" :style="{ background: line.color }" />
            {{ line.year }} <strong>{{ area(line.mean) }}</strong>
          </span>
        </div>
        <div class="relative pb-11">
          <svg class="plot" viewBox="0 0 348 136" aria-hidden="true">
            <g v-for="tick in [0, .5, 1]" :key="tick" :transform="'translate(0 ' + y(tick * peak) + ')'">
              <text y="4" fill="#bbc4ca">{{ Number((tick * peak).toPrecision(3)) }}</text>
              <path d="M52 0H332" stroke="#ffffff24" />
            </g>
            <path :d="'M' + x(selected - 1) + ' 6V129'" stroke="#ffffff66" stroke-dasharray="3 4" />
            <g v-for="line in series" :key="line.year" :stroke="line.color" stroke-width="2.5">
              <path :d="line.path" />
              <circle v-for="point in line.points" :key="point.x" :cx="point.x" :cy="point.y"
                :r="point.x === x(selected - 1) ? 5 : 3" fill="#101217" />
            </g>
          </svg>
          <div class="quarters" role="group" aria-label="Inspect a quarter">
            <button v-for="chart in charts" :key="chart.quarter" :aria-pressed="selected === chart.quarter"
              @click="selected = chart.quarter">
              Q{{ chart.quarter }}
              <span class="block text-[11px]">{{ result.quarters.includes(chart.quarter) ? chart.label : 'Gap' }}</span>
            </button>
          </div>
        </div>
        <div class="summary" aria-live="polite">
          <template v-if="result.quarters.includes(selected)">
            <p v-if="detail.change === 0">Visible water covered the same area in Q{{ selected }} of {{ years.first_year }} and {{ years.last_year }}.</p>
            <p v-else-if="detail.change != null" class="text-sm text-white">
              <template v-if="selected === result.largest_change_quarter">{{ detail.label }} showed the biggest change.</template>
              In Q{{ selected }}, water covered <strong>{{ area(Math.abs(detail.change)) }} {{ detail.change > 0 ? 'more' : 'less' }}</strong>
              in {{ years.last_year }} than in {{ years.first_year }}.
            </p>
            <div v-for="sample in detail.samples" :key="sample.year" class="flex justify-between">
              <span>{{ sample.day }}</span><strong>{{ area(sample.area!) }}</strong>
            </div>
          </template>
          <p v-else>Q{{ selected }} was excluded from every average. No usable observation in {{ detail.samples.filter(s => !s.day).map(s => s.year).join(', ') }}.</p>
        </div>
      </figure>
      <p class="my-3 text-white/70">
        <template v-if="series.length">Each point uses one Sentinel-2 observation and the same usable pixels.</template>
        The square may include nearby water or miss parts of the water body.
        These provisional NDWI estimates can’t establish drought or water volume.
      </p>
    </template>
    <button class="chip" @click="emit('edit')">Edit area</button>
    <details :open="!result && !!message" class="mt-3">
      <summary class="cursor-pointer text-sky-200">Method, dates and satellite scenes</summary>
      <p class="text-xs mt-2">Selected square · {{ dimensions }}</p>
      <p v-if="result" class="text-xs">{{ result.common_pixels }} / {{ total }} shared pixels · {{ result.verified ? 'Model finding verified against Python' : 'Python comparison' }} {{ result.citations?.join(' · ') }}</p>
      <p v-for="line in series" :key="line.year">{{ line.year }} mean · {{ line.mean }} km²</p>
      <p class="text-xs my-2">Candidate water · NDWI &gt; 0, SCL 4–6 · 10 m · EPSG {{ epsg || '…' }}. Seasonal threshold unvalidated. At least 80% shared coverage required.</p>
      <details v-for="(row,i) in rows" :key="i" class="border-t border-white/15 py-1 text-xs break-all">
        <summary class="cursor-pointer tabular-nums">{{ row.year }} Q{{ row.quarter }} · {{ row.day || 'Gap' }} · {{ result?.matched[i] != null ? result.matched[i] + ' km² matched' : row.pixels + ' usable pixels' }}</summary>
        <p>{{ row.pixels }} / {{ total }} usable · {{ row.water_km2 ?? '—' }} km² before matching</p>
        <a v-for="scene in row.scenes" :key="scene" class="block text-sky-200 underline" target="_blank" rel="noopener noreferrer"
          :href="'https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/' + encodeURIComponent(scene)">{{ scene }}</a>
        <details v-if="row.rejected.length"><summary class="cursor-pointer">{{ row.rejected.length }} rejected</summary>
          <p v-for="(r,j) in row.rejected" :key="j">{{ r.day }} · {{ r.reason }} · {{ r.pixels ?? 'unscreened' }} · {{ r.scenes.join(', ') }}</p>
        </details>
      </details>
    </details>
    <p class="text-xs mt-3 text-white/60">Contains modified Copernicus Sentinel-2 data via Earth Search.</p>
    <p v-if="credits" class="text-neutral">{{ credits }}</p>
  </WaterPanel>
</template>

<style scoped>
.observation svg.plot { width: 100%; height: auto; stroke: none; display: block; }
.quarters { position: absolute; inset: 0 0 0 8.046%; display: grid; grid-template-columns: repeat(4, 1fr); align-items: end; }
.quarters button { height: 44px; position: relative; border-radius: 12px; color: #bbc4ca; }
.quarters button::before { content: ''; position: absolute; inset: auto 0 100%; aspect-ratio: 80 / 136; }
.quarters button:hover { background: #ffffff10; }
.quarters button[aria-pressed=true] { color: #9bf5dd; background: #7fffd51a; }
</style>
