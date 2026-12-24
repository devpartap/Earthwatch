# EarthWatch

EarthWatch explores changes in visible water and green cover using satellite imagery. The [Python prototype](core/EarthWatch.py) analyses one February 2024 Sentinel-2 observation near Bhatsa Reservoir in Maharashtra, India. The [Nuxt frontend](app/) features a rotating WebGL globe and a question box. For annual requests, the FastAPI preview checks Sentinel-2 scene availability by quarter at a map point for water and green-cover questions about lakes, reservoirs, cities, districts, forests and parks. It returns a proposed analysis and coordinates. Nuxt requests a suggested square with `include_region: true`.

Ask “How much open water is in Bhatsa Reservoir?” and confirm the editable square. EarthWatch searches the last three months, checks local quality in up to six low-cloud passes and replies with [one Sentinel-2 observation](core/README.md#one-water-observation). The 22 December 2026 search for a 10 km square at 19.548° N, 73.431° E selected [12 December](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_43QCB_20261212_0_L2A) with 18.4792 km² of candidate open water and 99.96% usable coverage. Ask “Why this date?”, “Show the water mask” or “What about 6 February 2024?” in the same chat. Reset or reload clears the session.

Coastal squares near India are supported when they do not overlap foreign land. A 10 km Vembanad square centred at 9.6° N, 76.4° E selected the [23 November 2026 scene](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_43PFL_20261123_0_L2A) during a recent search, with 57.1317 km² of candidate water and 95.52% usable coverage. Measurements include any coastal water within the square.

You can also give a specific UTC day. For a 10 km square centred at 34.09722° N, 74.86278° E near Dal Lake on 14 May 2024, the provisional mask found 12.7743 km² of candidate water with 97.93% usable coverage. This includes nearby water in the square. Switch between the aligned [true colour, NDWI and water mask overlays](app/README.md#observation-map) and inspect coverage, exclusions and scene provenance. See the [feature checklist](core/features.md). The browser displays the proposed comparison, loads an interactive OpenStreetMap view from OpenFreeMap and zooms from the globe to the map target. The default Earth view displays a 2025 Sentinel-2 mosaic for context under the [EOX noncommercial imagery terms](app/README.md#destination-map). Confirming an annual water question starts a [provisional quarterly comparison](plan/analysis.md#quarterly-square-history). The report opens beside the map on desktop. A line per year shows quarterly water area, with gaps for missing quarters. Select a quarter to compare observation dates and areas. The report opens on the largest absolute change between the first and last years when there is a unique leader. The report uses the largest set of matched quarters sharing at least 80% of the square. It explains exclusions and displays cumulative Sentinel-2 imagery and catalogue downloads. Expand Info for limitations, dated scene evidence and shared coverage. For multi-year reports, imagery from the first and last years loads sequentially for matched quarters, starting with the selected one. Drag the divider between dated RGB, NDVI or mask previews. Water analyses also offer NDWI. Each date shows its own usable pixels. Previews use the remaining investigation budget and are saved with the report in this browser. Cancel and resume in the same panel while the server checkpoint remains available.

“Mumbai vegetation in 2024 vs in 2020” checks eight quarters across those two years. “Mumbai vegetation from 2020 to 2024” checks all 20 quarters. The results cover the confirmed square. Two-year histories pair dates by calendar proximity and low, similar tile cloud cover. The preferred gap is at most seven days and the maximum is 15. The report shows the analysis resolution beside the download counter. All dates use the same projected grid. Other histories select dates independently.

Try “Compare water and vegetation near Dal Lake from 2023 to 2024”. Your question determines whether EarthWatch measures water, green cover or both in the confirmed square. Single observations include aligned true colour, index and classification layers. Combined histories show both areas, quarterly water-to-green ratios and first-to-last-year transition maps. NDVI above 0.3 is a provisional greenness rule awaiting independent seasonal validation. Vegetation can obscure water.

A live combined run on [14 May 2024](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20240514_0_L2A) for a **1 km square** at 34.09722° N, 74.86278° E measured 0.6949 km² candidate water and 0.1852 km² candidate green cover (ratio 3.75). Of 9,999 cells, four were excluded and none met both rules. Contains modified Copernicus Sentinel data (2024) via Earth Search.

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

Open **History** to search, pin, rename, delete or continue an investigation. Refresh restores the active investigation. A fresh visit starts on the globe. Clearing site data removes saved history. Opening saved evidence does not repeat the analysis. Background maps still use network access.

See [API docs](http://127.0.0.1:8000/docs). Set `GOOGLE_API_KEY` in `core/.env` before startup. Set `INVESTIGATION_TIMEOUT_SECONDS` there for the imagery time budget (default 180 seconds). Leave `MAX_BBOX_KM` unset for automatic sizing or set a positive whole-kilometre side limit. EarthWatch chooses a 10–320 m grid by projected extent, band count and observations with a 350 MB target. Available overviews, aligned coverage in one UTM zone, catalogue size, time and the 500 MB read budget can still require a smaller area. The backend selects a Gemini or Gemma text model using local quota counters and can try up to three models per question. Search and analysis default to India. Set `INDIA_ONLY=false` in `core/.env` and restart FastAPI to enable worldwide search, single observations and quarterly histories wherever compatible imagery is available. Try “surinsar lake jammu water cover area” or “When was Dal Lake the driest?” Try “Delhi green cover since 2021” or “Gir Forest water cover area” for regional previews. Annual previews require catalogue coverage in every requested quarter. Single observations check imagery after area confirmation. New place names use [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) with a process-local cache and a one-request-per-second limit. Run one server process. See [preview limits](core/README.md#anonymous-fastapi-preview).

### [Nuxt frontend](app/README.md)

[EarthWatch](https://earthwatch.site) · [Firebase URL](https://earthwatch-61f71.web.app) · [Firebase deployment and rollback](app/README.md#firebase-deployment)

```sh
cd app
pnpm install --frozen-lockfile
pnpm dev
```

Open [localhost:3000](http://localhost:3000). Start the FastAPI preview above to ask questions. The browser connects to `http://127.0.0.1:8000` by default. Override `NUXT_PUBLIC_API_BASE` in `app/.env` and restart Nuxt to change it. See the [frontend README](app/README.md) for controls and imagery credits.

Contains modified Copernicus Sentinel data (2024, 2026).

## Live quarterly check

A 1 km square centred at 34.09722° N, 74.86278° E near Dal Lake shared 9,999 usable 10 m cells across eight Sentinel-2 L2A samples. Provisional mean candidate water was 0.855225 km² in 2023 and 0.820375 km² in 2024. This small test square cannot establish a lake-wide minimum or drought. The Python check took 69 seconds and counted 59.6 MB before the full-coverage early exit was added. See the [method and limitations](plan/analysis.md#quarterly-square-history).

A combined rerun read 55.8 MB and reproduced all eight water areas with no conflicting cells. Between the Q3 samples on 27 September 2023 and 16 September 2024, 508 cells (0.0508 km², 6.70% of earlier candidate water) changed from visible water to green cover. These observations cannot establish permanent change. Contains modified Copernicus Sentinel data (2023–2024) via Earth Search.

| UTC acquisition | Earth Search scene | Matched water (km²) | Matched green cover (km²) |
| --- | --- | ---: | ---: |
| 2023-02-24 | [S2A_43SDT_20230224_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_43SDT_20230224_0_L2A) | 0.9578 | 0.0066 |
| 2023-05-10 | [S2B_43SDT_20230510_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20230510_0_L2A) | 0.9509 | 0.0413 |
| 2023-09-27 | [S2B_43SDT_20230927_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20230927_0_L2A) | 0.7580 | 0.1676 |
| 2023-10-12 | [S2A_43SDT_20231012_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_43SDT_20231012_0_L2A) | 0.7542 | 0.1756 |
| 2024-02-14 | [S2B_43SDT_20240214_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20240214_0_L2A) | 0.9585 | 0.0037 |
| 2024-04-09 | [S2A_43SDT_20240409_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_43SDT_20240409_0_L2A) | 0.9078 | 0.0519 |
| 2024-09-16 | [S2A_43SDT_20240916_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_43SDT_20240916_0_L2A) | 0.6802 | 0.2718 |
| 2024-11-20 | [S2B_43SDT_20241120_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20241120_0_L2A) | 0.7350 | 0.0791 |

### Exploring the selected square

Switch reports between km² and hectares. Single views show each class as a share of usable area. In a history, select a quarter to see gross gains, losses and net change from the first to last year on shared pixels. Expand the quadrant breakdown for local changes. In water and combined histories, open **Water frequency** and select a pixel to inspect detections and usable views across all selected observations. Large previews sample the grid at the displayed spacing.

### Experimental B11 layers

For a single observation, enable **Experimental B11 layers** before confirming the square. Compare MNDWI with NDWI at the reported B11 resolution or inspect NDMI on provisional green cells. These exploratory signals need independent validation. Switch between NDBI, BSI and true colour to inspect possible confusion between built surfaces and exposed soil. Both indices use the same clear 20 m Sentinel-2 cells. The overlap count uses values above zero for both indices. Independent [seasonal validation](core/README.md#seasonal-land-index-checks) is pending, so EarthWatch reports no urban growth.
