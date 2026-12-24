<script setup lang="ts">
const examples = [
  {
    task: 'Recent view',
    question: 'How much open water is in Dal Lake?',
    result: 'An estimate in km² from a clear image taken in the last three months.',
  },
  {
    task: 'Specific date',
    question: 'How much water and vegetation were visible near Dal Lake on 14 May 2024?',
    result: 'Separate estimates for water and vegetation, plus their ratio when available.',
  },
  {
    task: 'Seasonal change',
    question: 'How green was Delhi in 2024?',
    result: 'Green cover by quarter, from January to December.',
  },
  {
    task: 'Compare years',
    question: 'How did green cover in Bengaluru compare in 2020 and 2024?',
    result: 'Changes in area and side-by-side images for matching quarters.',
  },
  {
    task: 'Lowest average',
    question: 'Which year from 2021 to 2025 had the least open water in Dal Lake?',
    result: 'The year with the lowest average if all four quarters can be compared.',
  },
]
</script>

<template>
  <GuidePage>
    <div class="manual mx-auto max-w-5xl py-14 md:py-24">
      <h1 class="font-medium">How to use EarthWatch</h1>
      <p class="mt-6 max-w-[66ch] text-[1.0625rem] leading-relaxed text-zinc-300 md:text-xl md:leading-relaxed">
        EarthWatch analyses Sentinel-2 satellite images to show how a landscape changes over time.
        Pick an area on the map to see how a reservoir’s shoreline shifts with the seasons or compare views of a city’s outskirts five years apart.
      </p>

      <section>
        <h2>1. Ask a question</h2>
        <p>Name a place in India and say what you want to measure. Add a date or a range of years, or leave the date out for a recent view.</p>
        <p class="text-sm">Choose any example to edit it in chat before sending.</p>
        <ul class="mt-6 divide-y divide-white/15 border-y border-white/15">
          <li v-for="example in examples" :key="example.task">
            <NuxtLink :to="{ path: '/', query: { example: example.question } }"
              class="example group grid items-center gap-x-5 gap-y-2 py-6 lg:gap-x-8 lg:py-7 hover:bg-white/5">
              <span class="text-sm font-medium text-sky-200">{{ example.task }}</span>
              <span class="text-[1.0625rem] leading-relaxed font-medium group-hover:underline underline-offset-4">{{ example.question }}</span>
              <span class="text-sm leading-relaxed text-zinc-300">{{ example.result }}</span>
              <span aria-hidden="true" class="arrow text-xl">↗</span>
            </NuxtLink>
          </li>
        </ul>
      </section>

      <section class="grid items-center gap-8 md:grid-cols-[1fr_34%] md:gap-12">
        <div>
          <h2>2. Confirm the area</h2>
          <p>EarthWatch finds the place on the map. Drag the square to move it or pull a corner to resize it. Select <strong>Confirm area</strong> to start.</p>
          <p>Check the edges first. If the square includes a pond beside the lake, the water estimate includes that pond too.</p>
        </div>
        <svg class="mx-auto w-full max-w-72" viewBox="0 0 420 240" aria-hidden="true" fill="none" stroke="currentColor">
          <LakeSketch />
          <g stroke="#9bdcff">
            <rect x="120" y="30" width="180" height="180" fill="#70caff" fill-opacity=".1" stroke-width="3"/>
            <rect v-for="n in [0,1,2,3]" :key="n" :x="114+(n%2)*180" :y="24+(n>1?180:0)" width="12" height="12" fill="#9bdcff"/>
          </g>
        </svg>
      </section>

      <section>
        <h2>3. Explore the result</h2>
        <p>Check the image date and usable coverage alongside the area in km² or hectares. If clouds hide part of your square, that part stays unknown.</p>
        <div class="mt-9 grid gap-9 md:grid-cols-2 md:gap-14">
          <div class="border-l-2 border-sky-200/60 pl-5">
            <h3>For one image</h3>
            <p>Switch from <strong>True Colour</strong> to the mask. Blue marks likely water, green marks vegetation and grey marks excluded areas.</p>
            <p>Download the image, select <strong>Change date</strong> or ask “Why this date?”</p>
          </div>
          <div class="border-l-2 border-emerald-200/60 pl-5">
            <h3>For a comparison</h3>
            <p>Select a quarter on the chart. Drag the divider across the map to compare the same season in the first and last years.</p>
            <p>Open <strong>Gains and losses</strong> to see how much changed in each part of the square.</p>
          </div>
        </div>
      </section>

      <section>
        <h2>About the measurements</h2>
        <details>
          <summary>Can I check how an urban area has changed?</summary>
          <p>Yes. Compare two years for the same neighbourhood and check where green cover changed. Use the true colour images to look for new roads or buildings. EarthWatch doesn’t yet measure urban growth. Bare soil and built-up surfaces can look similar in satellite data.</p>
        </details>
        <details>
          <summary>How do satellites and AI answer my question?</summary>
          <p>AI identifies the place, dates and measurement. EarthWatch searches Sentinel-2 images and filters out clouds, shadows and other unusable pixels. Python adds up the area of likely water and vegetation. If you ask which year had the least water, EarthWatch checks the AI’s answer against the quarterly measurements.</p>
          <p>Open <strong>Info</strong> for image sources and methods. The water index (NDWI) compares green (B03) with near-infrared (B08). The vegetation index (NDVI) compares near-infrared with red (B04). True colour also uses blue (B02).</p>
        </details>
        <details>
          <summary>What if an image or a quarter is missing?</summary>
          <p>For an exact date, try a suggested nearby day or remove the date for a recent view. For yearly reports, EarthWatch looks for one image per quarter and compares only areas visible across dates. A gap means there was too little usable data. It doesn’t mean zero water or vegetation.</p>
        </details>
        <details>
          <summary>Is the recent view always the latest image?</summary>
          <p>No. EarthWatch looks for a clear view from the last three months. An older image may show more of your area than yesterday’s cloudy one. Check the date in the report.</p>
        </details>
        <details>
          <summary>Why might a narrow stream be missing?</summary>
          <p>A single pixel can cover both the stream and its banks. If the banks take up most of that pixel, the stream may disappear from the water mask. Check the image resolution and compare the mask with <strong>True Colour</strong>.</p>
        </details>
        <details>
          <summary>What does “unclear” mean when I measure both?</summary>
          <p>Some pixels meet the rules for both water and vegetation. EarthWatch lists their area separately as “unclear” and leaves it out of both totals.</p>
        </details>
        <details>
          <summary>Could a quarterly report miss a flood?</summary>
          <p>Yes. Each quarter uses one image. A flood could come and go between observations. If you know when it happened, try that date and check whether the satellite captured a clear view.</p>
        </details>
        <details>
          <summary>What can’t EarthWatch tell me?</summary>
          <p>Visible water area alone can’t tell you water depth, volume, drought or why a change happened. Plants can hide water. Green cover can include crops, grass and trees, so it can’t identify forest area or plant health on its own.</p>
        </details>
      </section>
    </div>
  </GuidePage>
</template>

<style scoped>
.manual h1 { max-width: none; font-size: clamp(2rem, 4.4vw, 3.6rem); }
section { margin-top: clamp(3.75rem, 7vw, 6.5rem); }
h2 { font-size: clamp(1.35rem, 3vw, 1.65rem); font-weight: 550; letter-spacing: -.035em; }
h3, strong { font-weight: 550; color: white; }
section p { margin-top: 1rem; color: #c5c5c5; line-height: 1.7; max-width: 68ch; }
.example { grid-template-columns: 1fr auto; }
.arrow { grid-area: 1 / 2 / 4 / 3; align-self: start; line-height: 1; }
h2 + details { margin-top: 1.5rem; border-top: 1px solid #ffffff26; }
details { border-bottom: 1px solid #ffffff26; }
summary { cursor: pointer; padding-block: 1.5rem; font-weight: 500; }
summary:hover, details[open] summary { color: #bae6fd; }
details[open] { padding-bottom: 1.75rem; }
details p:first-of-type { margin-top: 0; }
@media (min-width: 850px) {
  .example { grid-template-columns: 9rem 1.35fr 1fr auto; }
  .arrow { grid-area: auto; align-self: center; }
}
</style>
