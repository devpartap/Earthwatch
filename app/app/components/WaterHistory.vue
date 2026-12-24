<script setup lang="ts">
import type { Map as LibreMap } from 'maplibre-gl'
import type { Analysis, Period } from '../composables/usePreflight'
import type { Square } from '../utils/square'

const props = defineProps<{ analysis: Analysis, map: LibreMap, credits: string, square: Square, years: Period, name: string, dimensions: string }>()
const emit = defineEmits<{ edit: [] }>()
const label = props.analysis === 'vegetation' ? 'Green cover' : 'Visible water'
const bands = {
  water: 'B03 (green), B08 (near-infrared)',
  vegetation: 'B04 (red), B08 (near-infrared)',
  combined: 'B03 (green), B04 (red), B08 (near-infrared)',
}
const indices = props.analysis === 'combined' ? 'NDWI + NDVI' : props.analysis === 'vegetation' ? 'NDVI' : 'NDWI'
type Comparison = { green_km2: number, unclear_km2: number, water_to_green: number | null }
type Row = { gap_reason?: string, days_apart?: number, cloud?: number, fallback?: boolean, excluded?: Record<string, number>, screened_day?: string, year: number, quarter: number, day?: string, scenes?: string[], pixels: number, water_km2?: number, green_km2?: number, unclear_km2?: number, water_to_green?: number | null,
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
type Activity = {
  type: 'progress', stage: 'search' | 'imagery' | 'report', year: number | null, quarter: number | null, elapsed_seconds: number
  phase?: keyof typeof observationStages, day?: string | null, tile?: number | null
  imagery_bytes?: number, imagery_total_bytes?: number | null
  candidate?: number, candidates?: number, tiles?: number, quarter_complete?: boolean
}
type Frame = { downloaded_bytes?: number } & (Result | { type: 'started', rows: Row[], token: string, total: number, epsg: number, resolution?: number }
  | Activity
  | { type: 'quarter', row: Row } | { type: 'error', message: string, retryable?: boolean })
const { apiBase } = useRuntimeConfig().public
const rows = ref<Row[]>([])
const result = ref<Result>()
const downloaded = ref<number>()
const total = ref(0)
const epsg = ref(0)
const resolution = ref<number>()
const running = ref(false)
const message = ref('')
const activity = shallowRef<Activity>()
const phase = computed(() => {
  const event = activity.value
  if (event?.stage === 'report' || rows.value.length === props.years.quarters) return 'Comparing samples'
  if (event?.phase) return observationStages[event.phase]
  return event?.stage === 'imagery' ? observationStages.downloading : observationStages.metadata
})
// Paired searches alternate between years before either quarter is recorded.
const downloads = ref<Record<string, { fraction: number, size: string }>>({})
function trackDownload(event: Activity) {
  if (event.stage !== 'imagery') {
    downloads.value = {}
    return
  }
  const key = event.year + ' Q' + event.quarter
  if (event.quarter_complete) {
    downloads.value[key] = { fraction: 1, size: 'Screened' }
    return
  }
  if (!event.tile) return
  const ready = event.imagery_bytes ?? 0
  const total = event.imagery_total_bytes
  const tileFraction = total ? ready / total : 0
  const dateFraction = (event.tile - 1 + tileFraction) / (event.tiles ?? event.tile)
  const fraction = ((event.candidate ?? 1) - 1 + dateFraction) / (event.candidates ?? 1)
  const size = total ? `Tile · ${(ready / 1e6).toFixed(2)} / ${(total / 1e6).toFixed(2)} MB` : 'Checking quality'
  downloads.value[key] = { fraction, size }
}
const retryable = ref(true)
let resume: string | undefined
let controller: AbortController | undefined

const { currentQuestion } = inject(chatKey)!
const ranking = computed(() => props.analysis === 'water' && props.years.objective === 'minimum_annual_visible_water_area')
const list = new Intl.ListFormat('en')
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

function gapLabel(q: number) {
  const pixels = result.value?.quarter_pixels[q]
  if (pixels == null) return 'Missing observations'
  if (pixels * 5 >= total.value * 4) return 'Too little overlap with other quarters'
  return (Math.floor(1000 * pixels / total.value) / 10) + '% shared coverage (80% required)'
}

function omission(q: number) {
  const pixels = result.value?.quarter_pixels[q]
  const samples = rows.value.filter(row => row.quarter === q)
  if (samples[0]?.gap_reason) return samples[0].gap_reason
  const worst = samples.sort((a, b) => a.pixels - b.pixels)[0]
  if (pixels == null && !worst?.excluded) return 'No usable observation in ' + samples.filter(row => !row.day).map(row => row.year).join(', ') + '.'
  if (pixels != null && pixels * 5 >= total.value * 4) return 'Including this quarter would reduce shared coverage below 80%.'
  const reason = worst && Object.entries(worst.excluded ?? {}).sort((a, b) => b[1] - a[1])[0]
  const coverage = pixels == null ? 'No usable observation.' : 'The same 80% of the square must be usable on every date.'
  return coverage + (reason && worst ? ' On ' + (worst.day ?? worst.screened_day) + ', the main reason for missing pixels was ' + reason[0] + '.' : '')
}
const report = useTemplateRef('report')
const selected = ref(1)
const transition = computed(() => result.value?.transitions[selected.value])
const detail = computed(() => charts.value[selected.value - 1]!)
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
  library.save({ pairs: undefined })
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
  activity.value = undefined
  downloads.value = {}
  running.value = true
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
        resolution.value = event.resolution ?? 10
        rows.value = event.rows
      } else if (event.type === 'progress') {
        activity.value = event
        trackDownload(event)
      } else if (event.type === 'quarter') {
        rows.value.push(event.row)
        activity.value = undefined
      } else if (event.type === 'error') {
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
  }
}
const library = inject(libraryKey)!
const restored = library.get<Result>('annualResult')
if (restored) result.value = restored
library.bind({ rows, total, epsg, resolution, downloaded, annualResult: result, selected, hectares })
watch(result, value => {
  selected.value = value?.largest_change_quarter ?? value?.quarters[0] ?? 1
})
watch(result, () => report.value?.refresh(), { flush: 'post' })

watch(result, data => {
  if (!data) return
  library.save({ rows: rows.value })
  const image = data.frequency?.water || data.transitions[selected.value]?.image
  if (image) library.thumbnail(image)
})
onMounted(() => {
  if (restored) return
  if (library.get('measuring')) {
    rows.value = []
    message.value = 'Comparison interrupted. Retry to start again'
    return
  }
  library.save({ measuring: true })
  run()
})
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <WaterPanel :resolution="resolution" v-model:hectares="hectares" :bytes="downloaded" ref="report" :processing="running" :map="map" :square="square" :name="name">
    <template #subtitle>
      {{ periodLabel(years) }} · {{ indices }}
    </template>
    <p class="bubble">{{ currentQuestion }}</p>
    <ObservationProgress v-if="running" :phase="phase" :quarters="{ done: rows.length, total: years.quarters }">
      <template #downloads>
        <div v-for="(bar, key) in downloads" :key="key" class="mt-1 mb-2">
          <div role="progressbar" :aria-label="key + ' imagery'" :aria-valuenow="Math.round(bar.fraction * 100)"
            class="h-1.5 overflow-hidden rounded-full bg-white/15">
            <div class="h-full origin-left rounded-full bg-teal-200 motion-safe:transition-transform motion-safe:duration-300 motion-safe:ease-linear"
              :style="{ transform: 'scaleX(' + bar.fraction + ')' }" />
          </div>
          <div class="mt-1 flex flex-wrap justify-between gap-x-2 text-xs font-normal text-[#bfc5c9] tabular-nums">
            <span>{{ key }}</span>
            <span>{{ bar.size }}</span>
          </div>
        </div>
      </template>
      <div class="flex justify-between items-center gap-2 mb-3">
        <div role="status">
          {{ rows.length }}/{{ years.quarters }} quarters
          <template v-if="activity?.year"> · {{ activity.year }} Q{{ activity.quarter }}</template>
          <template v-if="activity"> · {{ activity.elapsed_seconds }}s</template>
          <p v-if="activity?.day" class="text-xs text-[#bfc5c9] mt-1">
            {{ activity.day }} UTC<template v-if="activity.tile"> · Tile {{ activity.tile }}</template>
          </p>
        </div>
        <button class="btn btn-sm rounded-full" @click="controller?.abort()">Cancel</button>
      </div>
    </ObservationProgress>
    <p v-if="running" class="text-xs text-[#bfc5c9]">{{ bands[analysis] }} · SCL quality mask</p>
    <div v-else-if="!result" class="flex justify-between items-center my-2 gap-2" role="status">
      <div>{{ message }} · {{ rows.length }}/{{ years.quarters }} quarters</div>
      <button v-if="retryable" class="btn btn-sm rounded-full" @click="run()">{{ resume ? 'Resume' : 'Retry' }}</button>
    </div>
    <template v-else>
      <div class="text-[15px] leading-relaxed" role="status">
        <p v-if="!series.length">I couldn’t compare the observations. They need to share usable imagery over at least 80% of your square.</p>
        <p v-else-if="ranking && result.minima.length">
          <strong>{{ list.format(result.minima.map(String)) }}</strong>
          {{ result.minima.length > 1 ? 'tied for' : 'had' }} the least visible water in your square,
          averaging <strong>{{ area(result.means[result.minima[0]!]!) }}</strong> across four quarters.
        </p>
        <p v-else-if="ranking && series.length > 1">I can’t rank full years because some quarters lack enough usable imagery.</p>
        <p v-else-if="analysis === 'combined'">The table shows how much of your square was covered by water and vegetation on average.</p>
        <p v-else-if="series.length === 1">
          {{ label }} averaged <strong>{{ area(series[0]!.mean) }}</strong> in your square in {{ years.first_year }}.
          <template v-if="ranking">I need at least two years to identify the lowest average.</template>
        </p>
        <p v-else-if="result.mean_change_km2 != null">
          In your square, {{ analysis === 'vegetation' ? 'vegetation' : 'visible water' }}
          <template v-if="result.mean_change_km2 === 0">covered the same area on average</template>
          <template v-else>covered <strong>{{ area(Math.abs(result.mean_change_km2)) }} {{ result.mean_change_km2 > 0 ? 'more' : 'less' }}</strong> on average</template>
          in {{ years.last_year }} than in {{ years.first_year }}.
        </p>
        <p v-else>In your square, {{ label.toLowerCase() }} averaged <strong>{{ area(result.means[years.first_year]!) }}</strong> in {{ years.first_year }}
          and <strong>{{ area(result.means[years.last_year]!) }}</strong> in {{ years.last_year }}.</p>
      </div>
      <p v-if="series.length && result.quarters.length < 4" class="text-neutral mt-2">
        Based on {{ list.format(result.quarters.map(q => 'Q' + q)) }} only.
      </p>
      <details v-for="chart in charts.filter(c => !result?.quarters.includes(c.quarter))" :key="chart.quarter" class="mt-2 text-xs text-amber-100">
        <summary class="cursor-pointer">Q{{ chart.quarter }} ({{ chart.label }}) excluded · {{ gapLabel(chart.quarter) }}</summary>
        <p class="mt-1">{{ omission(chart.quarter) }}</p>
      </details>
      <figure v-if="series.length" class="reveal mt-4">
        <figcaption class="flex justify-between items-baseline">
          <strong class="text-sm">{{ label }} · {{ unit }}</strong>
          <span class="text-neutral">{{ result.quarters.length === 4 ? 'Annual averages' : 'Quarter averages' }}</span>
        </figcaption>
        <table v-if="analysis === 'combined'" class="w-full my-2 text-right">
          <thead><tr><th class="text-left">Year</th><th>Water</th><th>Green cover</th></tr></thead>
          <tbody><tr v-for="line in series" :key="line.year">
            <td class="text-left" :style="{color: line.color}">{{ line.year }}</td><td>{{ area(line.mean) }}</td><td>{{ area(result.green_means[line.year]!) }}</td>
          </tr></tbody>
        </table>
        <div v-else class="grid grid-cols-2 gap-1 my-2 text-xs">
          <div v-for="line in series" :key="line.year" class="flex items-center gap-2" :style="{ color: line.color }">
            <i class="w-3 h-0.5" :style="{ background: line.color }" />
            {{ line.year }} <strong>{{ area(line.mean) }}</strong>
          </div>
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
        <PairMap v-if="series.length > 1" :quarters="result.quarters" :map="map" :token="resume"
          :quarter="selected" :days="result.quarters.includes(selected) ? [detail.samples[0]!.day!, detail.samples.at(-1)!.day!] : []"
          :analysis="analysis" @download="downloaded = $event" @rerun="rerun" />
        <div class="summary" aria-live="polite">
          <template v-if="result.quarters.includes(selected)">
            <p v-if="detail.samples[0]?.days_apart != null" class="text-xs">
              Seasonal gap of {{ detail.samples[0].days_apart }} days{{ detail.samples[0].fallback ? ' · Wider date or cloud limits used' : '' }}
            </p>
            <p v-if="detail.change === 0">{{ label }} was unchanged in area in Q{{ selected }} of {{ years.first_year }} and {{ years.last_year }}.</p>
            <p v-else-if="detail.change != null" class="text-sm text-white">
              <template v-if="selected === result.largest_change_quarter">{{ detail.label }} showed the biggest change.</template>
              In Q{{ selected }}, {{ analysis === 'vegetation' ? 'vegetation' : 'visible water' }} covered <strong>{{ area(Math.abs(detail.change)) }} {{ detail.change > 0 ? 'more' : 'less' }}</strong>
              in {{ years.last_year }} than in {{ years.first_year }}.
            </p>
            <div v-for="sample in detail.samples" :key="sample.year" class="mt-1">
              <div class="flex justify-between"><span>{{ sample.day }}</span><strong>{{ area(sample.area!) }}</strong></div>
              <template v-if="sample.comparison">
                <p class="text-emerald-200">{{ area(sample.comparison.green_km2) }} green · {{ area(sample.comparison.unclear_km2) }} unclear</p>
                <p>Water / green · {{ sample.comparison.water_to_green?.toPrecision(3) ?? 'No green cover' }}</p>
              </template>
            </div>
            <details v-if="detail.change != null">
              <summary class="report-toggle">Gains and losses · {{ years.first_year }} → {{ years.last_year }}</summary>
              <div v-for="(delta, name) in result.change[selected]" :key="name" class="my-3 tabular-nums">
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
            </details>
            <div v-if="transition" class="mt-4">
              <strong>Water to green cover · Q{{ selected }}</strong>
              <p>{{ years.first_year }} → {{ years.last_year }} · {{ area(transition.km2) }} · {{ transition.share == null ? 'No earlier water' : (transition.share * 100).toLocaleString('en', { maximumSignificantDigits: 3 }) + '% of earlier water' }}</p>
              <img class="w-full my-2 rounded-lg" :src="transition.image" alt="North-up water to vegetation transition in the selected square">
              <p>Green marks transitions, blue other earlier water, cream other shared cells and grey excluded areas. North is up. Small changes are enlarged for visibility.</p>
            </div>
          </template>
          <p v-else>Q{{ selected }} excluded · {{ gapLabel(selected) }}. {{ omission(selected) }}</p>
        </div>
      </figure>
      <WaterFrequency v-if="result.frequency" :data="result.frequency" />
    </template>
    <details class="report-info">
      <summary class="report-toggle">Info</summary>
      <p v-if="result && series.length">
        Each point uses one Sentinel-2 observation. Only pixels usable on every compared date count toward the measurements.
        This excludes {{ area(result.excluded_km2) }} of the square.
      </p>
      <p>
        The square may include nearby features or miss parts of the named place.
        <template v-if="analysis !== 'vegetation'">These provisional estimates can’t establish drought or water volume.</template>
        <template v-if="analysis !== 'water'">Greenness cannot establish forest loss or plant health.</template>
        <template v-if="analysis === 'combined'">Pixels meeting both rules count only as unclear. Vegetation may hide water.</template>
      </p>
      <p>Contains modified Copernicus Sentinel-2 data via Earth Search.</p>
      <p v-if="credits">{{ credits }}</p>
      <strong class="block mt-4">Method and satellite scenes</strong>
      <p class="text-xs mt-2">Selected square · {{ dimensions }}</p>
      <p v-if="result" class="text-xs">{{ result.common_pixels }} / {{ total }} shared pixels · {{ result.verified ? 'Model finding verified against Python' : 'Python comparison' }} {{ result.citations?.join(' · ') }}</p>
      <p class="text-xs my-2"><span v-if="analysis !== 'vegetation'">Water · NDWI (B03, B08) &gt; 0. </span><span v-if="analysis !== 'water'">Green · NDVI (B08, B04) &gt; {{ result?.green_threshold ?? 'provisional cutoff' }}. </span>SCL 4–6 · {{ resolution }} m · EPSG {{ epsg || '…' }}. Seasonal threshold unvalidated. At least 80% shared coverage required.</p>
      <p v-if="years.quarters === 8" class="text-xs">Pairs favor low, similar tile cloud cover and dates within 7 calendar days across years. If needed, limits widen to 15 days and 25% cloud cover.</p>

      <details v-for="(row,i) in rows" :key="i" class="py-1 text-xs break-all">
        <summary class="cursor-pointer tabular-nums">{{ row.year }} Q{{ row.quarter }} · {{ row.day || 'Gap' }} · {{ result?.matched[i] != null ? area(result.matched[i]!) + ' matched' : row.pixels + ' usable pixels' }}</summary>
        <p v-if="row.gap_reason">{{ row.gap_reason }}</p>
        <p v-if="row.cloud != null">Maximum tile cloud cover {{ row.cloud.toFixed(2) }}% · seasonal gap {{ row.days_apart }} days{{ row.fallback ? ' · Wider limits used' : '' }}</p>
        <p>{{ row.pixels }} / {{ total }} usable · before matching
          <span v-if="row.water_km2 != null"> · {{ area(row.water_km2) }} water</span>
          <span v-if="row.green_km2 != null"> · {{ area(row.green_km2) }} green</span>
          <span v-if="row.unclear_km2 != null"> · {{ area(row.unclear_km2) }} unclear · water / green {{ row.water_to_green?.toPrecision(3) ?? 'undefined' }}</span></p>
        <p v-if="exclusions(row)">Excluded cells on {{ row.day ?? row.screened_day }} · {{ exclusions(row) }}</p>
        <a v-for="scene in row.scenes" :key="scene" class="block text-sky-200 underline" target="_blank" rel="noopener noreferrer"
          :href="'https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/' + encodeURIComponent(scene)">{{ scene }}</a>
        <details v-if="row.rejected.length"><summary class="cursor-pointer">{{ row.rejected.length }} other candidates</summary>
          <p v-for="(r,j) in row.rejected" :key="j">{{ r.day }} · {{ r.reason }} · {{ r.pixels ?? 'unscreened' }} · {{ r.scenes.join(', ') }}</p>
        </details>
      </details>
    </details>
    <button class="edit-area mt-2" @click="emit('edit')">Edit area</button>
  </WaterPanel>
</template>

<style scoped>
.observation svg.plot { width: 100%; height: auto; stroke: none; display: block; }
.quarters { position: absolute; inset: 0 0 0 8.046%; display: grid; grid-template-columns: repeat(4, 1fr); align-items: end; }
.quarters button { height: 44px; position: relative; border-bottom: 2px solid transparent; color: #bbc4ca; }
.quarters button::before { content: ''; position: absolute; inset: auto 0 100%; aspect-ratio: 80 / 136; }
.quarters button:hover { background: #ffffff10; }
.quarters button[aria-pressed=true] { color: #9bf5dd; border-color: currentColor; }
</style>
