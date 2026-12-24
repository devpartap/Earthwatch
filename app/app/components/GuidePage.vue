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
    <article class="manual mx-auto max-w-5xl py-14 md:py-24">
      <h1 class="font-medium">{{ behind ? title : 'How to use EarthWatch' }}</h1>
      <p class="mt-6 max-w-[66ch] text-[1.0625rem] leading-relaxed text-zinc-300 md:text-xl md:leading-relaxed">
        <slot name="intro" />
      </p>
      <slot />
    </article>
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
.manual h1 { font-size: clamp(2rem, 4.4vw, 3.6rem); line-height: 1.07; letter-spacing: -.055em; }
@media (max-width: 700px) {
  .guide nav a:last-child { font-size: 12px; }
}
.manual {
  & section { margin-top: clamp(3.75rem, 7vw, 6.5rem); }
  & h2 { font-size: clamp(1.35rem, 3vw, 1.65rem); font-weight: 550; letter-spacing: -.035em; }
  & h3, & strong { font-weight: 550; color: white; }
  & section p { margin-top: 1rem; color: #c5c5c5; line-height: 1.7; max-width: 68ch; }
  & h2 + details { margin-top: 1.5rem; border-top: 1px solid #ffffff26; }
  & details { border-bottom: 1px solid #ffffff26; }
  & summary { cursor: pointer; padding-block: 1.5rem; font-weight: 500; }
  & summary:hover, & details[open] summary { color: #bae6fd; }
  & details[open] { padding-bottom: 1.75rem; }
  & details p:first-of-type { margin-top: 0; }
}
</style>
