<script setup lang="ts">
const { behind = false } = defineProps<{ behind?: boolean }>()
const title = behind ? 'Behind EarthWatch' : 'How to use'
const next = behind ? '/how-to-use' : '/behind-earthwatch'
const nextTitle = behind ? 'How to use' : 'Behind EarthWatch'
useHead({ title: behind ? title : 'How to use EarthWatch' })
</script>

<template>
  <main id="top" class="guide relative isolate">
    <div aria-hidden="true" class="stars fixed inset-0 pointer-events-none -z-10" />
    <nav class="flex items-center justify-between gap-4 pt-8 md:pt-12">
      <NuxtLink to="/" class="brand">EarthWatch</NuxtLink>
      <NuxtLink :to="next" class="text-sm font-medium text-neutral hover:text-white">{{ nextTitle }} ↗</NuxtLink>
    </nav>
    <div v-if="behind" class="relative py-16 md:py-24">
      <p class="notation flex items-center gap-3"><span class="inline-block w-7 border-t" />{{ title }}</p>
      <h1 class="mt-6 text-balance font-medium"><slot name="headline" /></h1>
      <a href="#chapter-1" class="mt-8 inline-flex items-center gap-3 text-sm text-neutral hover:text-white">
        <span aria-hidden="true">↓</span> Read the story
      </a>
      <svg class="orbit-art" viewBox="0 0 340 280" fill="none" stroke="currentColor" aria-hidden="true">
        <g transform="rotate(24 170 140)">
          <circle cx="170" cy="140" r="96" />
          <g opacity=".46" stroke-width=".8">
            <ellipse v-for="r in [23,46,66,82,92]" :key="r" cx="170" cy="140" :rx="r" ry="96"/>
            <ellipse v-for="y in [-80,-64,-44,-22,0,22,44,64,80]" :key="y" cx="170" :cy="140+y" :rx="Math.sqrt(96**2-y**2)" ry="10"/>
          </g>
          <path d="M170 25v230M56 140h228" stroke-dasharray="2 5"/>
        </g>
        <g transform="rotate(30 170 140)">
          <ellipse cx="170" cy="140" rx="174" ry="51" stroke-dasharray="2 5" opacity=".6"/>
          <path d="M-4 140a174 51 0 0 0 348 0" stroke-width="1.5"/>
          <circle cx="310" cy="170" r="5" fill="white" class="beacon"/>
          <circle cx="310" cy="170" r="11" opacity=".45"/>
        </g>
        <path v-for="point in ['45 70','290 52','265 243','53 217']" :key="point" :transform="'translate('+point+')'" d="M0-7Q0 0 5 0Q0 0 0 7Q0 0-5 0Q0 0 0-7" fill="white"/>
      </svg>
    </div>
    <slot />
    <footer class="border-t border-white/25 py-14 md:py-20">
      <NuxtLink to="/" class="text-3xl md:text-5xl font-medium tracking-tight">Explore Earth ↗</NuxtLink>
      <div class="mt-8 flex justify-between text-neutral text-sm">
        <NuxtLink :to="next" class="hover:text-white">{{ nextTitle }} →</NuxtLink>
        <a href="#top" class="hover:text-white">Back to top ↑</a>
      </div>
    </footer>
  </main>
</template>

<style>
@media (prefers-reduced-motion: no-preference) {
  html:has(.guide) { scroll-behavior: smooth; }
}
.guide {
  height: auto;
  padding-inline: max(6vw, (100vw - 1240px) / 2);
}
.guide .stars { opacity: .8; }
.guide .stars::after {
  content: "";
  position: absolute;
  inset: 0;
  background-image: inherit;
  background-size: 109px 113px, 179px 163px, 79px 71px, 313px 293px;
  transform: scaleX(-1);
  opacity: .65;
}
.guide h1 {
  max-width: 65%;
  font-size: clamp(40px,5.3vw,76px);
  line-height: 1.07;
  letter-spacing: -.055em;
}
.orbit-art {
  position: absolute;
  right: 2%;
  top: 50%;
  translate: 0 -50%;
  width: 30%;
}
.beacon { filter: drop-shadow(0 0 6px white); }
.notation {
  font: 500 12px/1.6 ui-monospace, monospace;
  color: #bcbcbc;
  text-transform: uppercase;
  letter-spacing: .09em;
}
@media (max-width: 700px) {
  .guide h1 { max-width: none; font-size: clamp(34px,9vw,56px); }
  .orbit-art { width: min(29%, 112px); right: 0; top: auto; bottom: 10px; translate: none; }
  .guide nav a:last-child { font-size: 12px; }
}
</style>
