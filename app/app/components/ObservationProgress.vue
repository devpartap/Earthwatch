<script setup lang="ts">
const { phase, imagery, quarters } = defineProps<{
  phase: string
  imagery?: { ready: number, total: number }
  quarters?: { done: number, total: number }
}>()
const megabytes = (bytes: number) => (bytes / 1e6).toFixed(2)
const stages = computed(() => Object.values({
  ...observationStages,
  previews: quarters ? 'Comparing samples' : observationStages.previews,
}))
const step = computed(() => stages.value.indexOf(phase))
</script>

<template>
  <progress class="progress progress-primary w-full mb-2" :aria-label="quarters ? 'Quarters processed' : 'Observation stages completed'"
    :value="quarters?.done ?? (Math.max(0, step) + (imagery ? imagery.ready / imagery.total : 0))"
    :max="quarters?.total ?? stages.length" />
  <slot />
  <ol class="grid gap-1 mb-4">
    <li class="flex items-start gap-1" v-for="(label, i) in stages" :key="label" :aria-current="i === step ? 'step' : undefined"
      :class="i === step ? 'text-teal-200 font-medium' : 'text-[#bfc5c9]'">
      <span class="grid h-[1lh] w-5 shrink-0 place-items-center">
        <span v-if="i === step" aria-hidden="true"
          class="size-3.5 rounded-full border-2 border-teal-200/30 border-t-teal-200 motion-safe:animate-spin" />
        <template v-else>{{ i < step ? '✓' : i + 1 }}</template>
      </span>
      <div class="min-w-0 flex-1">
        {{ label }}
        <slot v-if="label === observationStages.downloading" name="downloads" />
        <div v-if="!$slots.downloads && i === step && phase === observationStages.downloading" class="mt-1 mb-2">
          <template v-if="imagery">
            <div class="h-1.5 overflow-hidden rounded-full bg-white/15" role="progressbar"
              aria-label="Uncompressed imagery loaded" :aria-valuenow="imagery.ready" :aria-valuemax="imagery.total"
              :aria-valuetext="megabytes(imagery.ready) + ' of ' + megabytes(imagery.total) + ' MB'">
              <div class="h-full origin-left rounded-full bg-teal-200 motion-safe:transition-transform motion-safe:duration-300 motion-safe:ease-linear"
                :style="{ transform: 'scaleX(' + imagery.ready / imagery.total + ')' }" />
            </div>
            <div class="mt-1 flex flex-wrap justify-between gap-x-2 text-xs font-normal text-[#bfc5c9] tabular-nums">
              <span>Uncompressed</span>
              <span>{{ megabytes(imagery.ready) }} / {{ megabytes(imagery.total) }} MB</span>
            </div>
          </template>
          <progress v-else class="progress progress-primary block h-1.5 w-full" aria-label="Checking imagery quality" />
        </div>
      </div>
    </li>
  </ol>
</template>
