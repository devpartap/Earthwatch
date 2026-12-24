import type { Square } from '../utils/square'

import type { Analysis } from './usePreflight'

export type Layer = 'ndmi' | 'ndwi20' | 'mndwi' | 'ndbi' | 'bsi' | 'ndvi' | 'rgb' | 'ndwi' | 'mask'
export interface Observation {
  selection: Omit<Square, 'bounds'> & { day: string, analysis?: Analysis, land_indices?: boolean }
  bbox: [number, number, number, number]
  grid: {
    epsg: number
    transform: [number, number, number, number, number, number]
    shape: [number, number]
  }
  acquired: string
  search: { start: string, end: string, candidates: number, checked: number } | null
  cloud_percent: number | null
  sources?: { scene_id: string, acquired: string, source: string, cloud_percent: number | null }[]
  scene_id: string
  source: string
  attribution: string
  method: string
  threshold: number
  scl_classes: number[]
  coverage: number
  water_share: number | null
  green_share: number | null
  water_km2?: number
  green_km2?: number
  green_threshold?: number
  unclear_km2?: number
  water_to_green?: number | null
  usable_km2: number
  missing_km2: number
  water_pixels?: number
  usable_pixels: number
  square_pixels: number
  downloaded_bytes: number
  land?: { resolution_m: number, paired: number, different: number, vegetated: number, threshold: number, usable_cells: number, positive_ndbi: number, both_positive: number }
  preview_stride: number
  images: Record<'rgb' | 'mask', string> & Partial<Record<Layer, string>>
}

export const observationStages = {
  metadata: 'Downloading metadata',
  processing_metadata: 'Processing metadata',
  downloading: 'Downloading imagery',
  measuring: 'Measuring cover',
  previews: 'Preparing map layers',
}

type ObservationFrame =
  | { type: 'started', resolution: number }
  | { type: keyof typeof observationStages, downloaded_bytes: number, imagery_bytes?: number, imagery_total_bytes?: number | null }
  | { type: 'complete', data: Observation }
  | { type: 'error', data: { message: string } }

export function useObservation(square: Square, initialAnalysis: Analysis, landIndices: boolean) {
  const { apiBase } = useRuntimeConfig().public
  const day = ref('')
  const result = shallowRef<Observation>()
  const mode = ref(initialAnalysis)
  const phase = ref('')
  const pending = computed(() => !!phase.value)
  const resolution = ref<number>()
  const downloaded = ref<number>()
  const imagery = shallowRef<{ ready: number, total: number }>()
  const error = ref('')
  const nearby = ref<string[]>([])
  let active: AbortController | undefined

  function clear() {
    active?.abort()
    active = undefined
    phase.value = ''
    resolution.value = undefined
    downloaded.value = undefined
    imagery.value = undefined
    result.value = undefined
    error.value = ''
    nearby.value = []
  }
  watch(day, () => {
    error.value = ''
    nearby.value = []
  })
  onBeforeUnmount(clear)

  async function measure() {
    clear()
    const controller = new AbortController()
    active = controller
    phase.value = 'Searching the satellite archive…'
    const analysis = mode.value
    const { latitude, longitude, side_meters } = square
    const request = { analysis, ...(landIndices && { land_indices: true }), latitude, longitude, side_meters, ...(day.value ? { day: day.value } : {}) }
    try {
      const response = await fetch(`${apiBase.replace(/\/$/, '')}/api/v1/observations`, {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify(request), signal: controller.signal,
      })
      let data: Observation | undefined
      let message = ''
      if (response.body && response.headers.get('content-type')?.includes('text/event-stream')) {
        for await (const frame of readEvents(response.body, (text): ObservationFrame => JSON.parse(text))) {
          if (controller.signal.aborted) return
          if (frame.type === 'started') {
            resolution.value = frame.resolution
            continue
          }
          if (frame.type === 'complete') {
            data = frame.data
            break
          }
          if (frame.type === 'error') {
            message = frame.data.message
            break
          }
          phase.value = observationStages[frame.type] ?? phase.value
          downloaded.value = frame.downloaded_bytes
          imagery.value = frame.type === 'downloading' && frame.imagery_total_bytes && frame.imagery_bytes != null
            ? { ready: frame.imagery_bytes, total: frame.imagery_total_bytes }
            : undefined
        }
        if (!data && !message) throw Error('Incomplete observation')
      } else {
        const body = await response.json()
        if (response.ok) data = body
        else message = typeof body?.message === 'string' ? body.message : 'Check the date and square and try again.'
      }
      if (controller.signal.aborted) return
      if (!data) {
        const [reason = message, suggestions] = message.split(' Nearby acquisitions are ')
        nearby.value = suggestions?.match(/\d{4}-\d{2}-\d{2}/g) ?? []
        error.value = nearby.value.length ? reason : message
        return
      }
      if (Object.entries(request).some(([key, value]) => data?.selection?.[key as keyof Observation['selection']] !== value)
        || !/^\d{4}-\d{2}-\d{2}$/.test(data.selection.day)
        || (!request.day && !(data.search?.start <= data.selection.day && data.selection.day <= data.search?.end))
        || !data.acquired?.startsWith(data.selection.day)
        || (analysis !== 'vegetation' && !Number.isFinite(data.water_km2))
        || (analysis !== 'water' && !Number.isFinite(data.green_km2))
        || (analysis === 'combined' && (!Number.isFinite(data.unclear_km2)
          || !(data.water_to_green === null || Number.isFinite(data.water_to_green))))
        || !Number.isFinite(data.coverage) || !Number.isFinite(data.missing_km2)
        || (landIndices && !data.land)
        || ![...(landIndices ? ['ndbi', 'bsi', 'ndmi', 'ndwi20', 'mndwi'] : []), 'mask', 'rgb', ...(analysis !== 'water' ? ['ndvi'] : []), ...(analysis !== 'vegetation' ? ['ndwi'] : [])].every(key => data.images?.[key as Layer]?.startsWith('data:image/jpeg;base64,'))) {
        error.value = 'The response could not be matched to this observation. Please retry.'
        return
      }
      resolution.value = data.grid.transform[0]
      result.value = data
    } catch {
      if (!controller.signal.aborted) error.value = 'Observation unavailable. Check your connection and retry.'
    } finally {
      if (active === controller) {
        active = undefined
        phase.value = ''
      }
    }
  }
  return { mode, day, result, pending, phase, resolution, downloaded, imagery, error, nearby, measure }
}
