import type { Square } from '../utils/square'

export type Layer = 'rgb' | 'ndwi' | 'mask'
export interface Observation {
  selection: Omit<Square, 'bounds'> & { day: string }
  bbox: [number, number, number, number]
  grid: {
    epsg: number
    transform: [number, number, number, number, number, number]
    shape: [number, number]
  }
  acquired: string
  search: { start: string, end: string, candidates: number, checked: number } | null
  cloud_percent: number | null
  scene_id: string
  source: string
  attribution: string
  method: string
  threshold: number
  scl_classes: number[]
  coverage: number
  water_km2: number
  usable_km2: number
  missing_km2: number
  water_pixels: number
  usable_pixels: number
  square_pixels: number
  preview_stride: number
  images: Record<Layer, string>
}

export function useObservation(square: Square) {
  const { apiBase } = useRuntimeConfig().public
  const day = ref('')
  const result = shallowRef<Observation>()
  const pending = ref(false)
  const error = ref('')
  const nearby = ref<string[]>([])
  let active: AbortController | undefined

  function clear() {
    active?.abort()
    active = undefined
    pending.value = false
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
    pending.value = true
    const { latitude, longitude, side_meters } = square
    const request = { latitude, longitude, side_meters, ...(day.value ? { day: day.value } : {}) }
    const timeout = setTimeout(() => {
      if (active !== controller) return
      clear()
      error.value = 'The imagery request timed out. Retry or choose a smaller area.'
    }, 200_000)
    try {
      const response = await fetch(`${apiBase.replace(/\/$/, '')}/api/v1/observations`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(request), signal: controller.signal,
      })
      const data = await response.json()
      if (controller.signal.aborted) return
      if (!response.ok) {
        const message = typeof data?.message === 'string' ? data.message : 'Check the date and square and try again.'
        const [reason = message, suggestions] = message.split(' Nearby acquisitions are ')
        nearby.value = suggestions?.match(/\d{4}-\d{2}-\d{2}/g) ?? []
        error.value = nearby.value.length ? reason : message
        return
      }
      if (Object.entries(request).some(([key, value]) => data?.selection?.[key] !== value)
        || !/^\d{4}-\d{2}-\d{2}$/.test(data.selection.day)
        || (!request.day && !(data.search?.start <= data.selection.day && data.selection.day <= data.search?.end))
        || !data.acquired?.startsWith(data.selection.day) || !Number.isFinite(data.water_km2)
        || !Number.isFinite(data.coverage) || !Number.isFinite(data.missing_km2)
        || !['mask', 'ndwi', 'rgb'].every(key => data.images?.[key]?.startsWith('data:image/png;base64,'))) {
        error.value = 'The response could not be matched to this observation. Please retry.'
        return
      }
      result.value = data
    } catch {
      if (!controller.signal.aborted) error.value = 'Observation unavailable. Check your connection and retry.'
    } finally {
      clearTimeout(timeout)
      if (active === controller) {
        active = undefined
        pending.value = false
      }
    }
  }
  return { day, result, pending, error, nearby, measure }
}
