import type { InjectionKey } from 'vue'
import type { Scope, MapTarget } from './usePreflight'
import { hasEntries, editEntry, readFields, writeFields } from '../utils/library'

export const libraryKey: InjectionKey<ReturnType<typeof useLibrary>> = Symbol('library')

export function useLibrary(preview: ReturnType<typeof usePreflight>, chat: ReturnType<typeof createChat>) {
  const hasHistory = ref(false)
  async function checkHistory() {
    hasHistory.value = await hasEntries().catch(() => false)
  }
  onMounted(() => {
    checkHistory()
    window.addEventListener('focus', checkHistory)
  })
  onBeforeUnmount(() => window.removeEventListener('focus', checkHistory))

  const notice = ref('')
  const restoring = ref(false)
  let id = ''
  let fields: Record<string, unknown> = {}
  let disposed = false
  const { submitted, scope, target, region, message } = preview
  const { currentQuestion, requested, turns, archive } = chat
  const conversation = { currentQuestion, requested, turns, archive }
  const location = { submitted, scope, target, region, message }

  function save(patch: Record<string, unknown>, create = false) {
    if (!id || disposed || restoring.value) return
    Object.assign(fields, patch)
    // Navigation state survives an immediate refresh while IndexedDB is committing.
    if ('layer' in patch || 'selected' in patch || 'pairLayer' in patch) {
      const { layer, selected, pairLayer } = fields
      window.history.replaceState({ ...window.history.state, investigationView: { layer, selected, pairLayer } }, '')
    }
    const question = fields.submitted as string
    const place = fields.target as MapTarget | undefined
    const metric = fields.scope as Scope | undefined
    const subtitle = metric ? [metric.metric, metric.first_year != null ? periodLabel(metric)
      : fields.requested === 'recent' ? 'Recent' : fields.requested].filter(Boolean).join(' · ') : ''
    const key = id
    writeFields({ id, question, title: place?.name || question, subtitle, updated: Date.now() }, patch, create)
      .then(() => { hasHistory.value = true })
      .catch(() => {
        if (id === key) notice.value = 'Couldn’t save changes. Check browser storage.'
      })
  }

  function bind(refs: Record<string, Ref>, area = false) {
    const key = id
    for (const [name, source] of Object.entries(refs)) {
      if (name in fields) source.value = fields[name]
      watch(source, value => {
        if (area || key === id) save({ [name]: value })
      })
    }
  }

  function close() {
    id = ''
    fields = {}
    notice.value = ''
    restoring.value = false
    window.history.replaceState({ ...window.history.state, investigation: null, investigationView: null }, '')
  }

  function begin() {
    close()
    id = Array.from(crypto.getRandomValues(new Uint32Array(4)), n => n.toString(16).padStart(8, '0')).join('')
    window.history.replaceState({ ...window.history.state, investigation: id }, '')
  }

  function editArea() {
    // Preserve the completed evidence under its original square.
    if (fields.annualResult || fields.observations) {
      begin()
      save({ submitted: submitted.value, scope: scope.value, region: region.value, target: target.value,
        message: message.value, currentQuestion: currentQuestion.value, requested: requested.value,
        archive: [...archive.value], turns: [...turns.value] }, true)
    } else save({ measuring: undefined, camera: undefined })
  }

  function start(question: string) {
    begin()
    chat.clear()
    save({ submitted: question }, true)
    preview.investigate(question)
  }

  watch([submitted, scope, target, region, message], () => {
    if (submitted.value) save({ submitted: submitted.value, scope: scope.value, target: target.value,
      region: region.value, message: message.value })
  })
  watch([currentQuestion, requested, turns, archive], () => {
    if (submitted.value) save({ currentQuestion: currentQuestion.value, requested: requested.value,
      turns: [...turns.value], archive: [...archive.value] })
  }, { deep: true })

  onBeforeUnmount(() => { disposed = true })
  onMounted(async () => {
    const key = window.history.state?.investigation
    if (!key) return
    id = key
    restoring.value = true
    try {
      const data = await readFields(key)
      if (disposed || id !== key) return
      fields = { ...data }
      for (const [name, value] of Object.entries(window.history.state.investigationView || {}))
        if (value !== undefined) fields[name] = value
      for (const [name, source] of Object.entries(location)) source.value = data[name]
      if (!region.value && !message.value) message.value = 'Search interrupted. Submit the question again to retry.'
      await nextTick()
      if (disposed || id !== key) return
      for (const [name, source] of Object.entries(conversation))
        if (name in data) source.value = data[name]
      await nextTick()
    } catch {
      if (id === key) {
        close()
        notice.value = 'This investigation is unavailable on this device.'
      }
    } finally {
      restoring.value = false
    }
  })

  async function thumbnail(src: string) {
    const key = id
    const img = new Image()
    img.src = src
    try {
      await img.decode()
      if (key !== id || disposed) return
      const canvas = document.createElement('canvas')
      canvas.width = canvas.height = 144
      canvas.getContext('2d')!.drawImage(img, 0, 0, 144, 144)
      await editEntry(key, { thumbnail: canvas.toDataURL('image/jpeg', .82) })
    } catch { /* The full report remains usable without a thumbnail. */ }
  }

  return { hasHistory, start, editArea, close, notice, restoring, bind, save, thumbnail,
    get: <T>(name: string) => fields[name] as T | undefined }
}
