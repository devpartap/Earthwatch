<script setup lang="ts">
import type { Square } from '../utils/square'

const props = defineProps<{ square: Square, years: { first_year: number, last_year: number }, name: string, dimensions: string }>()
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
const highlight = computed(() => charts.value.find(chart => chart.quarter === result.value?.largest_change_quarter))
const area = (value: number) => value.toLocaleString('en', { maximumFractionDigits: 6 }) + ' km²'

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
  <section class="region-panel conversation history text-sm">
    <div class="flex justify-between items-center gap-2">
      <strong>{{ name }} · {{ years.first_year }}–{{ years.last_year }}</strong>
      <button class="underline shrink-0" @click="emit('edit')">Edit area</button>
    </div>
    <div class="ml-auto my-3 w-fit max-w-[92%] rounded-2xl rounded-br-sm bg-white/10 px-3 py-2">{{ currentQuestion }}</div>
    <div class="text-xs text-teal-200 mb-2 font-semibold">EarthWatch</div>
    <div v-if="!result" class="flex justify-between items-center my-2 gap-2" role="status">
      <span>{{ message || 'Checking Sentinel-2' }} · {{ rows.length }}/{{ 4 * (years.last_year - years.first_year + 1) }} quarters</span>
      <button v-if="retryable" class="btn btn-sm rounded-full" @click="running ? controller?.abort() : run()">{{ running ? 'Cancel' : resume ? 'Resume' : 'Retry' }}</button>
    </div>
    <template v-else>
      <div class="answer" role="status">
        <p v-if="result.minima.length">
          <strong class="text-teal-200">{{ result.minima.join(' and ') }}</strong>
          {{ result.minima.length > 1 ? 'tied for' : 'had' }} the lowest average visible water area in your selected square,
          at <strong>{{ area(result.means[result.minima[0]!]!) }}</strong> across four quarterly samples.
        </p>
        <p v-else-if="!result.quarters.length">No quarter had usable observations across all requested years.</p>
        <p v-else-if="!Object.keys(result.means).length">I can’t compare water areas reliably. Less than 80% of the square was usable across the matched samples.</p>
        <p v-else-if="result.quarters.length < 4">I could only compare {{ result.quarters.map(q => 'Q' + q).join(', ') }}. Missing observations prevent an annual ranking.</p>
        <p v-else>I measured four quarters in {{ years.first_year }}. I need another year to compare annual averages.</p>
        <p v-if="highlight?.change" class="text-sm">
          The biggest difference between {{ years.first_year }} and {{ years.last_year }} was in
          {{ highlight.label }} (Q{{ highlight.quarter }}), when the mapped area was
          {{ area(Math.abs(highlight.change)) }} {{ highlight.change > 0 ? 'larger' : 'smaller' }} in {{ years.last_year }}.
        </p>
        <div v-for="(mean, year) in result.means" :key="year" class="flex justify-between border-t border-white/10 mt-2 pt-2 text-xs tabular-nums">
          <span>{{ year }} · {{ result.quarters.length === 4 ? 'Annual' : 'Matched quarters' }} average</span>
          <strong>{{ area(mean) }}</strong>
        </div>
      </div>
      <p class="my-3 text-xs leading-relaxed text-white/75">
        These provisional NDWI estimates can include nearby water or miss parts of the named feature. They can’t establish drought or water volume.
      </p>
      <template v-if="Object.keys(result.means).length">
        <h3 class="font-semibold">Water by quarter</h3>
        <p class="text-xs text-white/70">One satellite observation per quarter, compared over the same usable pixels.</p>
        <figure v-for="chart in charts" :key="chart.quarter" class="my-3 rounded-2xl bg-white/5 p-3">
          <figcaption class="font-semibold mb-2">Q{{ chart.quarter }} · {{ chart.label }}</figcaption>
          <template v-if="result.quarters.includes(chart.quarter)">
            <div v-for="sample in chart.samples" :key="sample.year" class="flex items-center gap-3 text-xs tabular-nums py-1">
              {{ sample.year }}
              <div class="flex-1 bg-white/10 rounded-full">
                <div class="h-2 bg-teal-300 rounded-full" :style="{ width: (sample.area ?? 0) / peak * 100 + '%' }" />
              </div>
              {{ area(sample.area!) }}
            </div>
            <p v-if="chart.change === 0" class="text-teal-200 mt-2 text-xs">The mapped area was the same in {{ years.first_year }} and {{ years.last_year }}.</p>
            <p v-else-if="chart.change != null" class="text-teal-200 mt-2 text-xs">
              {{ area(Math.abs(chart.change)) + (chart.change > 0 ? ' more water' : ' less water') }}
              in {{ years.last_year }} than in {{ years.first_year }}.
            </p>
          </template>
          <p v-else class="text-xs">Excluded from all averages. No usable observation in {{ chart.samples.filter(s => !s.day).map(s => s.year).join(', ') }}.</p>
        </figure>
      </template>
    </template>
    <details :open="!result && !!message" class="mt-3">
      <summary class="cursor-pointer text-sky-200">Method, dates and satellite scenes</summary>
      <p class="text-xs mt-2">Selected square · {{ dimensions }}</p>
      <p v-if="result" class="text-xs">{{ result.common_pixels }} / {{ total }} shared pixels · {{ result.verified ? 'Model finding verified against Python' : 'Python comparison' }} {{ result.citations?.join(' · ') }}</p>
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
  </section>
</template>

<style scoped>
.history { max-height: 58dvh; overscroll-behavior: contain; }
.answer {
  background: linear-gradient(115deg, #123437, #141f27);
  border: 1px solid #7fffd526;
  border-radius: 16px;
  padding: 14px;
  line-height: 1.6;
}
@media (max-width: 799px) {
  .history { max-height: 43dvh; }
}
</style>
