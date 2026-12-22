<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Analysis, Period } from '../composables/usePreflight'
import type { Square } from '../utils/square'

const props = defineProps<{ analysis: Analysis, map: LibreMap, credits: string, square: Square, years: Period, name: string, dimensions: string }>()
const emit = defineEmits<{ edit: [], processing: [boolean] }>()
const label = props.analysis === 'vegetation' ? 'Green cover' : 'Visible water'
const indices = props.analysis === 'combined' ? 'NDWI + NDVI' : props.analysis === 'vegetation' ? 'NDVI' : 'NDWI'
type Comparison = { green_km2: number, unclear_km2: number, water_to_green: number | null }
type Row = { excluded?: Record<string, number>, screened_day?: string, year: number, quarter: number, day?: string, scenes?: string[], pixels: number, water_km2?: number, green_km2?: number, unclear_km2?: number, water_to_green?: number | null,
  rejected: { day: string, reason: string, scenes: string[], pixels?: number }[] }
type Change = { gain_km2: number, loss_km2: number, net_km2: number, relative: number | null,
  zones: Record<string, { shared: number, total: number, net_km2: number | null }> }
type Result = {
  frequency: { water: string, views: string, counts: string, stride: number, samples: number } | null
  change: Record<number, Record<string, Change>>
  excluded_km2: number
  quarter_pixels: Record<number, number | null>, type: 'complete', analysis: Analysis, green_threshold?: number,
  green_means: Record<string, number>, comparisons: Record<number, Comparison>, transitions: Record<number, { image: string, km2: number, share: number | null }>, means: Record<string, number>, minima: number[], matched: Record<number, number>,
  mean_change_km2: number | null, largest_change_quarter: number | null, quarter_change_km2: Record<number, number>, quarters: number[], common_pixels: number, verified: boolean, citations?: string[] }
type Frame = { downloaded_bytes?: number } & (Result | { type: 'started', rows: Row[], token: string, total: number, epsg: number }
  | { type: 'quarter', row: Row } | { type: 'error', message: string, retryable?: boolean })
const { apiBase } = useRuntimeConfig().public
const rows = ref<Row[]>([])
const result = ref<Result>()
const downloaded = ref<number>()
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
    ? [{ ...row, comparison: result.value?.comparisons[i], area: result.value?.matched[i] }] : []),
})))
function exclusions(row: Row) {
  return Object.entries(row.excluded ?? {}).sort((a, b) => b[1] - a[1])
    .map(([reason, count]) => count.toLocaleString() + ' ' + reason).join(', ')
}

function omission(q: number) {
  const pixels = result.value?.quarter_pixels[q]
  const samples = rows.value.filter(row => row.quarter === q)
  const worst = samples.sort((a, b) => a.pixels - b.pixels)[0]
  if (pixels == null && !worst?.excluded) return 'No usable observation in ' + samples.filter(row => !row.day).map(row => row.year).join(', ') + '.'
  if (pixels != null && pixels * 5 >= total.value * 4) return 'Including this quarter would reduce shared coverage below 80%.'
  const reason = worst && Object.entries(worst.excluded ?? {}).sort((a, b) => b[1] - a[1])[0]
  const coverage = pixels == null ? 'No usable observation.' : (Math.floor(pixels * 1000 / total.value) / 10) + '% shared coverage, below 80%.'
  return coverage + (reason && worst ? ' Main exclusion on ' + (worst.day ?? worst.screened_day) + ' was ' + reason[0] + '.' : '')
}
const report = useTemplateRef('report')
const selected = ref(1)
const transition = computed(() => result.value?.transitions[selected.value])
const detail = computed(() => charts.value[selected.value - 1]!)
watch(result, value => {
  selected.value = value?.largest_change_quarter ?? value?.quarters[0] ?? 1
})
watch(result, () => report.value?.refresh(), { flush: 'post' })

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
const { area, hectares, unit, convert } = useArea()
const relative = new Intl.NumberFormat('en', { style: 'percent', signDisplay: 'exceptZero', maximumSignificantDigits: 3 })

function rerun() {
  resume = undefined
  rows.value = []
  result.value = undefined
  downloaded.value = undefined
  retryable.value = true
  run()
}

async function run() {
  const { latitude, longitude, side_meters } = props.square
  const { first_year, last_year, endpoints_only } = props.years
  controller = new AbortController()
  const { signal } = controller
  running.value = true
  emit('processing', true)
  message.value = ''
  try {
    const response = await fetch(apiBase.replace(/\/$/, '') + '/api/v1/water-series', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, signal,
      body: JSON.stringify({ analysis: props.analysis, latitude, longitude, side_meters, first_year, last_year, endpoints_only, resume }),
    })
    if (!response.ok || !response.body) throw Error()
    for await (const event of readEvents(response.body, (s): Frame => JSON.parse(s))) {
      if (signal.aborted) return
      if (event.downloaded_bytes != null) downloaded.value = event.downloaded_bytes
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
      else if (event.analysis === props.analysis) { result.value = event; return }
      else throw Error()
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
      {{ periodLabel(years) }} · Quarterly {{ indices }}
    </template>
    <p class="bubble">{{ currentQuestion }}</p>
    <div class="text-xs text-teal-200 mb-2 font-semibold">EarthWatch</div>
    <MapDownload :bytes="downloaded" />
    <div v-if="!result" class="flex justify-between items-center my-2 gap-2" role="status">
      <span>{{ message || 'Checking Sentinel-2' }} · {{ rows.length }}/{{ years.quarters }} quarters</span>
      <button v-if="retryable" class="btn btn-sm rounded-full" @click="running ? controller?.abort() : run()">{{ running ? 'Cancel' : resume ? 'Resume' : 'Retry' }}</button>
    </div>
    <template v-else>
      <div class="flex justify-end mb-2">
        <button class="chip" @click="hectares = !hectares">Show {{ hectares ? 'km²' : 'hectares' }}</button>
      </div>
      <div class="text-sm leading-relaxed" role="status">
        <div v-if="analysis === 'combined' && series.length">
          <strong>{{ result.quarters.length === 4 ? 'Annual' : 'Matched quarter' }} averages in the selected square</strong>
          <table class="w-full my-2 text-right tabular-nums">
            <thead><tr><th class="text-left">Year</th><th class="text-sky-200">Water</th><th class="text-emerald-200">Green cover</th></tr></thead>
            <tbody><tr v-for="line in series" :key="line.year">
              <td class="text-left">{{ line.year }}</td><td>{{ area(line.mean) }}</td><td>{{ area(result.green_means[line.year]!) }}</td>
            </tr></tbody>
          </table>
          <p>Select a quarter for the water-to-green ratio<span v-if="years.first_year !== years.last_year"> and transition map</span>.</p>
        </div>
        <p v-else-if="result.mean_change_km2 != null">
          {{ result.quarters.length === 4 ? 'Annual mean' : 'Matched-quarter mean' }} {{ label.toLowerCase() }}
          <template v-if="result.mean_change_km2 === 0">was unchanged</template>
          <template v-else>{{ result.mean_change_km2 > 0 ? 'increased' : 'decreased' }} by <strong>{{ area(Math.abs(result.mean_change_km2)) }}</strong></template>
          from {{ years.first_year }} to {{ years.last_year }} in your square.
          <span v-if="result.quarters.length < 4">Only {{ result.quarters.map(q => 'Q' + q).join(', ') }} met the shared coverage requirement together.</span>
        </p>
        <p v-else-if="result.minima.length">
          <strong>{{ result.minima.join(' and ') }}</strong>
          {{ result.minima.length > 1 ? 'tied for' : 'had' }} the lowest average {{ label.toLowerCase() }} area in your square.
          The four quarterly readings averaged <strong>{{ area(result.means[result.minima[0]!]!) }}</strong>.
        </p>
        <p v-else-if="!result.quarters.length">No quarter reached 80% shared coverage across the requested years.</p>
        <p v-else-if="!Object.keys(result.means).length">I can’t compare areas reliably. Less than 80% of the square was usable across the matched samples.</p>
        <p v-else-if="result.quarters.length < 4">I could only compare {{ result.quarters.map(q => 'Q' + q).join(', ') }}. Incomplete coverage prevents an annual ranking.</p>
        <p v-else>I measured four quarters in {{ years.first_year }}. I need another year to compare annual averages.</p>
      </div>
      <p v-for="chart in charts.filter(c => !result?.quarters.includes(c.quarter))" :key="chart.quarter" class="mt-2 text-xs text-amber-100">
        Q{{ chart.quarter }} ({{ chart.label }}) excluded. {{ omission(chart.quarter) }}
      </p>
      <PairMap v-if="years.endpoints_only && resume && series.length" :map="map" :token="resume"
        :quarter="selected" :days="result.quarters.includes(selected) ? detail.samples.map(s => s.day!) : []"
        :analysis="analysis" @download="downloaded = $event" @rerun="rerun" />
      <figure v-if="series.length" class="reveal mt-3">
        <figcaption class="flex justify-between items-baseline">
          <strong class="text-sm">{{ label }} · {{ unit }}</strong>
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
              <text y="4" fill="#bbc4ca">{{ Number(convert(tick * peak).toPrecision(3)) }}</text>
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
            <p v-if="detail.change === 0">{{ label }} was unchanged in area in Q{{ selected }} of {{ years.first_year }} and {{ years.last_year }}.</p>
            <p v-else-if="detail.change != null" class="text-sm text-white">
              <template v-if="selected === result.largest_change_quarter">{{ detail.label }} showed the biggest change.</template>
              In Q{{ selected }}, {{ analysis === 'vegetation' ? 'vegetation' : 'visible water' }} covered <strong>{{ area(Math.abs(detail.change)) }} {{ detail.change > 0 ? 'more' : 'less' }}</strong>
              in {{ years.last_year }} than in {{ years.first_year }}.
            </p>
            <div v-for="(delta, name) in result.change[selected]" :key="name" class="my-3 border-t border-white/10 pt-2 tabular-nums">
              <div class="flex justify-between font-medium text-white">
                <span>{{ name === 'water' ? 'Water' : 'Green cover' }} · {{ years.first_year }} → {{ years.last_year }}</span>
                <span>{{ delta.relative == null ? 'No baseline cover' : relative.format(delta.relative) }}</span>
              </div>
              <div class="grid grid-cols-3 gap-1 my-2">
                <span class="text-teal-200">Gained<br>{{ area(delta.gain_km2) }}</span>
                <span class="text-orange-200">Lost<br>{{ area(delta.loss_km2) }}</span>
                <span>Net<br>{{ area(delta.net_km2) }}</span>
              </div>
              <details>
                <summary class="cursor-pointer text-sky-200">Net change by quadrant</summary>
                <div class="grid grid-cols-2 gap-1 my-2">
                  <div v-for="(zone, direction) in delta.zones" :key="direction" class="bg-white/5 p-2 rounded-lg">
                    {{ direction }} · {{ zone.net_km2 == null ? 'Gap' : area(zone.net_km2) }}
                    <p class="text-white/60">{{ zone.shared }} / {{ zone.total }} pixels</p>
                  </div>
                </div>
                North is up. Each quadrant needs 80% shared coverage.
              </details>
            </div>
            <p>{{ area(result.excluded_km2) }} outside shared coverage</p>
            <div v-for="sample in detail.samples" :key="sample.year" class="mt-2">
              <div class="flex justify-between"><span>{{ sample.day }}</span><strong>{{ area(sample.area!) }} {{ label.toLowerCase() }}</strong></div>
              <template v-if="sample.comparison">
                <p class="text-emerald-200">{{ area(sample.comparison.green_km2) }} green · {{ area(sample.comparison.unclear_km2) }} unclear</p>
                <p>Water / green · {{ sample.comparison.water_to_green?.toPrecision(3) ?? 'No green cover' }}</p>
              </template>
            </div>
            <div v-if="transition" class="mt-3 border-t border-white/15 pt-3">
              <strong>Water to green cover · Q{{ selected }}</strong>
              <p>{{ years.first_year }} → {{ years.last_year }} · {{ area(transition.km2) }} · {{ transition.share == null ? 'No earlier water' : (transition.share * 100).toLocaleString('en', { maximumSignificantDigits: 3 }) + '% of earlier water' }}</p>
              <img class="w-full my-2 rounded-lg" :src="transition.image" alt="North-up water to vegetation transition in the selected square">
              <p>Green marks transitions, blue other earlier water, cream other shared cells and grey excluded areas. North is up. Small changes are enlarged for visibility.</p>
            </div>
          </template>
          <p v-else>Q{{ selected }} was excluded from every average. {{ omission(selected) }}</p>
        </div>
      </figure>
      <WaterFrequency v-if="result.frequency" :data="result.frequency" />
      <p class="my-3 text-white/70">
        <template v-if="series.length">Each point uses one Sentinel-2 observation and the same usable pixels.</template>
        The square may include nearby features or miss parts of the named place.
        <template v-if="analysis !== 'water'">Provisional NDVI &gt; {{ result.green_threshold }}. Greenness cannot establish forest loss or plant health.</template>
        <template v-if="analysis !== 'vegetation'">These provisional estimates can’t establish drought or water volume.</template>
        <template v-if="analysis === 'combined'">Pixels meeting both rules count only as unclear. Vegetation may hide water.</template>
      </p>
    </template>
    <button class="chip" @click="emit('edit')">Edit area</button>
    <details :open="!result && !!message" class="mt-3">
      <summary class="cursor-pointer text-sky-200">Method, dates and satellite scenes</summary>
      <p class="text-xs mt-2">Selected square · {{ dimensions }}</p>
      <p v-if="result" class="text-xs">{{ result.common_pixels }} / {{ total }} shared pixels · {{ result.verified ? 'Model finding verified against Python' : 'Python comparison' }} {{ result.citations?.join(' · ') }}</p>
      <p v-for="line in series" :key="line.year">{{ line.year }} mean · {{ area(line.mean) }}</p>
      <p class="text-xs my-2"><span v-if="analysis !== 'vegetation'">Water · NDWI (B03, B08) &gt; 0. </span><span v-if="analysis !== 'water'">Green · NDVI (B08, B04) &gt; {{ result?.green_threshold ?? 'provisional cutoff' }}. </span>SCL 4–6 · 10 m · EPSG {{ epsg || '…' }}. Seasonal threshold unvalidated. At least 80% shared coverage required.</p>
      <details v-for="(row,i) in rows" :key="i" class="border-t border-white/15 py-1 text-xs break-all">
        <summary class="cursor-pointer tabular-nums">{{ row.year }} Q{{ row.quarter }} · {{ row.day || 'Gap' }} · {{ result?.matched[i] != null ? area(result.matched[i]!) + ' matched' : row.pixels + ' usable pixels' }}</summary>
        <p>{{ row.pixels }} / {{ total }} usable · before matching
          <span v-if="row.water_km2 != null"> · {{ area(row.water_km2) }} water</span>
          <span v-if="row.green_km2 != null"> · {{ area(row.green_km2) }} green</span>
          <span v-if="row.unclear_km2 != null"> · {{ area(row.unclear_km2) }} unclear · water / green {{ row.water_to_green?.toPrecision(3) ?? 'undefined' }}</span></p>
        <p v-if="exclusions(row)">Excluded cells on {{ row.day ?? row.screened_day }} · {{ exclusions(row) }}</p>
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
