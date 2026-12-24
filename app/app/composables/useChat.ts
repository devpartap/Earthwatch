import type { InjectionKey } from 'vue'
import type { Layer, Observation } from './useObservation'

function sceneIds(data: Observation) {
  return data.sources?.map(tile => tile.scene_id).join(', ') ?? data.scene_id
}

function reading(data: Observation) {
  const parts = []
  if (data.water_km2 != null) parts.push(data.water_km2 + ' km² candidate water')
  if (data.green_km2 != null) parts.push(data.green_km2 + ' km² candidate green cover')
  if (data.unclear_km2 != null) parts.push(data.unclear_km2 + ' km² unclear',
    'water / green ' + (data.water_to_green?.toPrecision(3) ?? 'undefined without green cover'))
  return parts.join(' · ')
}

export function createChat(submitted: Ref<string>, observation: ComputedRef<string | undefined>, investigate: (text: string) => void) {
  const follow = shallowRef<(text: string) => void>()
  const busy = ref(false)
  const archive = ref<string[]>([])
  const turns = ref<string[]>([])
  const requested = ref<string>()
  const currentQuestion = ref('')
  watch([submitted, observation], () => {
    requested.value = observation.value
    currentQuestion.value = submitted.value
  })

  function remember(result?: Observation) {
    if (!result) return
    archive.value.push(currentQuestion.value,
      `${result.selection.day} · ${reading(result)} in the selected square · ${result.missing_km2} km² excluded · ${sceneIds(result)}`,
      ...turns.value)
    turns.value = []
  }

  function clear() {
    requested.value = observation.value
    currentQuestion.value = submitted.value
    archive.value = []
    turns.value = []
  }

  return { follow, busy, requested, currentQuestion, investigate, turns, archive, remember, clear }
}

export const chatKey: InjectionKey<ReturnType<typeof createChat>> = Symbol('chat')

export function useFollowUp(place: string, result: Ref<Observation | undefined>,
  choose: (key: Layer) => void, rerun: (date: string, add?: 'ndvi' | 'ndwi' | 'combined') => void) {
  const chat = inject(chatKey)!
  const { apiBase } = useRuntimeConfig().public
  const controller = new AbortController()
  const thinking = ref(false)
  const { turns, archive } = chat
  const selectionReason = computed(() => {
    const data = result.value
    if (!data) return ''
    const search = data.search
    const cloud = data.sources && data.sources.length > 1
      ? ` I combined ${data.sources.length} tiles from the same pass and counted each pixel once.`
      : data.cloud_percent == null ? '' : ` Tile cloud cover was ${data.cloud_percent}%.`
    return (search
      ? `From ${search.start} to ${search.end}, I checked ${search.checked} of ${search.candidates} satellite passes, starting with the least cloudy. I picked the clearest square among those checked.`
      : 'I used the requested UTC date.') + cloud
  })

  async function ask(question: string) {
    const data = result.value
    if (!data || thinking.value) return
    const history = [...archive.value.slice(-6), chat.currentQuestion.value, ...turns.value.slice(-6)]
      .slice(-6).map(text => text.slice(0, 500))
    turns.value.push(question)
    thinking.value = true
    try {
      const response = await fetch(apiBase.replace(/\/$/, '') + '/api/v1/follow-ups', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, place, acquired: data.acquired, history }),
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(35000)]),
      })
      const reply = await response.json()
      if (controller.signal.aborted || data !== result.value) return
      if (!response.ok) {
        turns.value.push(reply.message || 'I couldn’t check that question. Please try again.')
        return
      }
      const action = reply.action
      if (action === 'ndvi' || action === 'ndwi' || action === 'combined') {
        const missing = action === 'combined'
          ? data.water_km2 == null || data.green_km2 == null
          : !data.images[action]
        if (missing) {
          turns.value.pop()
          chat.remember(data)
          chat.currentQuestion.value = question
          rerun(data.selection.day, action)
          return
        }
        if (action !== 'combined') choose(action)
        const amount = action === 'ndvi' ? data.green_km2 + ' km² candidate green cover'
          : action === 'ndwi' ? data.water_km2 + ' km² candidate water' : reading(data)
        turns.value.push(`On ${data.selection.day}, I found ${amount} in the selected square. ${data.missing_km2} km² excluded.`)
        return
      }
      if (action === 'new_place' || action === 'recent'
          || (action === 'date' && /^\d{4}-\d{2}-\d{2}$/.test(reply.day))) {
        turns.value.pop()
        chat.remember(data)
        if (action === 'new_place') {
          chat.investigate(question)
        } else {
          chat.currentQuestion.value = question
          rerun(action === 'date' ? reply.day : '')
        }
        return
      }
      const answers: Record<string, string> = {
        area: `On ${data.selection.day}, I found ${reading(data)} in the selected square. Nearby features can count too.`,
        coverage: `${data.usable_km2} km² had usable data. I excluded ${data.missing_km2} km² because clouds, shadows, snow or invalid readings can obscure the surface. Excluded pixels are unknown.`,
        method: [
          data.images.ndwi && 'NDWI above zero indicates candidate water.',
          data.images.ndvi && `NDVI above ${data.green_threshold} indicates candidate green cover. This cutoff is provisional.`,
          data.unclear_km2 != null && 'Pixels meeting both rules are counted separately as unclear.',
        ].filter(Boolean).join(' '),
        source: `Sentinel-2 L2A · ${data.acquired} · ${sceneIds(data)}. See Info for source links.`,
        selection: selectionReason.value,
        limits: 'This square can include nearby features and miss parts of the named feature. A single view cannot establish a trend, depth, volume, drought or cause.',
        rgb: 'True colour shows visible light. Clouds and shadows can appear here.',
        mask: [
          data.images.ndwi && 'Blue indicates candidate water.',
          data.images.ndvi && 'Green indicates candidate vegetation.',
          data.unclear_km2 != null && 'Orange indicates conflicting detections.',
          'Cream marks other usable pixels and grey marks excluded pixels.',
        ].filter(Boolean).join(' '),
        ndmi: 'NDMI is shown only for provisional green cells on the B11 grid.',
        mndwi: 'Compare MNDWI with paired NDWI on the same usable cells.',
        ndwi20: 'NDWI uses green and near-infrared reflectance on the B11 grid here.',
        ndbi: 'High NDBI may indicate built surfaces or bare soil. Check BSI and true colour.',
        bsi: 'Higher BSI suggests exposed soil. Neither index proves urban growth.',
      }
      const experimental = ['ndbi', 'bsi', 'ndmi', 'mndwi', 'ndwi20'].includes(action)
      if (experimental || ['mask', 'rgb'].includes(action)) {
        if (!data.images[action as Layer]) {
          turns.value.push(experimental
            ? 'Edit the area and enable experimental B11 layers before confirming.'
            : 'This layer is unavailable for the selected date.')
          return
        }
        choose(action)
      }
      turns.value.push(answers[action] ?? 'I can explain this observation, switch layers or measure one other date. Start a new investigation for quarterly comparisons.')
    } catch {
      if (!controller.signal.aborted) turns.value.push('I couldn’t reach EarthWatch. Please retry.')
    } finally {
      thinking.value = false
    }
  }
  onBeforeUnmount(() => {
    controller.abort()
    chat.follow.value = undefined
    chat.busy.value = false
    turns.value = []
  })
  return { chat, ask, thinking, turns, archive, selectionReason }
}
