# EarthWatch Python prototype

**Work in progress.** EarthWatch explores how satellite imagery can help track changes in reservoir surface water. The original prototype analyses one Bhatsa observation. The [observation API](#one-water-observation) measures candidate water in a confirmed square on a requested day or a recent clear acquisition. See [features](features.md) for progress.

## Run locally

With [uv](https://docs.astral.sh/uv/) installed and an internet connection, run these commands from `core/`.

```sh
uv sync --locked
uv run EarthWatch.py
```

The script uses Python 3.12 and retrieves Sentinel-2 Level-2A imagery through [Earth Search](https://earth-search.aws.element84.com/v1). It saves a true-colour view, a vegetation index (NDVI), and a water index (NDWI) side by side in `export/images/bhatsa.png`.

The printed water estimate counts usable pixels with NDWI above zero. The 10 × 10 km study area covers only part of the reservoir, so the estimate applies only to that window.

Run `uv run EarthWatch.py --mndwi` to fetch B11 (SWIR1) and save an experimental fourth panel in `export/images/bhatsa-mndwi.png`. The script averages four valid green pixels per 20 m B11 cell. Both runs use NDWI for the printed area.

Contains modified Copernicus Sentinel data (2024).

## Anonymous FastAPI preview

Set the server variables in the ignored `core/.env` or the process environment. Restart after edits. Environment variables take precedence.

```dotenv
GOOGLE_API_KEY=your_key_here
INDIA_ONLY=true
# Optional deployment limit in whole kilometres
# MAX_BBOX_KM=10
INVESTIGATION_TIMEOUT_SECONDS=180
LOG_LEVEL=INFO
```

From `core/`, run `uv sync --locked`, then `uv run uvicorn api:app --app-dir src --reload`. Check [health](http://127.0.0.1:8000/healthz) and [OpenAPI](http://127.0.0.1:8000/docs). Run offline tests with `uv run --locked --offline pytest -q` after syncing.

```sh
curl -N http://127.0.0.1:8000/api/v1/investigations \
  -H 'Content-Type: application/json' \
  -d '{"question":"In what year after 2020 was Dal Lake the driest?"}'
```

Send a question (1–500 trimmed characters) and optionally `"include_region": true`. Invalid bodies return HTTP 422. Only a resolved target returns HTTP 200 with an SSE stream with one JSON object per data field. Use a streaming POST via fetch from Nuxt on localhost port 3000. Parse complete SSE frames across network chunks and dispatch on `type`.

| Type | Meaning |
| --- | --- |
| `scope_checked` | Metric and `analysis` with `observation` (recent or YYYY-MM-DD) for single views, or objective, inclusive first_year, last_year and quarters for annual previews |
| `location_resolved` | Camera target with name, latitude and longitude in decimal degrees. Nominatim results also have `attribution` and `cached` |
| `region_suggested` | Only when requested. Editable square with centre, edge length and bounds |
| `preview_complete` | Terminal message explaining the limits of this preview |

Example SSE frame for a manual starting square, rounded for display. Each frame ends with a blank line.

```text
data: {"type":"region_suggested","latitude":34.09722,"longitude":74.86278,"side_meters":10000,"max_side_km":100,"bounds":{"south":34.05214,"north":34.14230,"west":74.80860,"east":74.91696},"source":"fallback","requires_resize":false}

```

Start the flight on `location_resolved`. For new places reuse the search bounds. For registry targets the server allows six seconds for a Nominatim lookup after sending the location. A unique matching extent containing the camera point yields `source: "nominatim"` with `attribution` and `cached`. Centre the square on the bounds and pad the longer dimension by 10% at each end using local WGS84 metres per degree. Coordinates are decimal degrees. Map extents may be approximate. Missing or unsuitable bounds yield a 10 km fallback centred on the camera point. Above `max_side_km` per side, `requires_resize` is true. The separate observation request validates the edited square before retrieval.

For a valid body that cannot start a preview, the response is JSON with `type: "unsupported"` and a user-facing `message`. HTTP 422 covers scope, date and location refusals, 429 indicates local quota exhaustion, 503 indicates configuration or provider failure and 500 indicates unexpected errors.

Ask about visible water area or green vegetation cover in one lake, reservoir, city, district, forest or park. “Gir Forest water cover area” starts a recent search after square confirmation. A single explicit date also bypasses quarterly checks. Minimum-year and change questions default to 2021 through the last complete year. Green cover uses provisional NDVI > 0.3. Greenness alone cannot establish forest loss.

For annual previews choose up to six consecutive complete calendar years (24 quarters). The [Earth Search Sentinel-2 L2A collection](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a) starts in June 2015, so the first eligible full year is 2016. Actual availability varies by place. The server sends the resolved point and dates to [Earth Search](src/satellite/catalogue.py) and checks scene timestamps for every requested quarter. A missing quarter returns 422. A failed or inconclusive search returns 503. Each search has 15 seconds for up to four pages of 1,000 records, including one retry of the affected page if the connection fails or times out. No image pixels are downloaded. The point check cannot establish clear views or coverage of the whole area.

Each valid question within quota goes to a Gemini or Gemma text model via LangChain. Pydantic checks the response schema. Python checks the requested objective, years, country and named camera target. Missing credentials or exhausted fallback options stop the preview. Offline tests use a fake model.

Set `INDIA_ONLY=false` and restart FastAPI for worldwide search, single observations and quarterly histories. Missing or invalid values keep the India restriction. Try “When was Lake Tahoe driest?” to check both modes.

The stream has no replay or stored history.

The Dal Lake camera point comes from the [joint committee report, section 8](https://www.greentribunal.gov.in/sites/default/files/news_updates/REPORT%20BY%20JOINT%20COMMITTEE%20IN%20OA%20NO.%20351-2019%20%28RAJA%20MUZAFFAR%20BHAT%20VS%20STATE%20OF%20JAMMU%20AND%20KASHMIR%20%26%20ORS%29.pdf#page=153). Surinsar and Mansar use the [National Wetland Atlas for Jammu and Kashmir](https://vedas.sac.gov.in/content/vcms/downloads/atlas/Wetlands/NWIA_Jammu_and_Kashmir_Atlas.pdf#page=146). Bhatsa uses the observation centre in EarthWatch.py. The approximate Lake Tahoe point comes from the [ASTER Users Handbook, section 11.2](https://lpdaac.usgs.gov/documents/262/ASTER_User_Handbook_v2.pdf#page=45). Gir Forest uses [GeoNames](https://www.geonames.org/1271183/gir-forest.html). These points do not define study boundaries.

The preview screens map extents over 150 km when a bounding box is available. The full polygon, area and processing budget still need verification before imagery retrieval.

### Model routing

The [model pool](src/investigation/model_pool.py) uses this project's AI Studio quota snapshot and model IDs from Google's catalog. It balances usage between Gemini 3.1 and 3.5 Flash Lite first, then the two Gemma 4 models, keeping 20-request daily pools in reserve. Zero-quota models and unlisted IDs are excluded. Check [AI Studio](https://aistudio.google.com/rate-limit) before using another project or changing limits.

| Model | Requests/min | Input tokens/min | Requests/day |
| --- | ---: | ---: | ---: |
| Gemini 3.1 and 3.5 Flash Lite, each | 15 | 250,000 | 500 |
| Gemma 4 26B and 31B, each | 30 | 16,000 | 14,400 |
| Gemini 2.5 Flash Lite | 10 | 250,000 | 20 |
| Gemini 3.6 Flash, 3.8 Flash, 4 Hydrogen and Helium, each | 5 | 250,000 | 20 |

The server reserves a request and estimates input tokens from UTF-8 bytes before each call. It replaces the estimate with reported input usage when available. It tracks a rolling minute and resets daily counters at midnight Pacific time. These process-local estimates reset on restart and cannot see other clients. [Google applies limits per project](https://ai.google.dev/gemini-api/docs/rate-limits). Quotas do not guarantee availability or zero charges. Use a free-tier project for the preview and enforce shared spending limits before public deployment.

A question gets at most three distinct attempts within 28 seconds, each capped at 10 seconds. The SDK has retries disabled. Temporary failures put that model on cooldown for at least a minute. A missing model is skipped for an hour. A reported daily quota exhaustion skips the model for the rest of the quota day. Invalid credentials, bad requests and a valid unsupported intent end the request immediately.

### Nominatim searches

Try “When was Chilika Lake driest?” The backend uses local camera points where available. Otherwise it sends the single extracted location including any stated qualifiers to Nominatim on submission. Avoid personal or confidential data. India mode requests `countrycodes=in` and checks the returned country code. Multiple matching places require a more specific question. Map coverage and feature tags can limit matches.

**Follow the [public Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/).** Use only for moderate, user-triggered traffic. The maximum is one request per second across the entire application. No autocomplete, scheduled searches or systematic queries. Display [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) alongside map results and indicate cache hits. Data is available under ODbL.

Run a single preview process. It identifies EarthWatch, serializes requests, waits at least one second after each response and caches up to 512 successful searches including empty results in memory until restart. A 429 or 503 pauses new lookups for at least a minute. Use a shared limiter and cache before scaling out. To switch services, set `NOMINATIM_URL` to a compatible full search endpoint and restart. The default is `https://nominatim.openstreetmap.org/search`.

### Server logs

Run the **EarthWatch API** PyCharm configuration or the Uvicorn command above. Follow a single stream by its random `request_id` in the console. Application logs include elapsed milliseconds, model quota, lookup source, cache hits and the terminal event. Warnings indicate map search failures or exhausted local quota. Model failures log at ERROR with the HTTP code, Google status and up to 500 characters of the redacted provider message when available. Raw exceptions and response bodies stay out of application logs. Browser responses omit provider details.

Set `LOG_LEVEL=DEBUG` in `core/.env` and restart FastAPI to include validated agent output (preflight, follow-ups and report verification), model token counts, resolved scope, coordinates, suggested square and quarterly report summaries. Debug logs can contain place names and other model-extracted details. The configured Google key and common credential patterns are redacted. Supported application log levels are `DEBUG`, `INFO` (default), `WARNING`, `ERROR` and `CRITICAL`. For a one-off debug session, run `LOG_LEVEL=DEBUG uv run uvicorn api:app --app-dir src --reload`. Uvicorn's own server and access logs use its separate configuration.

## One water observation

For single views and quarterly histories, set `analysis` to `water` (default), `vegetation` or `combined`. See [analysis selection](../plan/runtime.md#analysis-selection) for fields and [the method](../plan/analysis.md#quarterly-square-history) for exclusions. The example below uses water. Omit `day` for a recent search. Supply `day` to require an exact UTC date. To exercise the same path without a model key, start the API and run the following command.

```sh
curl -sS http://127.0.0.1:8000/api/v1/observations \
  -H 'Content-Type: application/json' \
  -d '{"latitude":34.09722,"longitude":74.86278,"side_meters":10000,"day":"2024-05-14"}' \
  -o /tmp/earthwatch-observation.json
```

Single observations and histories select the finest grid from 10, 20, 40, 80, 160 and 320 m that fits a 350 MB planning target. Multiply the padded projected cell count by (2 × unique reflectance bands + 1 for SCL), dates and candidates. Single observations use RGB and NIR plus optional B11 for one winning date. Histories use two candidates per quarter and two bands for water or vegetation, three for both. All dates share a grid. Each source must have the requested overview relative to its native pixel size. Some assets stop at 160 m. Small features can disappear on coarse grids. The estimate excludes overlap, extra recent-date screening, compression, catalogue and preview costs. The 500 MB transfer counter remains active. Look for `event=grid_selected` in the server logs and use `LOG_LEVEL=DEBUG` for rejected grids and per-band bytes.

Leave `MAX_BBOX_KM` unset for automatic sizing. A positive integer optionally caps the side in kilometres. Restart FastAPI after changing it. The minimum measurement side is 10 m. A square within the limit can still exceed the 500 MB budget, lack aligned coverage or fall outside the supported boundary. Run one API process with up to two concurrent observations. Set `INVESTIGATION_TIMEOUT_SECONDS` in `core/.env` to a positive whole number (default 180) and restart FastAPI. This applies to single observations and quarterly histories, including retries and resumes. The deadline is checked between operations and limits read timeouts.

The server rebuilds the WGS84 square. In India-only mode it checks the square against [Natural Earth 1:10m admin 0 countries](https://github.com/nvkelso/natural-earth-vector/blob/9380cca83db5f9aef52d5e762765100745f84b27/geojson/ne_10m_admin_0_countries.geojson). The bundled [India geometry](src/analysis/india.geojson) is the unmodified geometry of the public-domain `ADM0_A3=IND` feature extracted on 2026-12-22. To accommodate coastal lakes and backwaters, squares may extend outside that polygon when their centre lies within 10 km of it and no foreign land overlaps the square. The [foreign land geometry](src/analysis/foreign_land.geojson) is the union of other country features clipped to India's bounding box with a one-degree margin, from the same release. This generalized coverage filter can have errors near borders and coasts. The measurement includes coastal water within the selected square. Worldwide mode skips both country checks. In either mode, the square must fit within 80°S to 84°N without crossing the 180° meridian. Compatible Sentinel-2 coverage and resource limits still apply.

For recent imagery the API searches from three calendar months ago through today UTC, clamping the start to the last day of that month if needed. Each square search (including each history quarter) requests up to eight pages of 250 records with unused assets excluded. Stop when the catalogue match count is reached, even if a next cursor remains. Reject incomplete searches. It checks up to six compatible passes in increasing order of maximum tile cloud cover, preferring newer acquisitions on ties. The largest local count of SCL classes 4–6 wins, retaining the first on ties. Full local coverage ends screening early. Only the winner gets reflectance reads. The transfer budget can reduce the shortlist. The response includes `search` with start, end, candidates and checked counts, `sources` with timestamps, IDs, links and cloud percentages for each tile and the chosen `selection.day`. Usable coverage can be lower than the SCL estimate.

For exact dates the API searches Earth Search within five days either side for suggestions and processes only the requested date. It prefers the lowest maximum tile cloud cover among compatible passes.

For both modes, use one covering tile when possible. Otherwise aligned tiles from the same pass must cover the projected window in one UTM zone. Read only their intersections with that window. Overlapping cells use one source across all bands, preferring clear SCL in scene ID order. Pixel centres inside the drawn square count. The 20 m SCL is repeated onto aligned 10 m cells. Classes 4–6 with finite green and NIR reflectance and a positive denominator are usable. The calculation applies published scale and any outstanding offset once. NDWI = (B03 − B08) / (B03 + B08). Candidate water includes usable pixels above zero. Area uses the projected grid transform. Coverage is the usable share of cells inside the square. Missing pixels remain unknown. RGB uses B04/B03/B02 with a 0–0.3 stretch. JPEG previews (quality 90) sample at most 1,024 pixels per axis. Counts use every cell on the chosen analysis grid.

The JSON includes the selection, BBOX, acquisition timestamp, Earth Search item links, projected grid, method version, coverage, area and pixel counts, transfer counter and JPEG data URLs for the requested layers. Evidence stays in the response. No observation cache or permanent job is created. A 422 can indicate a rejected selection, missing scene or unusable observation. A 429 means both slots are occupied. A 503 means imagery retrieval failed.

### Chat follow-ups

Nuxt stores investigation history in browser IndexedDB. `POST /api/v1/follow-ups` sends the question, place, acquisition timestamp and up to six recent messages for classification. Simple same-view water and vegetation questions resolve locally in Python. Other questions use LangChain. Missing NDVI or NDWI triggers combined analysis on the same square and UTC date. The chat tracks metadata download, scene processing, imagery download, measurement and preview generation. Nuxt quotes the observation, changes the overlay or requests another validated observation. A different place goes through preflight and area confirmation again. No images are sent to the model.

### Live checks

These 10 km squares use the provisional NDWI > 0 rule. These observations measure the selected squares, including any nearby water bodies and coastal water. Floating vegetation can obscure open water. The results describe single observations of candidate water area.

| Centre (latitude, longitude) | Sentinel-2 L2A scene | Candidate water | Usable |
| --- | --- | ---: | ---: |
| Dal Lake (34.09722, 74.86278) | [S2B_43SDT_20240514_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_43SDT_20240514_0_L2A) | 12.7743 km² | 97.93% |
| Bhatsa (19.548, 73.431) | [S2A_43QCB_20240206_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2A_43QCB_20240206_0_L2A) | 16.5884 km² | 97.16% |
| Bhatsa (19.548, 73.431), recent search on 22 December 2026 | [S2C_43QCB_20261212_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_43QCB_20261212_0_L2A) | 18.4792 km² | 99.96% |
| Vembanad (9.6, 76.4), recent search on 22 December 2026 | [S2C_43PFL_20261123_0_L2A](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_43PFL_20261123_0_L2A) | 57.1317 km² | 95.52% |

The original Bhatsa script uses a snapped UTM square and also requires valid red and blue values. The water-only API clips to the map square and uses only the NDWI bands for reflectance validity, so small differences are expected. Contains modified Copernicus Sentinel data (2024, 2026) via Earth Search.

### Seasonal land index checks

Run `uv run python src/check_land.py export/reviewed.csv` with one independently reviewed, aligned 20 m cell per row. Use columns `scene,cell,season,label,source,B02,B04,B08,B11`. Record acquisition ID, grid cell ID, local season, label (`built_up` or `bare_soil`) and a dated reference citation. Use clear SCL 4–6 cells inside the square, supplying surface reflectance means for complete 2 × 2 blocks and native B11. Use NaN for missing reflectance. Reviewers must assign labels independently of these indices and SCL. Check dates, alignment and provenance manually.

The script requires both classes in at least two seasons and reports usable, positive and overlapping counts by season and label. Compare positive NDBI on bare soil with BSI overlap, and check how often BSI also flags buildings. Zero is an exploratory cutoff. The script cannot verify source independence or authorize a growth claim. No reviewed dataset ships with the project.

## Cloud Run API

Run `./deploy.sh` from core on Linux with Bash, uv, curl and gcloud signed in as
`contact.growzy@gmail.com`. The script requires billing on `earthwatch-61f71`.
It deploys the private FastAPI service `earthwatch-core` in Mumbai
(`asia-south1`), prints its URL and checks /openapi.json with an identity token.
The Nuxt app is deployed separately. Use an authenticated proxy for browser access.

The first run copies only GOOGLE_API_KEY from the environment or core/.env to
Secret Manager. For rotation, add a version to earthwatch-core-google-api-key
and redeploy. The runtime account gets access only to that secret.
One worker and a revision maximum of one instance limit concurrent costs.
Idle capacity scales to zero. Restarts discard history and reset local quotas.
Builds, retained images, requests, secret access and outbound traffic can incur charges.

In the Cloud Run console, roll back by routing all traffic to the previous
healthy revision. To remove the service, delete earthwatch-core in asia-south1.
Separately review and remove its unused Artifact Registry images, build source
archives, secret and runtime service account if no longer needed.
