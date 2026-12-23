const log = logger.withTag('preflight')

export type Analysis = 'water' | 'vegetation' | 'combined'
export interface Period {
  objective: 'minimum_annual_visible_water_area' | 'visible_water_area' | 'green_cover' | 'water_and_vegetation'
  first_year: number
  last_year: number
  endpoints_only: boolean
  quarters: number
}

export function periodLabel({ first_year, last_year, endpoints_only }: Period) {
  if (first_year === last_year) return String(first_year)
  return first_year + (endpoints_only ? ' vs ' : '–') + last_year
}

export type Scope = { analysis: Analysis, type: 'scope_checked', metric: string } & (
  | { observation: string, first_year?: never, last_year?: never, quarters?: never }
  | ({ observation?: never } & Period)
)

export interface MapTarget {
  type: 'location_resolved'
  name: string
  latitude: number
  longitude: number
  attribution?: string
  cached?: boolean
}

export interface Region {
  type: 'region_suggested'
  latitude: number
  longitude: number
  side_meters: number
  bounds: { south: number, north: number, west: number, east: number }
  source: 'nominatim' | 'fallback'
  requires_resize: boolean
  max_side_km: number | null
  attribution?: string
  cached?: boolean
}

type PreflightEvent = Scope | MapTarget | Region
  | { type: 'unsupported', message: string }
  | { type: 'preview_complete', message: string }

class InvalidPreview extends Error {}

function parseEvent(data: string): PreflightEvent {
  const event = JSON.parse(data)
  switch (event?.type) {
    case 'scope_checked':
      if (!['water', 'vegetation', 'combined'].includes(event.analysis)) break
      if (typeof event.metric !== 'string' || !event.metric.trim()) break
      if (event.observation === 'recent' || /^\d{4}-\d{2}-\d{2}$/.test(event.observation)) return event
      if (event.observation === undefined && Number.isInteger(event.first_year) && Number.isInteger(event.last_year)
        && event.first_year <= event.last_year
        && typeof event.endpoints_only === 'boolean'
        && event.quarters === (event.endpoints_only ? 8 : 4 * (event.last_year - event.first_year + 1))) return event
      break
    case 'location_resolved':
      if (typeof event.name === 'string' && event.name.trim()
        && Number.isFinite(event.latitude) && Math.abs(event.latitude) <= 90
        && Number.isFinite(event.longitude) && Math.abs(event.longitude) <= 180
        && (event.cached === undefined || typeof event.cached === 'boolean')
        && (event.attribution === undefined || typeof event.attribution === 'string')) return event
      break
    case 'region_suggested': {
      const b = event.bounds
      if (b && [b.south, b.north, b.west, b.east, event.latitude, event.longitude, event.side_meters].every(Number.isFinite)
        && -90 <= b.south && b.south < event.latitude && event.latitude < b.north && b.north <= 90
        && -180 <= b.west && b.west < event.longitude && event.longitude < b.east && b.east <= 180
        && event.side_meters > 0 && typeof event.requires_resize === 'boolean'
        && (event.max_side_km === null || (Number.isInteger(event.max_side_km) && event.max_side_km > 0))
        && ['nominatim', 'fallback'].includes(event.source)
        && (event.cached === undefined || typeof event.cached === 'boolean')
        && (event.attribution === undefined || typeof event.attribution === 'string')) return event
      break
    }
    case 'unsupported':
    case 'preview_complete':
      if (typeof event.message === 'string' && event.message.trim()) return event
  }
  throw new InvalidPreview('Invalid event payload')
}

export async function* readEvents<T>(body: ReadableStream<BufferSource>, parse: (data: string) => T): AsyncGenerator<T> {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) return
      const frames = (pending + value).split(/\r?\n\r?\n/)
      pending = frames.pop()!
      for (const frame of frames) {
        const data = frame.split(/\r?\n/)
          .filter(line => line.startsWith('data:'))
          .map(line => line.slice(5))
          .join('\n')
        if (data) yield parse(data)
      }
    }
  } finally {
    await reader.cancel()
  }
}

export function usePreflight() {
  const { apiBase } = useRuntimeConfig().public
  const submitted = ref('')
  const scope = ref<Scope>()
  const target = ref<MapTarget>()
  const region = ref<Region>()
  const message = ref('')
  const pending = ref(false)
  let active: AbortController | undefined

  function reset() {
    if (active) {
      active.abort()
      log.info('Request cancelled')
    }
    active = undefined
    pending.value = false
    submitted.value = ''
    scope.value = undefined
    target.value = undefined
    region.value = undefined
    message.value = ''
  }
  onBeforeUnmount(reset)

  async function investigate(question: string) {
    reset()
    submitted.value = question
    pending.value = true
    const controller = new AbortController()
    active = controller
    const { signal } = controller
    log.info('Request started')
    const timeout = setTimeout(() => {
      if (signal.aborted) return
      region.value = undefined
      controller.abort()
      log.warn('Request timed out after 55 seconds')
      message.value = 'The preview timed out. Please try again.'
      pending.value = false
      active = undefined
    }, 55_000)
    try {
      const response = await fetch(`${apiBase.replace(/\/$/, '')}/api/v1/investigations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify({ question, include_region: true }),
        signal,
      })
      if (signal.aborted) return
      if (!response.ok) {
        const status = response.status
        if (status >= 500) log.error('Server error', { status })
        else log.warn('Request rejected', { status })
        const error = await response.json().catch(() => null)
        if (signal.aborted) return
        if (error?.type === 'unsupported' && typeof error.message === 'string') {
          message.value = error.message
          return
        }
        message.value = status === 422
          ? 'Please enter a question of 1–500 characters.'
          : 'EarthWatch could not start the preview. Please try again.'
        return
      }
      if (!response.body || !/^text\/event-stream(?:;|$)/i.test(response.headers.get('content-type') ?? ''))
        throw new InvalidPreview('Expected an SSE response')
      for await (const event of readEvents(response.body, parseEvent)) {
        if (signal.aborted) return
        log.info('Event received', { type: event.type })
        switch (event.type) {
          case 'scope_checked':
            scope.value = event
            break
          case 'location_resolved':
            target.value = event
            break
          case 'region_suggested':
            region.value = event
            break
          case 'unsupported':
            region.value = undefined
            message.value = event.message
            return
          case 'preview_complete':
            message.value = event.message
            return
        }
      }
      if (signal.aborted) return
      region.value = undefined
      log.warn('Stream ended without a terminal event')
      message.value = 'The preview ended early. Please try again.'
    } catch (error) {
      if (signal.aborted) return
      region.value = undefined
      // Browser exceptions can include response fragments or the request URL.
      if (error instanceof InvalidPreview || error instanceof SyntaxError) {
        log.error(error instanceof InvalidPreview ? error.message : 'Invalid event JSON')
        message.value = 'EarthWatch received an invalid preview. Please try again.'
      } else {
        log.error('Preview connection failed', { stage: scope.value ? 'after scope' : 'before scope' })
        message.value = 'Could not load the preview. Check your connection and try again.'
      }
    } finally {
      clearTimeout(timeout)
      if (!signal.aborted) {
        pending.value = false
        active = undefined
      }
    }
  }

  return { submitted, scope, target, region, message, pending, investigate, reset }
}
