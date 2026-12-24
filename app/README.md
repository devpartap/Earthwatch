# EarthWatch frontend

The Nuxt frontend sends each new investigation to the [FastAPI preview](../core/README.md#anonymous-fastapi-preview). It displays the proposed comparison and centers the globe on the returned map target, or shows the reason a request is unsupported. After preview, you can measure visible water on one date. Annual ranking is planned.

With Node.js 22.22.3 or 24.15.0 and pnpm installed, run these commands from `app/`.

```sh
pnpm install --frozen-lockfile
pnpm dev
```

Start the Python preview for chat. The frontend defaults to `http://127.0.0.1:8000`. To change it, copy `.env.example` to `.env` in this directory, edit `NUXT_PUBLIC_API_BASE` and restart Nuxt. For a built Node server, set the variable in the server environment. Use a browser-accessible URL and keep provider keys in Python.

Open [localhost:3000](http://localhost:3000). Drag the globe to rotate it and scroll or pinch to zoom. Focus the globe and press Space to pause or resume rotation. Before measurement, submitting another question replaces the active preview. After measurement the composer accepts follow-ups. Press Escape or select EarthWatch to cancel and return home.

To build and preview locally, run

```sh
pnpm build
pnpm preview
```

## Destination map

After a location resolves, the browser loads MapLibre GL JS and requests the destination viewport from [OpenFreeMap](https://openfreemap.org/quick_start/). Tile requests reveal the viewed area to the map provider. The question and geocoding stay with the Python API. The globe flies while the destination map loads. The globe hands off to the first styled map frame without waiting for all imagery tiles or a region suggestion. If the region is still pending after landing, the marker pulses until the square arrives or the preview ends. The outline draws in after landing. Reduced motion skips the animation. If loading fails or takes longer than 15 seconds, the globe remains available.

Pan or use the zoom controls to explore. The marker shows the returned camera point. Switch between **Map** ([OpenStreetMap](https://www.openstreetmap.org/copyright) via OpenMapTiles) and **Earth** without changing the camera. Earth opens by default. The browser requests [EOX Maps](https://maps.eox.at/) imagery alongside the street map during the flight. If imagery fails or takes longer than 10 seconds, the street map appears instead. Select Earth to retry. Both views provide context only. The marker does not establish a study boundary.

Nuxt requests `include_region: true`. Drag inside the suggested square to move it or drag a corner to resize. Keyboard users can focus the square or a corner and use the arrow keys, with Shift for larger steps. Reset restores the suggestion. The server can optionally set a side limit with `MAX_BBOX_KM`. Both report headers show the selected grid in metres, with an overview warning for coarser scans. Confirm area locks the selection until you edit, reset or submit another question. For a single water question, confirmation starts measurement. Give a date in chat or omit it for the clearest shortlisted view from the last three months. **Change date** opens the manual picker while keeping the current observation and chat available. Choose **Cancel** to return to the result or **Last 3 months** to search the same square again. Try 14 May 2024 near Dal Lake. If a date has no compatible scene, select one of the suggested acquisitions when available and measure again. During a pending observation, an illustrated orbital pass follows a diagonal track while an imaging swath crosses the selected square. The panel follows archive search, imagery download and measurement using server events. The MB counter includes catalogue and imagery transfers. The status panel identifies the Sentinel-2 L2A archive, requested B02, B03, B04 and B08 bands, and SCL quality mask. Reduced motion shows a stationary satellite and imaging swath. Editing, resetting or leaving discards that request in the browser. Python may still finish a read.

The chat reply includes the observation controls, data quality and source. Ask “How much was excluded?”, “Show NDWI” or “What about 14 May 2024?” History keeps conversations, dated observations and their preview layers in IndexedDB. Changing the study square after a completed report starts a separate entry. A new place requires confirmation of a new square.

### Observation map

Ask for water, green cover or both in chat, then confirm the square. Switch between **True Colour**, **NDWI**, **NDVI** and the mask as available. Orange marks conflicting detections in combined mode. The date above the measurement belongs to the observation. The background Map and Earth views are independent. Adjust opacity or use the eye to compare with the background. The download button saves the original projected JPEG preview (quality 90) for the active layer. Open **Technical details** for the timestamp, scene link, pixel counts and method. Collapse the panel for a larger map or use the focus button to fit the square again.

The client loads Proj4js on demand and inverse-maps Web Mercator display pixels to the returned UTM grid using the EPSG code, affine transform and sampling stride. It interpolates projected coordinates on a 32-pixel mesh and samples the nearest original preview cell. The static MapLibre canvas sources share that alignment. The display is approximate, especially for subsampled previews. Python alone measures full-resolution pixels. [Results and limitations](../core/README.md#one-water-observation) apply to the square.

Earth uses the [EOX Sentinel-2 cloudless 2025 mosaic](https://tiles.maps.eox.at/wmts/1.0.0/WMTSCapabilities.xml), which contains modified Copernicus Sentinel data 2025. It combines observations from different dates and is independent of the question’s time range. The imagery is licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Commercial use requires a separate agreement or a different source.

## Diagnostics

Filter the browser console for `EarthWatch:preflight`, `EarthWatch:map` or `EarthWatch:globe`. Consola logs request lifecycle events in development and limits production logs to warnings and errors. Logs exclude questions, coordinates and response bodies. A preview times out after 55 seconds. Retry by submitting a new question.

## Preflight verification

The production build passed `pnpm build`. In Chromium with mocked SSE, the WebGL camera centered on Dal Lake and Chilika Lake. India-only, drought-cause and time-range refusals preserved the camera position. Additional checks covered split frames and UTF-8 characters, cached attribution, request replacement, reset, reduced motion, HTTP 422, network failure and early stream closure. Error checks also covered HTTP 503, malformed events, incorrect content type, a timeout with an accelerated timer and simulated WebGL context loss. The destination map checks used mocked preflight responses and live OpenFreeMap tiles. Blocking the map service kept the globe available. Desktop Dal Lake and mobile Chilika Lake views, zoom controls and return home were verified. Live EOX imagery opened by default. Switching views preserved the marker position on both screens. Blocking imagery requests restored the street map and a retry succeeded.

The square editor was checked in Chromium with a local MapLibre style and chunked mock SSE. The desktop case supplied the region before landing. The touch case delivered it after landing. Checks covered dragging, resizing, pan and zoom anchoring, the square size limit, confirmation without another request, reset, stale events and a three-event preview. A separate Chromium check held imagery tiles and the suggested region back during landing, then verified the outline animation, reduced motion, confirmation at 100,000 metres and rejection at 100,001 metres. Run `node --experimental-strip-types tests/square.test.mjs` to check WGS84 dimensions and opposite-corner anchoring offline.

## Observation verification

Run `node --experimental-strip-types --test tests/*.test.mjs` for square geometry and raster alignment checks against Rasterio reference points. The production build was tested in Chromium at 1200 × 820 and 390 × 820 with a simulated preflight and replayed Python responses fetched from Earth Search. The 10 km Dal Lake square on 14 May 2024 returned 12.7743 km² candidate water, 97.93% usable and 2.0678 km² excluded. Tests covered an oversized edit, the missing 13 May acquisition, choosing 14 May, all layers, opacity, visibility, PNG download, details, collapse, editing during processing, reset and Escape. A 1280 × 820 check used live OpenFreeMap and EOX backgrounds.

The previous satellite sweep was verified in Chromium at 1200 × 820 and 390 × 820 with delayed replayed observation responses. Checks covered the band labels, motion, reduced motion, removal on success and failure, and date retries.

## Imagery

The scanning spacecraft is an original rendered model inspired by the [Sentinel-2 spacecraft](https://www.esa.int/de/articles/about-us/directorates/operations/sentinel-2-operations) and its [push-broom imaging instrument](https://www.esa.int/articles/about-us/directorates/earth-observation-programmes/copernicus/sentinel-2/instrument). The animation illustrates archive retrieval, with the footprint and trajectory used as visual indicators.

The globe uses illustrative imagery and simulated lighting. The day, cloud and night maps come from [Solar System Scope](https://www.solarsystemscope.com/textures/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The night map is a 2048 × 1024 JPEG used to simulate city lights. City lights are off by default. Set `showCityLights` to `true` in `app/components/renderer.ts` to enable them. The day and cloud maps were resized to 4096 × 2048 and encoded as JPEG and WebP. A static rendering appears when WebGL 2 is unavailable.

On 22 December 2026, Chromium connected the built Nuxt app to the live Python API with simulated background tiles. An undated Bhatsa query returned the 12 December acquisition for the suggested 14.925 km square. Opening and cancelling the picker preserved the result. “Show me the water mask” switched the map through the live follow-up endpoint. Desktop and phone-sized replay checks also verified an exact-date query followed by **Last 3 months** on the same square.

For annual questions confirm the square, then read the annual summary and quarterly line chart. Select a quarter for dates, matched areas and the change between the first and last years. Expand the method and a quarter for scene IDs and rejected candidates. Cancel pauses the stream. Resume reuses the checkpoint while the panel stays mounted. The SVG satellite follows a diagonal route with a trailing grid. Reduced motion keeps it still. The scan illustrates processing and does not indicate a live orbit.

## Search and sharing

Set `NUXT_PUBLIC_SITE_URL` to the public HTTPS origin of the frontend in the Node server environment. Canonical links, social previews, `/robots.txt` and `/sitemap.xml` use this origin. Without it the server uses the request origin, which can be internal behind a proxy. For static hosting set both public variables before running `pnpm generate`. Check the sitemap on the deployed domain before submitting it to search engines.

## Firebase deployment

Install dependencies with pnpm, sign in with the Firebase CLI and run
`pnpm run deploy` from `app/`. This targets [earthwatch-61f71](https://earthwatch-61f71.web.app)
and deploys Hosting and the Node 22 Gen 2 function `server` in Mumbai.
The canonical origin for page metadata, social images, robots.txt and the sitemap is `https://earthwatch.site`. Connect the apex domain in Firebase Hosting. The default Firebase domains remain allowed for API requests.
Keep local NUXT_PUBLIC overrides unset for deployment.
Vue is bundled because Firebase excludes node_modules from uploads.
The script moves the trimmed Functions SDK out of Nitro's output so the CLI
discovers the function through the complete SDK installed by pnpm.

Hosting caches hashed assets and rewrites page requests to Nitro.
For long requests the browser calls the function URL directly. Its public
POST routes use the earthwatch-web service account to invoke the private
earthwatch-core service in asia-south1. Grant that identity roles/run.invoker
on that service only. No service account key is required.

The function scales to zero with a two-instance maximum. Requests, builds,
artifact storage, outbound traffic and upstream API usage can incur charges.
The Mumbai Functions artifact repository has a seven-day cleanup policy.
The public routes allow anonymous use and CORS does not enforce a spending cap.
To roll back both components, redeploy a known good commit. For teardown,
disable Hosting, delete the server function and revoke its Cloud Run invoker grant.
