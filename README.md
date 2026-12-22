# EarthWatch

EarthWatch explores changes in surface water using satellite imagery. The [Python prototype](core/EarthWatch.py) analyses one February 2024 Sentinel-2 observation near Bhatsa Reservoir in Maharashtra, India. The [Nuxt frontend](app/) features a rotating WebGL globe and a question box. For annual requests, the FastAPI preview checks Sentinel-2 scene availability by quarter at a map point for water and green-cover questions about lakes, reservoirs, cities, districts, forests and parks. It returns a proposed analysis and coordinates. Nuxt requests a suggested square with `include_region: true`.

Ask “How much open water is in Bhatsa Reservoir?” and confirm the editable square. EarthWatch searches the last three months, checks local quality in up to six low-cloud scenes and replies with [one Sentinel-2 observation](core/README.md#one-water-observation). The 22 December 2026 search for a 10 km square at 19.548° N, 73.431° E selected [12 December](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_43QCB_20261212_0_L2A) with 18.4792 km² of candidate open water and 99.96% usable coverage. Ask “Why this date?”, “Show the water mask” or “What about 6 February 2024?” in the same chat. Reset or reload clears the session.

Coastal squares near India are supported when they do not overlap foreign land. A 10 km Vembanad square centred at 9.6° N, 76.4° E selected the [23 November 2026 scene](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_43PFL_20261123_0_L2A) during a recent search, with 57.1317 km² of candidate water and 95.52% usable coverage. Measurements include any coastal water within the square.

You can also give a specific UTC day. For a 10 km square centred at 34.09722° N, 74.86278° E near Dal Lake on 14 May 2024, the provisional mask found 12.7743 km² of candidate water with 97.93% usable coverage. This includes nearby water in the square. Switch between the aligned [true colour, NDWI and water mask overlays](app/README.md#observation-map) and inspect coverage, exclusions and scene provenance. See the [feature checklist](core/features.md). The browser displays the proposed comparison, loads an interactive OpenStreetMap view from OpenFreeMap and zooms from the globe to the map target. The default Earth view displays a 2025 Sentinel-2 mosaic for context under the [EOX noncommercial imagery terms](app/README.md#destination-map). Confirming an annual water question starts a [provisional quarterly comparison](plan/analysis.md#quarterly-square-history). The report opens beside the map on desktop. A line per year shows quarterly water area, with gaps for missing quarters. Select a quarter to compare observation dates and areas. The report opens on the largest absolute change between the first and last years when there is a unique leader. Expand the method for dated scene evidence and shared coverage. Cancel and resume in the same panel while the server checkpoint remains available. Vegetation remains a preview.

## Local development

Open `core/` in PyCharm and `app/` in WebStorm, or open the repository root to work across both. Both projects share the root Git repository and active branch. Select `core/.venv/bin/python` as the Python interpreter after syncing.

Run each block from the repository root in a separate terminal.

### [Python prototype](core/README.md)

```sh
cd core
uv sync --locked
uv run EarthWatch.py
```

The script downloads imagery through Earth Search and writes `core/export/images/bhatsa.png`. For scene `S2A_43QCB_20240206_0_L2A` on 6 February 2024, the provisional NDWI > 0 mask identified 16.58 km² of candidate water with 97.15% usable coverage in a 10 × 10 km window covering part of the reservoir.

Run `uv run EarthWatch.py --mndwi` from `core/` to add a 20 m B11 water index preview in `core/export/images/bhatsa-mndwi.png`. The experimental layer does not affect the NDWI estimate.

### [FastAPI preview](core/README.md)

```sh
cd core
uv sync --locked
uv run uvicorn api:app --app-dir src --reload
```

See [API docs](http://127.0.0.1:8000/docs). Set `GOOGLE_API_KEY` in `core/.env` before startup. Set `INVESTIGATION_TIMEOUT_SECONDS` there for the imagery time budget (default 180 seconds). Set `MAX_BBOX_KM` there to control the maximum square side (1–100 km, default 100). Single-tile coverage and the 500 MB read budget can require a smaller area. The backend selects a Gemini or Gemma text model using local quota counters and can try up to three models per question. Search and analysis default to India. Set `INDIA_ONLY=false` in `core/.env` and restart FastAPI to enable worldwide search, single observations and quarterly histories wherever compatible imagery is available. Try “surinsar lake jammu water cover area” or “When was Dal Lake the driest?” Try “Delhi green cover since 2021” or “Gir Forest water cover area” for regional previews. Annual previews require catalogue coverage in every requested quarter. Single observations check imagery after area confirmation. New place names use [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) with a process-local cache and a one-request-per-second limit. Run one server process. See [preview limits](core/README.md#anonymous-fastapi-preview).

### [Nuxt frontend](app/README.md)

```sh
cd app
pnpm install --frozen-lockfile
pnpm dev
```

Open [localhost:3000](http://localhost:3000). Start the FastAPI preview above to ask questions. The browser connects to `http://127.0.0.1:8000` by default. Override `NUXT_PUBLIC_API_BASE` in `app/.env` and restart Nuxt to change it. See the [frontend README](app/README.md) for controls and imagery credits.

Contains modified Copernicus Sentinel data (2024, 2026).

## Live quarterly check

A 1 km square centred at 34.09722° N, 74.86278° E near Dal Lake shared 9,999 usable 10 m cells across eight Sentinel-2 L2A samples. Provisional mean candidate water was 0.855225 km² in 2023 and 0.820375 km² in 2024. This small test square cannot establish a lake-wide minimum or drought. The Python check took 69 seconds and counted 59.6 MB before the full-coverage early exit was added. See the [method and limitations](plan/analysis.md#quarterly-square-history).

| UTC acquisition | Earth Search scene | Matched water (km²) |
| --- | --- | ---: |
| 2023-02-24 | [S2A_43SDT_20230224_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_43SDT_20230224_0_L2A) | 0.9578 |
| 2023-05-10 | [S2B_43SDT_20230510_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20230510_0_L2A) | 0.9509 |
| 2023-09-27 | [S2B_43SDT_20230927_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20230927_0_L2A) | 0.7580 |
| 2023-10-12 | [S2A_43SDT_20231012_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_43SDT_20231012_0_L2A) | 0.7542 |
| 2024-02-14 | [S2B_43SDT_20240214_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20240214_0_L2A) | 0.9585 |
| 2024-04-09 | [S2A_43SDT_20240409_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_43SDT_20240409_0_L2A) | 0.9078 |
| 2024-09-16 | [S2A_43SDT_20240916_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_43SDT_20240916_0_L2A) | 0.6802 |
| 2024-11-20 | [S2B_43SDT_20241120_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20241120_0_L2A) | 0.7350 |
