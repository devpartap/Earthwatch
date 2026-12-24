<script setup lang="ts">
// Illustrative shorelines only. The API calculates all actual measurements.
const shorelines = [
  ['000001110000','000011111000','010011111100','000111111100','001111111000','000011100000','000011000000','000001000000'],
  ['001100','001110','011100','001000'],
  ['010','010'],
]
const level = ref(0)
</script>

<template>
  <GuidePage behind>
    <template #headline>It started with a question about Dal Lake.</template>
    <GuideChapter number="1" title="What does “driest” mean?" caption="From orbit to a study area">
      <p><strong>“In what year after 2020 was Dal Lake the driest?”</strong> That was the question I wanted EarthWatch to answer. It sounds simple until you try to decide what to measure.</p>
      <p>A satellite can see open water. It can’t tell me how deep the lake is from that view. Even a bed of floating plants can hide water. So I narrowed the question to which year showed the least open water, on average, across comparable seasons.</p>
      <p>I built EarthWatch around places in India so anyone could ask about a familiar landscape and follow the answer back to the pixels. That’s why the chat, the map and the evidence sit together.</p>
      <template #drawing>
        <path d="M5 223Q210 93 415 223M21 230Q210 113 399 230" opacity=".55"/>
        <path d="M110 201l29-26 11 7 26-26 39 30 15-9 34 19 33-24 38 33M126 206h186m-163 10h115m-92 10h67" />
        <path d="M213 76L147 185h123Z" fill="white" fill-opacity=".055" stroke-dasharray="4 5"/>
        <g transform="translate(210 59) rotate(-18)">
          <path d="M-53 0H53M0-21v-17m-13 0q13 13 26 0" stroke-width="2"/>
          <rect x="-20" y="-21" width="40" height="42" fill="#171717"/>
          <path d="M-13 21l5 10H8l5-10M-12-13h24v24h-24Z"/>
          <circle r="5" fill="white" class="beacon"/>
          <g v-for="x in [-125,37]" :key="x" :transform="'translate('+x+' -17)'">
            <rect width="88" height="34" fill="#161616"/>
            <path d="M22 0v34M44 0v34M66 0v34M0 17h88"/>
          </g>
        </g>
        <path d="M12 125Q145-2 402 38" stroke-dasharray="2 6" opacity=".6"/>
      </template>
    </GuideChapter>

    <GuideChapter number="2" title="From a sentence to a map" caption="The path of a measurement">
      <p>The Nuxt app takes your question. The Python API checks the place, dates and type of measurement, then sends the globe to the proposed location. You decide which square to study.</p>
      <p>After confirmation, the server searches the Earth Search catalogue for Sentinel-2 imagery. It reads just the parts of the satellite tiles that intersect the study window and filters out clouds, shadows and unusable pixels.</p>
      <p>Python compares green light with near-infrared light for water (NDWI) and red with near-infrared for vegetation (NDVI). We currently flag NDWI above 0 for water and NDVI above 0.3 for greenery. These cutoffs are provisional. You can inspect the resulting mask against the original scene.</p>
      <template #drawing>
        <g transform="translate(110 36)">
          <path d="M0 0v165" stroke-dasharray="3 5"/>
          <g v-for="(name,i) in ['Question','Study square','Sentinel-2 bands','Classified pixels']" :key="name" :transform="'translate(0 '+i*56+')'">
            <path d="M49 0h50" opacity=".6"/>
            <text x="182" y="5">{{ name }}</text>
          </g>
          <path d="M-36-19h72v30H5L-8 22V11h-28Z" fill="black"/>
          <path d="M-22-8h44M-22 0H9"/>
          <path d="M-36 56L0 39l36 17L0 73Z" fill="#161616"/>
          <path d="M-17 56L0 48l17 8L0 64Z" stroke-width="2"/>
          <path v-for="y in [120,112,104]" :key="y" :transform="'translate(0 '+y+')'" d="M-36 0L0-17 36 0 0 17Z" fill="#222"/>
          <g transform="translate(0 149) matrix(1 .5 -1 .5 0 0)">
            <rect v-for="n in 16" :key="n" :x="(n-1)%4*10" :y="Math.floor((n-1)/4)*10" width="10" height="10" :fill="[3,6,7,10,13].includes(n) ? 'white' : '#151515'"/>
          </g>
        </g>
      </template>
    </GuideChapter>

    <GuideChapter number="3" title="The price of a sharper image" caption="Same shoreline, different grids">
      <p>A 10 m pixel is useful for spotting a narrow inlet. But a 10 km square already contains a million such cells. Add several bands, four quarters a year and multiple years, and even a modest question can require a large download.</p>
      <p>I made the grid adapt to the question. EarthWatch estimates the data needed and picks the finest grid that fits a <strong>350 MB target</strong>, from 10 m up to 320 m. It uses that grid across every date. A separate 500 MB transfer limit catches overruns.</p>
      <p>Try changing the pixel size in the sketch. The little pond vanishes first. That’s the trade-off behind the resolution shown in the report. Zooming in on the map can’t recover that detail.</p>
      <template #drawing>
        <g transform="translate(66 24)">
          <g v-for="(row,y) in shorelines[level]" :key="y">
            <rect v-for="(value,x) in row.split('')" :key="x"
              :x="x*24*2**level" :y="y*24*2**level" :width="24*2**level" :height="24*2**level"
              :fill="value === '1' ? '#eee' : '#101010'" stroke="#555"/>
          </g>
          <g stroke="#888" stroke-dasharray="3 4" stroke-width="1.5">
            <path d="M128 3Q181-3 201 29T237 83L210 116L161 132L136 188L117 144L67 113L95 72L105 24Z"/>
            <circle cx="36" cy="60" r="10"/>
          </g>
        </g>
      </template>
      <template #control>
        <label>Pixel size · {{ 10 * 2**level }} m
          <input v-model.number="level" type="range" min="0" max="2" :aria-valuetext="(10 * 2**level)+' metres'" class="mt-2">
        </label>
      </template>
    </GuideChapter>

    <GuideChapter number="4" title="A cloud can change the answer" caption="Two years, three matched quarters">
      <p>Imagine a cloudy monsoon hides the lake one year. If I compared that year’s clear months with all four quarters of another year, the missing season alone could change the ranking.</p>
      <p>EarthWatch keeps the largest set of quarters where at least <strong>80% of the square</strong> is usable across every included observation. It compares the same pixels and gives each retained quarter equal weight.</p>
      <p>In the sketch, both years lose Q3. If no quarter qualifies, EarthWatch leaves the average blank. Even with good coverage, the result describes sampled days in the selected square. It can’t establish a drought or identify the lowest day of the year.</p>
      <template #drawing>
        <g v-for="n in 4" :key="n" :transform="'translate('+(64+76*n)+' 44)'">
          <text>Q{{ n }}</text>
          <rect v-if="n===3" x="-30" y="14" width="60" height="119" rx="5" stroke-dasharray="4 5" opacity=".6"/>
          <g v-for="y in [45,101]" :key="y" :transform="'translate(0 '+y+')'">
            <path v-if="n===3 && y===45" d="M-15 9a8 8 0 0 1 0-16a12 12 0 0 1 23-2a9 9 0 1 1 6 18Z"/>
            <g v-else :opacity="n===3 ? .3 : 1">
              <circle r="9" fill="white"/>
              <path v-for="i in 8" :key="i" d="M0-14v-5" :transform="'rotate('+i*45+')'"/>
            </g>
          </g>
          <path v-if="n===3" d="M-6 158l12 12m0-12-12 12"/>
          <path v-else d="M-8 164l6 6 11-13" stroke-width="2"/>
        </g>
        <text x="51" y="94">Year A</text><text x="51" y="150">Year B</text><text x="51" y="213">Included</text>
      </template>
    </GuideChapter>
  </GuidePage>
</template>
