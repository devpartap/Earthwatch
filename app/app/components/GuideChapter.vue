<script setup lang="ts">
defineProps<{ number: string, title: string, caption: string }>()
</script>

<template>
  <section :id="'chapter-'+number" class="chapter grid items-center gap-y-8 border-t border-white/25 py-12 lg:grid-cols-12 lg:py-20">
    <span class="notation self-start lg:pt-2">(0{{ number }})</span>
    <div class="max-w-prose lg:col-span-5">
      <h2 class="mb-6 text-3xl md:text-4xl font-medium tracking-tight text-balance">{{ title }}</h2>
      <div class="space-y-4 text-[1.0625rem] leading-relaxed text-[#c5c5c5]"><slot /></div>
    </div>
    <figure class="mx-auto w-full max-w-lg lg:col-start-8 lg:col-span-5">
      <svg viewBox="0 0 420 240" aria-hidden="true" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round">
        <slot name="drawing" />
      </svg>
      <slot name="control" />
      <figcaption class="notation mt-5 text-center">Fig. 0{{ number }} · {{ caption }}</figcaption>
    </figure>
  </section>
</template>

<style>
.chapter strong { color: white; font-weight: 550; }
.chapter svg text { font: 14px ui-monospace, monospace; fill: white; stroke: none; text-anchor: middle; }
.chapter input { width: 100%; accent-color: white; cursor: pointer; display: block; }
.chapter label { display: block; width: 68%; margin: 1rem auto 0; text-align: center; font-size: 14px; }
@media (prefers-reduced-motion: no-preference) {
  .chapter figure { animation: emerge linear both; animation-timeline: view(); animation-range: entry 0% entry 85%; }
  @keyframes emerge { from { opacity: .2; transform: translateY(20px); } }
}
</style>
