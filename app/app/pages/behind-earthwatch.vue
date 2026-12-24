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
    <template #intro>
      How much water and vegetation could a satellite see near a lake on 14 May 2024?
      Follow one request from the words in chat to the 9,999 pixels inside the selected square.
    </template>

    <section>
      <h2>1. Locate the place and set the boundary</h2>
      <p>The language model reads the question and pulls out three things. The Python API checks them before it starts a search.</p>
      <dl class="fields">
        <div><dt>Place type</dt><dd>Lake</dd></div>
        <div><dt>Observation date</dt><dd>14 May 2024 · UTC</dd></div>
        <div><dt>Analysis</dt><dd>Water + green cover</dd></div>
      </dl>
      <div class="grid items-center gap-8 md:grid-cols-[1fr_40%]">
        <div>
          <h3>From a name to coordinates</h3>
          <p>EarthWatch looks up the place in a local list or calls Nominatim, an OpenStreetMap search service. The globe flies to the coordinates. You can move or resize the proposed square before confirming it.</p>
          <p>For this measurement we chose a <strong>1 km × 1 km square</strong> centred at 34.09722° N, 74.86278° E. Everything inside that box is in scope, including ponds and land along the shore.</p>
        </div>
        <figure class="mx-auto w-full max-w-sm">
          <svg viewBox="0 0 420 305" aria-hidden="true" fill="none" stroke="currentColor">
            <g transform="translate(0 32)" opacity=".65"><LakeSketch /></g>
            <path d="M210 32v240M90 152h240" stroke-dasharray="3 5" stroke="#bae6fd"/>
            <rect x="120" y="62" width="180" height="180" stroke="#7dd3fc" fill="#7dd3fc" fill-opacity=".1" stroke-width="2"/>
            <circle cx="210" cy="152" r="5" fill="white"/>
            <g fill="#bae6fd" stroke="none" text-anchor="middle" font-size="16">
              <text x="210" y="30">34.10173° N</text>
              <text x="210" y="292">34.09271° N</text>
              <text transform="translate(43 152) rotate(-90)">74.85736° E</text>
              <text transform="translate(377 152) rotate(90)">74.86820° E</text>
            </g>
          </svg>
          <figcaption>Rounded search bounds · Illustrative shoreline</figcaption>
        </figure>
      </div>
      <details class="mt-7 border-t border-white/15">
        <summary>How does EarthWatch draw the first square?</summary>
        <p>When the map lookup gives us a usable bounding box, we take its longer side and add 20% for context. Otherwise we start with a 10 km square. The example here uses a smaller selection.</p>
        <p>After confirmation, Python checks the location and size, then converts the corners from latitude and longitude (WGS84) to a local grid measured in metres. This square falls in UTM zone 43 north, identified by EPSG code 32643.</p>
      </details>
    </section>

    <section>
      <h2>2. Match satellite records and fetch the pixels</h2>
      <p>EarthWatch sends the four edges of the square and the UTC date to Earth Search. Its STAC catalogue is an index of satellite images. Each record describes when the satellite passed, which ground it covered and where to find the files for each band.</p>
      <div class="my-8 grid items-center gap-7 md:grid-cols-[40%_1fr]">
        <figure class="mx-auto w-full max-w-sm">
          <svg viewBox="0 0 360 226" aria-hidden="true">
            <g v-for="n in 64" :key="n">
              <rect :x="10+(n-1)%8*21" :y="24+Math.floor((n-1)/8)*21" width="19" height="19" rx="2"
                :fill="[20,21,28,29].includes(n) ? '#7dd3fc' : '#26313b'"/>
            </g>
            <path d="M114 65L222 32M114 107l108 78" fill="none" stroke="#7dd3fc" stroke-dasharray="4 4"/>
            <g v-for="(band,i) in ['B02','B03','B04','B08','SCL']" :key="band">
              <rect x="222" :y="32+i*32" width="124" height="25" rx="3" :fill="['#93c5fd','#86efac','#fca5a5','#d8b4fe','#d4d4d8'][i]"/>
              <text x="284" :y="50+i*32" text-anchor="middle" font-size="15">{{ band }}</text>
            </g>
            <g fill="currentColor" text-anchor="middle" font-size="14">
              <text x="93" y="216">Image blocks</text><text x="284" y="216">Selected layers</text>
            </g>
          </svg>
          <figcaption>Illustration · Reading a window from each layer</figcaption>
        </figure>
        <div>
          <h3>Find a pass that covers the square</h3>
          <p>The server checks the map projection, available bands and tile boundaries. A tile that clips one corner can’t supply the whole square on its own. Adjacent tiles from the same pass can fill the gap.</p>
          <p class="text-sm">Sentinel-2B · Level-2A · 14 May 2024<br>
            <a class="break-all text-sky-200 underline underline-offset-4" href="https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20240514_0_L2A">S2B_43SDT_20240514_0_L2A ↗</a>
          </p>
        </div>
      </div>
      <h3>Read only the blocks we need</h3>
      <p>The files are Cloud Optimized GeoTIFFs. Python reads the file header to locate the compressed blocks that intersect the square, then requests those byte ranges over HTTP. This saves downloading a whole satellite tile for a small patch of ground.</p>
      <p>The first layer is the <strong>scene classification layer (SCL)</strong>. It flags clouds, shadows and other unusable readings. For this example, four more files provide blue, green, red and near-infrared light. Python applies each band’s scale and any required offset to recover surface reflectance.</p>
      <details class="mt-7 border-t border-white/15">
        <summary>What changes when you leave out the date?</summary>
        <p>EarthWatch searches the last three months and shortlists up to six passes with low cloud cover. It checks how much of your square is usable in each one and can stop as soon as it finds full coverage. An exact date limits the search to that UTC day.</p>
      </details>
    <div class="mt-10 grid items-center gap-8 md:grid-cols-[1fr_38%]">
      <div>
        <h3>What changes at a coarser resolution?</h3>
        <p>Move the slider from 10 m to 20 m. Each pixel now covers four times as much ground. The small pond on the left disappears as its signal blends with the surrounding land.</p>
        <p>Zooming in makes the pixels larger on screen. It can’t bring back the detail lost when the image was sampled.</p>
      </div>
      <figure id="resolution-demo" class="mx-auto w-full max-w-sm">
        <svg viewBox="0 0 420 240" aria-hidden="true" fill="none">
        <g transform="translate(66 24)">
          <g v-for="(row,y) in shorelines[level]" :key="y">
            <rect v-for="(value,x) in row.split('')" :key="x"
              :x="x*24*2**level" :y="y*24*2**level" :width="24*2**level" :height="24*2**level"
              :fill="value === '1' ? '#7dd3fc' : '#101010'" stroke="#555"/>
          </g>
          <g stroke="#fff" stroke-dasharray="3 4" stroke-width="1.5">
            <path d="M128 3Q181-3 201 29T237 83L210 116L161 132L136 188L117 144L67 113L95 72L105 24Z"/>
            <circle cx="36" cy="60" r="10"/>
          </g>
        </g>
        </svg>
        <label class="block text-center font-medium">Pixel size · {{ 10 * 2**level }} m
          <input v-model.number="level" type="range" min="0" max="2" :aria-valuetext="(10 * 2**level)+' metres'" class="mx-auto block h-11 w-3/4 cursor-pointer accent-sky-200">
        </label>
        <figcaption class="text-center text-sm text-zinc-400">Illustration · Dashed lines mark the shoreline.</figcaption>
      </figure>
    </div>

    </section>

    <section>
      <h2>3. Classify the pixels and calculate the area</h2>
      <p>Open water usually reflects more green light than near-infrared light. Green leaves reflect much more near-infrared than red. For each pair of bands, EarthWatch divides the difference in reflectance by the sum.</p>
      <div class="my-8 grid gap-8 md:grid-cols-2">
        <div class="border-l-2 border-sky-200/60 pl-5">
          <h3>Open water · NDWI</h3>
          <code>(B03 − B08) / (B03 + B08)</code>
          <p>Green (B03) and near-infrared (B08). A value above <strong>0</strong> flags likely water.</p>
        </div>
        <div class="border-l-2 border-emerald-200/60 pl-5">
          <h3>Vegetation · NDVI</h3>
          <code>(B08 − B04) / (B08 + B04)</code>
          <p>Near-infrared (B08) and red (B04). A value above <strong>0.3</strong> flags likely green cover.</p>
        </div>
      </div>
      <p>These cutoffs are provisional. In a combined analysis, a pixel that passes both tests goes into a separate “unclear” group. You can compare the mask with the true colour image, which uses red, green and blue (B02).</p>
      <h3 class="mt-10">The result for the selected square</h3>
      <p>On this grid, a pixel covers 10 m × 10 m. Python counts the pixels in each class and multiplies by 100 m². For open water, that gives us <strong>6,949 × 100 m² = 0.6949 km²</strong>.</p>
      <table class="my-7 w-full text-left tabular-nums">
        <caption class="sr-only">Lake example on 14 May 2024</caption>
        <thead><tr><th scope="col">Classification</th><th scope="col">Pixels</th><th scope="col">Area</th></tr></thead>
        <tbody>
          <tr><th scope="row" class="text-sky-200">Open water</th><td>6,949</td><td>0.6949 km²</td></tr>
          <tr><th scope="row" class="text-emerald-200">Green cover</th><td>1,852</td><td>0.1852 km²</td></tr>
          <tr><th scope="row">Other usable</th><td>1,194</td><td>0.1194 km²</td></tr>
          <tr><th scope="row">Excluded</th><td>4</td><td>0.0004 km²</td></tr>
        </tbody>
      </table>
      <p>Of the 9,999 pixels inside the square, four were unusable and none met both thresholds. The water estimate applies to the selected square. It can’t tell us the area of the entire lake.</p>
      <p class="text-sm">Contains modified Copernicus Sentinel data (2024) via Earth Search.</p>

      <h3 class="mt-10">How the answer reaches chat</h3>
      <p>The API returns the measurements, source scene, coverage and map layers. The app shows those values directly. Ask “Why this date?” or “Show the water mask” and the language model routes your follow-up to an explanation or a layer from the same report.</p>
      <details class="mt-6 border-t border-white/15">
        <summary>How does the calculation change for multiple years?</summary>
        <p>EarthWatch looks for one usable image per quarter. Python keeps the largest set of quarters where the same pixels are usable across all dates and cover at least 80% of the square. If monsoon clouds rule out one quarter, it drops out for every year. Each remaining quarter gets equal weight.</p>
      </details>
      <details>
        <summary>When can EarthWatch name the year with the least water?</summary>
        <p>It needs all four quarters for each year. Python ranks the annual averages and reports ties. With fewer quarters, you can still compare the available seasons. A quarterly sample can miss the day the lake was lowest and can’t establish drought.</p>
      </details>
      <details>
        <summary>How does EarthWatch check the AI’s answer?</summary>
        <p>When there’s one lowest year, the model can review the calculated averages and quarterly evidence. To mark its finding as verified, EarthWatch requires an exact match on the year, mean area and four quarter references. The Python results remain available if the check fails.</p>
      </details>
      <details>
        <summary>How can I check the measurement myself?</summary>
        <p>Open <strong>Info</strong> in a report to find the acquisition date, scene ID and pixel counts. Compare the mask with the original image along the shoreline. A pixel can contain both land and water, and floating plants can hide water underneath.</p>
      </details>
    </section>
    <GuideProblems />
  </GuidePage>
</template>

<style scoped>
.fields { display: grid; gap: 1rem; margin: 2rem 0; padding: 1.5rem 0; border-block: 1px solid #ffffff26; }
.fields div { display: flex; flex-wrap: wrap; justify-content: space-between; gap: .25rem 1rem; }
dt, figcaption { font-size: .875rem; color: #bbb; }
dd { color: #bae6fd; }
figcaption { text-align: center; margin-top: .75rem; }
@media (min-width: 700px) {
  .fields { grid-template-columns: repeat(3, 1fr); }
  .fields div { display: grid; }
}
h3 { font-size: 1.15rem; }
code { display: block; margin-top: 1rem; font-size: clamp(.8rem, 2vw, 1rem); }
table { font-size: clamp(.83rem, 2vw, 1rem); }
tr { border-bottom: 1px solid #ffffff26; }
th, td { padding: 1rem 0; font-weight: 450; }
td, th:not(:first-child) { text-align: right; }
thead { color: #bbb; }
</style>
