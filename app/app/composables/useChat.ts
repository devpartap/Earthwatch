import type { InjectionKey } from 'vue'
import type { Observation } from './useObservation'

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
      `${result.selection.day} · ${result.water_km2} km² candidate water in the selected square · ${result.missing_km2} km² excluded · ${result.scene_id}`,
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
  choose: (key: 'rgb' | 'mask' | 'ndwi') => void, rerun: (date: string) => void) {
  const chat = inject(chatKey)!
  const { apiBase } = useRuntimeConfig().public
  const controller = new AbortController()
  const thinking = ref(false)
  const { turns, archive } = chat
  const selectionReason = computed(() => {
    const data = result.value
    if (!data) return ''
    const search = data.search
    const cloud = data.cloud_percent == null ? '' : ` Tile cloud cover was ${data.cloud_percent}%.`
    return (search
      ? `From ${search.start} to ${search.end}, I checked ${search.checked} of ${search.candidates} covering scenes, starting with the least cloudy. I picked the clearest square among those checked.`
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
        area: `On ${data.selection.day}, I found ${data.water_km2} km² of candidate open water in the selected square. Nearby water bodies can count too.`,
        coverage: `${data.usable_km2} km² had usable data. I excluded ${data.missing_km2} km² because clouds, shadows, snow or invalid readings can hide water. Excluded pixels are unknown.`,
        method: 'NDWI compares green and near-infrared reflectance. I count usable pixels with NDWI above zero as candidate water. Vegetation can hide water.',
        source: `Sentinel-2 L2A · ${data.acquired} · ${data.scene_id}. Open Technical details for the source.`,
        selection: selectionReason.value,
        limits: 'This square can include nearby water and miss parts of the named feature. A single view cannot establish a trend, depth, volume, drought or cause.',
        rgb: 'True colour shows visible light. Clouds and shadows can appear here.',
        mask: 'The water mask shows candidate water in blue, other usable pixels in cream and excluded pixels in grey.',
        ndwi: 'The NDWI view shows higher values in blue. Grey pixels are excluded.',
      }
      if (action === 'mask' || action === 'rgb' || action === 'ndwi') choose(action)
      turns.value.push(answers[action] ?? 'I can explain this observation, switch layers or measure one other date. Comparisons aren’t available yet.')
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
