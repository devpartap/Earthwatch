<script setup lang="ts">
usePageSeo('/')
if (import.meta.prerender) prerenderRoutes(['/robots.txt', '/sitemap.xml'])
const example = useRoute().query.example
const question = ref(typeof example === 'string' ? example : '')
const preview = usePreflight()
const { submitted, scope, target, region, message, pending, reset: resetPreview } = preview
function investigate(text: string) { library.start(text) }
const chat = createChat(submitted, computed(() => scope.value?.observation), investigate)
const library = useLibrary(preview, chat)
const { hasHistory, notice, restoring } = library
provide(libraryKey, library)
provide(chatKey, chat)
provide('scope', scope)
const { busy, follow } = chat
function reset() {
  library.close()
  chat.clear()
  question.value = ''
  resetPreview()
}
const tooLong = computed(() => Array.from(question.value.trim()).length > 500)
const reply = computed(() => {
  const credit = target.value?.attribution
  return credit && message.value.endsWith(credit)
    ? message.value.slice(0, -credit.length).trimEnd()
    : message.value
})
const mapStatus = ref('')
const loading = ref(true)
const examples = [
  'How much open water is in Dal Lake?',
  'How green was Delhi in 2024?',
  'Compare water and vegetation in Dal Lake',
]
const index = ref(0)
const focused = ref(false)
let timer: ReturnType<typeof setInterval>

function ready() {
  loading.value = false
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
    timer = setInterval(() => {
      if (!focused.value && !question.value && !submitted.value)
        index.value = (index.value + 1) % examples.length
    }, 5500)
  }
}
onUnmounted(() => clearInterval(timer))

// A panel action can remove the focused button and return focus to the document.
function leave(event: KeyboardEvent) {
  if (event.key === 'Escape' && submitted.value) reset()
}
onMounted(() => window.addEventListener('keydown', leave))
onBeforeUnmount(() => window.removeEventListener('keydown', leave))

function submit() {
  const text = question.value.trim()
  if (restoring.value || !text || tooLong.value || busy.value) return
  if (follow.value) follow.value(text)
  else investigate(text)
  question.value = ''
}
</script>

<template>
  <main class="relative overflow-clip isolate" :class="{ active: target, submitted, 'awaiting-region': pending && target && !region }">
    <StarField class="absolute opacity-[.38]" />
    <EarthGlobe :submitted="!!submitted" :target="target" :region="region" @ready="ready" @map-status="mapStatus = $event" />
    <header class="absolute">
      <button class="btn btn-ghost brand" aria-label="EarthWatch home" @click="reset">EarthWatch</button>
    </header>
    <button v-if="hasHistory" class="history-link absolute cursor-pointer rounded-full p-2 hover:bg-white/15"
      aria-label="History" title="History" @click="navigateTo('/history')">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M3 11a9 9 0 1 1 2.6 7.4M3 5v6h6M12 7v5l3 2" />
      </svg>
    </button>
    <p v-if="notice" role="alert" class="absolute top-20 left-1/2 -translate-x-1/2 rounded-xl bg-black/90 px-3 py-2 text-sm text-amber-200">{{ notice }}</p>
    <h1 class="hero-title absolute">Explore Earth<br>by satellite.</h1>
    <section class="composer absolute">
      <div class="preview-stack absolute bottom-full w-full mb-3 flex flex-col gap-2 max-h-[75dvh]">
        <div v-if="submitted" class="conversation text-sm" role="log" aria-label="Preview">
          <p class="text-neutral mb-2">{{ submitted }}</p>
          <p v-if="scope?.observation">{{ scope.metric }} · {{ scope.observation === 'recent' ? 'Last three months' : scope.observation }}</p>
          <p v-else-if="scope?.first_year != null">Proposed analysis · {{ scope.metric }} · {{ periodLabel(scope) }} ({{ scope.quarters }} quarters)</p>
          <template v-if="target">
            <p class="font-semibold">{{ target.name }} <span v-if="target.cached" class="font-normal">· Cached coordinates</span></p>
            <p v-if="target.attribution" class="text-xs text-neutral">{{ target.attribution }}</p>
            <p v-if="mapStatus" class="text-xs">{{ mapStatus }}</p>
          </template>
          <p v-if="reply" class="leading-relaxed">{{ reply }}</p>
          <p v-else-if="pending && target && !region && !mapStatus" class="text-sky-200">Finding the area to analyze…</p>
          <p v-else-if="pending && !target" class="motion-safe:animate-pulse">Checking location and satellite coverage…</p>
        </div>
      </div>
      <form class="input flex w-full items-center" @submit.prevent="submit">
        <svg class="shrink-0" width="25" height="25" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.35" aria-hidden="true">
          <path d="M10 3Q11 12 19 13Q11 14 10 23Q9 14 1 13Q9 12 10 3Z" />
          <path d="M19 1Q19.5 5 23 5.5Q19.5 6 19 10Q18.5 6 15 5.5Q18.5 5 19 1Z" />
        </svg>
        <div class="relative flex-1 min-w-0">
          <span v-if="!question" :key="index" class="example absolute inset-0 truncate pointer-events-none" aria-hidden="true">{{ follow ? 'Ask a follow-up…' : focused || submitted ? 'Ask EarthWatch…' : examples[index] }}</span>
          <input v-model="question" :aria-invalid="tooLong" type="text" class="w-full" aria-label="Ask EarthWatch" autocomplete="off" @focus="focused = true" @blur="focused = false">
        </div>
        <button :disabled="busy" class="btn btn-circle btn-primary" aria-label="Enter chat">
          <svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M12 20V4m-7 7 7-7 7 7"/>
          </svg>
        </button>
      </form>
      <p v-if="tooLong" role="alert" class="absolute w-full text-center text-sm mt-1">Please shorten your question to 500 characters.</p>
    </section>
    <nav v-if="!submitted && !tooLong" aria-label="About EarthWatch"
      class="absolute inset-x-0 bottom-0 flex h-[0%] min-h-9 items-center justify-center gap-5 text-sm font-medium text-neutral">
      <NuxtLink to="/how-to-use" class="py-2 hover:text-primary underline">How to use</NuxtLink>
      <NuxtLink to="/behind-earthwatch" class="py-2 hover:text-primary underline">Behind EarthWatch</NuxtLink>
    </nav>
    <Transition name="fade">
      <div v-if="loading || restoring" class="boot fixed inset-0 grid place-content-center justify-items-center gap-6" role="status">
        <div class="boot-earth" aria-hidden="true" />
        <span class="brand">EarthWatch</span>
        <span class="font-mono uppercase text-xs tracking-widest motion-safe:animate-pulse">Loading Earth</span>
      </div>
    </Transition>
  </main>
</template>

<style scoped>
.history-link { right: var(--edge); top: 5%; }
.active .history-link { left: calc(var(--edge) + max(205px, 17vw)); right: auto; top: calc(5.5% - 9px); filter: drop-shadow(0 1px 4px black); }
@media (max-width: 700px) {
  .history-link { top: 3%; }
  .active .history-link { top: calc(4% - 8px); }
}
@media (max-width: 550px) {
  .active .history-link { left: 10px; top: 72px; }
}
</style>
