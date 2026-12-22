# EarthWatch frontend

The Nuxt frontend sends each submitted question to the [FastAPI preview](../core/README.md#anonymous-fastapi-preview). It displays the proposed comparison and centers the globe on the returned map target, or shows the reason a request is unsupported. The preview does not analyse imagery or rank years.

With Node.js 22.22.3 or 24.15.0 and pnpm installed, run these commands from `app/`.

```sh
pnpm install --frozen-lockfile
pnpm dev
```

Start the Python preview for chat. The frontend defaults to `http://127.0.0.1:8000`. To change it, copy `.env.example` to `.env` in this directory, edit `NUXT_PUBLIC_API_BASE` and restart Nuxt. For a built Node server, set the variable in the server environment. Use a browser-accessible URL and keep provider keys in Python.

Open [localhost:3000](http://localhost:3000). Drag the globe to rotate it and scroll or pinch to zoom. Focus the globe and press Space to pause or resume rotation. Submitting another question replaces the active preview. Press Escape or select EarthWatch to cancel and return home.

To build and preview locally, run

```sh
pnpm build
pnpm preview
```

## Destination map

After a location resolves, the browser loads MapLibre GL JS and requests the destination viewport from [OpenFreeMap](https://openfreemap.org/quick_start/). Tile requests reveal the viewed area to the map provider. The question and geocoding stay with the Python API. The globe flies while the destination map loads. The globe hands off to the first styled map frame without waiting for all imagery tiles or a region suggestion. If the region is still pending after landing, the marker pulses until the square arrives or the preview ends. The outline draws in after landing. Reduced motion skips the animation. If loading fails or takes longer than 15 seconds, the globe remains available.

Pan or use the zoom controls to explore. The marker shows the returned camera point. Switch between **Map** ([OpenStreetMap](https://www.openstreetmap.org/copyright) via OpenMapTiles) and **Earth** without changing the camera. Earth opens by default. The browser requests [EOX Maps](https://maps.eox.at/) imagery alongside the street map during the flight. If imagery fails or takes longer than 10 seconds, the street map appears instead. Select Earth to retry. Both views provide context only. The marker does not establish a study boundary.

Nuxt requests `include_region: true`. Drag inside the suggested square to move it or drag a corner to resize. Keyboard users can focus the square or a corner and use the arrow keys, with Shift for larger steps. Reset restores the suggestion. Reduce oversized squares to 100 km per side or less. Confirm area locks the selection in this preview until you edit, reset or submit another question. Confirmation does not start satellite analysis.

Earth uses the [EOX Sentinel-2 cloudless 2025 mosaic](https://tiles.maps.eox.at/wmts/1.0.0/WMTSCapabilities.xml), which contains modified Copernicus Sentinel data 2025. It combines observations from different dates and is independent of the question’s time range. The imagery is licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Commercial use requires a separate agreement or a different source.

## Diagnostics

Filter the browser console for `EarthWatch:preflight`, `EarthWatch:map` or `EarthWatch:globe`. Consola logs request lifecycle events in development and limits production logs to warnings and errors. Logs exclude questions, coordinates and response bodies. A preview times out after 55 seconds. Retry by submitting a new question.

## Preflight verification

The production build passed `pnpm build`. In Chromium with mocked SSE, the WebGL camera centered on Dal Lake and Chilika Lake. India-only, drought-cause and time-range refusals preserved the camera position. Additional checks covered split frames and UTF-8 characters, cached attribution, request replacement, reset, reduced motion, HTTP 422, network failure and early stream closure. Error checks also covered HTTP 503, malformed events, incorrect content type, a timeout with an accelerated timer and simulated WebGL context loss. The destination map checks used mocked preflight responses and live OpenFreeMap tiles. Blocking the map service kept the globe available. Desktop Dal Lake and mobile Chilika Lake views, zoom controls and return home were verified. Live EOX imagery opened by default. Switching views preserved the marker position on both screens. Blocking imagery requests restored the street map and a retry succeeded.

The square editor was checked in Chromium with a local MapLibre style and chunked mock SSE. The desktop case supplied the region before landing. The touch case delivered it after landing. Checks covered dragging, resizing, pan and zoom anchoring, the square size limit, confirmation without another request, reset, stale events and a three-event preview. A separate Chromium check held imagery tiles and the suggested region back during landing, then verified the outline animation, reduced motion, confirmation at 100,000 metres and rejection at 100,001 metres. Run `node --experimental-strip-types tests/square.test.mjs` to check WGS84 dimensions and opposite-corner anchoring offline.

## Imagery

The globe uses illustrative imagery and simulated lighting. The day and cloud maps come from [Solar System Scope](https://www.solarsystemscope.com/textures/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They were resized to 4096 × 2048 and encoded as JPEG and WebP. A static rendering appears when WebGL 2 is unavailable.
