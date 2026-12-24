<template>
  <section aria-labelledby="problems">
    <h2 id="problems">Problems we tackled</h2>
    <ol class="mt-7 divide-y divide-white/15 border-y border-white/15">
      <li>
        <h3><span aria-hidden="true">01</span>Covering larger areas without losing too much detail</h3>
        <figure>
          <svg viewBox="0 0 360 220" aria-hidden="true">
            <g v-for="(size, i) in [10, 20]" :key="size" :transform="'translate('+(i*178+91)+' 0)'">
              <text y="20">{{ size }} m pixels</text>
              <rect v-for="n in (i ? 36 : 144)" :key="n" :x="-66+(n-1)%(i?6:12)*(i?22:11)"
                :y="36+Math.floor((n-1)/(i?6:12))*(i?22:11)" :width="i?20:9" :height="i?20:9" rx="1"
                :fill="i ? '#7dd3fc' : '#52667d'" />
              <text class="value" y="198">{{ i ? '180 MB' : '720 MB' }}</text>
            </g>
          </svg>
          <figcaption>Example · 30 × 30 km grid, 8 quarters, water only</figcaption>
        </figure>
        <div>
          <p>A 30 km square at 10 m resolution contains <strong>9 million pixels</strong>. For water, we budget 2 bytes each for green and near-infrared light, plus 1 byte for the quality mask. Screening two images per quarter for eight quarters brings the estimate to 720 MB.</p>
          <p><strong>Dynamic resolution</strong> selects the finest grid between 10 and 320 m that fits our 350 MB planning target. Here, moving to 20 m cuts the pixel count to 2.25 million and the estimate to 180 MB.</p>
          <p>We use the same grid for every date. A narrow stream may disappear at 20 m, so try a smaller square if shoreline detail matters.</p>
        </div>
      </li>
      <li>
        <h3><span aria-hidden="true">02</span>Clouds directly over the study area</h3>
        <figure>
          <svg viewBox="0 0 360 220" aria-hidden="true">
            <rect v-for="n in 100" :key="n" :x="10+(n-1)%10*17" :y="25+Math.floor((n-1)/10)*17"
              width="15" height="15" rx="2" :fill="[45,46,55,56].includes(n) ? '#fff' : '#31495c'"/>
            <rect x="59" y="74" width="70" height="70" stroke="#7dd3fc" stroke-width="2" fill="none"/>
            <path d="M129 110H205V140h16" stroke="#7dd3fc" fill="none"/>
            <text class="value" x="279" y="55">4%</text>
            <text x="279" y="77">Whole image</text>
            <text class="value" x="279" y="147" fill="#7dd3fc">25%</text>
            <text x="279" y="169">Your square</text>
          </svg>
          <figcaption>Example · White cells show cloud cover</figcaption>
        </figure>
        <div>
          <p>The catalogue reports only <strong>4% cloud cover</strong> across this image. But all four cloudy pixels fall inside the 16-pixel square. Only 12 of those pixels are clear.</p>
          <p>We use the catalogue percentage to shortlist images, then check the Scene Classification Layer inside the square. We keep vegetation, other land and water, and exclude clouds, shadows and snow.</p>
          <p>Even if the other dates are perfectly clear, at most 75% of the square is visible across all dates. That falls below our 80% requirement. If no other image qualifies, the comparison skips that quarter for every year.</p>
        </div>
      </li>
      <li>
        <h3><span aria-hidden="true">03</span>Counting the same shoreline twice</h3>
        <figure>
          <svg viewBox="0 0 360 220" aria-hidden="true">
            <path d="M21 52v-9h190v9M149 170v9h190v-9" fill="none" stroke="currentColor"/>
            <text x="116" y="30">Tile A · 24 pixels</text>
            <text x="244" y="204">Tile B · 24 pixels</text>
            <rect v-for="n in 40" :key="n" :x="21+(n-1)%10*32" :y="57+Math.floor((n-1)/10)*28"
              width="29" height="25" rx="2" :fill="(n-1)%10 < 4 ? '#7dd3fc' : (n-1)%10 < 6 ? '#fbd38d' : '#6ee7b7'"/>
          </svg>
          <figcaption>Example · The 8 amber pixels appear in both tiles</figcaption>
        </figure>
        <div>
          <p>Each tile in this example contains 24 pixels. The middle two columns appear in both tiles, so adding the two totals would count 800 m² twice on a 10 m grid.</p>
          <p>We check that the tiles come from the same satellite pass and line up on the same grid. In the overlap, we take every band for a pixel from the first tile with a usable reading. If neither tile has one, that pixel stays unknown.</p>
          <p>The two tiles cover <strong>24 + 24 − 8 = 40 unique pixels</strong>. That gives us one reading per location, even where the files overlap.</p>
        </div>
      </li>
      <li>
        <h3><span aria-hidden="true">04</span>Resuming an interrupted comparison</h3>
        <figure>
          <svg viewBox="0 0 360 220" aria-hidden="true">
            <text v-for="q in 4" :key="q" :x="49+q*68" y="24">Q{{ q }}</text>
            <text v-for="year in 3" :key="year" x="41" :y="7+year*50">Year {{ year }}</text>
            <g v-for="n in 12" :key="n" :transform="'translate('+(117+(n-1)%4*68)+' '+(52+Math.floor((n-1)/4)*50)+')'">
              <rect x="-29" y="-18" width="58" height="36" rx="5" :fill="n <= 7 ? '#6ee7b7' : '#172531'" :stroke="n === 8 ? '#7dd3fc' : 'none'"/>
              <path v-if="n <= 7" d="M-8 0l5 5 11-11" fill="none" stroke="#052e24" stroke-width="2.5"/>
              <text v-else-if="n === 8" y="5">Next</text>
            </g>
            <text x="180" y="203">7 saved · 5 remaining</text>
          </svg>
          <figcaption>Example · A three-year search stops after 7 quarters</figcaption>
        </figure>
        <div>
          <p>A three-year comparison needs 12 quarterly results. If the connection drops during the eighth quarter, the server already has seven completed results in memory.</p>
          <p>Select <strong>Resume</strong> in the same report. EarthWatch checks that the area, dates and analysis still match, then retries the interrupted quarter. The download budget carries over too. After 210 MB of downloads, 290 MB of the 500 MB limit remain.</p>
          <p>The server keeps inactive results for up to 15 minutes. A restart or heavy demand can clear them sooner, in which case the search starts again.</p>
        </div>
      </li>
      <li>
        <h3><span aria-hidden="true">05</span>Where to draw the line at the edge of a pixel</h3>
        <figure>
          <svg viewBox="0 0 360 220" aria-hidden="true">
            <g v-for="(count, i) in ['10,404', '9,999', '9,995']" :key="count" :transform="'translate(0 '+(i*83)+')'">
              <rect x="5" y="3" width="350" height="47" rx="5" fill="#172531"/>
              <text x="21" y="32" style="text-anchor:start">{{ ['Grid cells read','Inside the square','Usable pixels'][i] }}</text>
              <text class="value" x="288" y="35" :fill="i===2 ? '#6ee7b7' : '#bae6fd'">{{ count }}</text>
            </g>
            <path d="M32 50v28m-6-6 6 6 6-6M32 133v28m-6-6 6 6 6-6" stroke="#7dd3fc" fill="none"/>
            <text x="190" y="72">−405 outside the boundary</text>
            <text x="190" y="155">−4 unusable readings</text>
          </svg>
          <figcaption>Lake example · 1 km square · 14 May 2024</figcaption>
        </figure>
        <div>
          <p>A 1 km square seems like a perfect fit for 100 × 100 pixels at 10 m resolution. In practice, the corners rarely line up with the satellite grid. We extend the image window to the next 20 m grid lines to cover every edge.</p>
          <p>In the lake example, we read <strong>102 × 102 cells</strong>. Python checks each pixel’s centre against the original square. This removes 405 cells outside the boundary and leaves 9,999 inside.</p>
          <p>Four more cells failed the quality check, leaving 9,995 usable pixels. A pixel that straddles the edge counts in full if its centre is inside. That’s why a small shift in the square can change the total.</p>
        </div>
      </li>
    </ol>
  </section>
</template>

<style scoped>
li { display: grid; gap: 1.5rem; padding-block: clamp(2.5rem, 5vw, 4rem); }
h3 { display: flex; gap: 1rem; font-size: 1.25rem; letter-spacing: -.025em; text-wrap: balance; }
h3 span { color: #bae6fd; font: 500 .9rem/1.875rem ui-monospace, monospace; }
li p:first-child { margin-top: 0; }
figure { width: min(100%, 390px); margin: auto; text-align: center; }
figcaption { font-size: .85rem; color: #bbb; margin-top: .75rem; }
svg { width: 100%; fill: currentColor; text-anchor: middle; font-size: 15px; }
.value { font-size: 24px; font-weight: 550; }
@media (min-width: 850px) {
  li { grid-template-columns: 1fr 39%; column-gap: 6%; }
  figure { grid-column: 2; grid-row: 1 / 3; }
}
</style>
