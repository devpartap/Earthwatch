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

After a location resolves, the browser loads MapLibre GL JS and requests the destination viewport from [OpenFreeMap](https://openfreemap.org/quick_start/). Tile requests reveal the viewed area to the map provider. The question and geocoding stay with the Python API. The globe waits for the initial map to finish rendering before flying to the target and zooming into the interactive map. Reduced motion skips the animation. If loading fails or takes longer than 15 seconds, the globe remains available.

Pan or use the zoom controls to explore. The marker shows the returned camera point. Switch between **Map** ([OpenStreetMap](https://www.openstreetmap.org/copyright) via OpenMapTiles) and **Earth** without changing the camera. Earth opens by default. The browser requests [EOX Maps](https://maps.eox.at/) imagery alongside the street map before the flight. If imagery fails or takes longer than 10 seconds, the street map appears instead. Select Earth to retry. Both views provide context only. The marker does not establish a study boundary.

Earth uses the [EOX Sentinel-2 cloudless 2025 mosaic](https://tiles.maps.eox.at/wmts/1.0.0/WMTSCapabilities.xml), which contains modified Copernicus Sentinel data 2025. It combines observations from different dates and is independent of the question’s time range. The imagery is licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Commercial use requires a separate agreement or a different source.

## Diagnostics

Filter the browser console for `EarthWatch:preflight`, `EarthWatch:map` or `EarthWatch:globe`. Consola logs request lifecycle events in development and limits production logs to warnings and errors. Logs exclude questions, coordinates and response bodies. A preview times out after 45 seconds. Retry by submitting a new question.

## Preflight verification

The production build passed `pnpm build`. In Chromium with mocked SSE, the WebGL camera centered on Dal Lake and Chilika Lake. India-only, drought-cause and time-range refusals preserved the camera position. Additional checks covered split frames and UTF-8 characters, cached attribution, request replacement, reset, reduced motion, HTTP 422, network failure and early stream closure. Error checks also covered HTTP 503, malformed events, incorrect content type, a timeout with an accelerated timer and simulated WebGL context loss. The destination map checks used mocked preflight responses and live OpenFreeMap tiles. Delaying tiles held the camera in place until rendering finished. Blocking the map service kept the globe available. Desktop Dal Lake and mobile Chilika Lake views, zoom controls and return home were verified. Live EOX imagery opened by default. Switching views preserved the marker position on both screens. Blocking imagery requests restored the street map and a retry succeeded.

## Imagery

The globe uses illustrative imagery and simulated lighting. The day and cloud maps come from [Solar System Scope](https://www.solarsystemscope.com/textures/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They were resized to 4096 × 2048 and encoded as JPEG and WebP. A static rendering appears when WebGL 2 is unavailable.
