<script setup lang="ts">
const composer = useTemplateRef<HTMLFormElement>('composer')
const question = ref('')
const submitted = ref('')
const loading = ref(true)
const examples = [
  'When was Dal Lake at its smallest?',
  'How has Bhatsa Reservoir changed?',
  'Show me Dal Lake after the monsoon',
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

function submit() {
  if (!question.value.trim()) return
  submitted.value = question.value.trim()
  question.value = ''
}
</script>

<template>
  <main class="relative overflow-clip isolate" :class="{ active: submitted }" @keydown.esc="submitted = ''">
    <div class="stars absolute inset-0 pointer-events-none" aria-hidden="true" />
    <EarthGlobe :composer="composer" :centered="!!submitted" @ready="ready" />
    <header class="absolute">
      <button class="btn btn-ghost brand" aria-label="EarthWatch home" @click="submitted = ''">EarthWatch</button>
    </header>
    <h1 class="absolute">Explore Earth<br>by satellite.</h1>
    <section class="composer absolute">
      <p v-if="submitted" class="absolute bottom-full w-full text-center mb-5 truncate" role="status">{{ submitted }}</p>
      <form ref="composer" class="input flex w-full items-center" @submit.prevent="submit">
        <svg class="shrink-0" width="25" height="25" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.35" aria-hidden="true">
          <path d="M10 3Q11 12 19 13Q11 14 10 23Q9 14 1 13Q9 12 10 3Z" />
          <path d="M19 1Q19.5 5 23 5.5Q19.5 6 19 10Q18.5 6 15 5.5Q18.5 5 19 1Z" />
        </svg>
        <div class="relative flex-1 min-w-0">
          <span v-if="!question" :key="index" class="example absolute inset-0 truncate pointer-events-none" aria-hidden="true">{{ focused || submitted ? 'Ask EarthWatch…' : examples[index] }}</span>
          <input v-model="question" type="text" class="w-full" aria-label="Ask EarthWatch" autocomplete="off" @focus="focused = true" @blur="focused = false">
        </div>
        <button class="btn btn-circle btn-primary" aria-label="Enter chat">
          <svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M12 20V4m-7 7 7-7 7 7"/>
          </svg>
        </button>
      </form>
    </section>
    <Transition name="fade">
      <div v-if="loading" class="boot fixed inset-0 grid place-content-center justify-items-center gap-6" role="status">
        <div class="orbit motion-safe:animate-spin" />
        <span class="brand">EarthWatch</span>
        <span class="font-mono uppercase text-xs tracking-widest motion-safe:animate-pulse">Loading Earth</span>
      </div>
    </Transition>
  </main>
</template>
