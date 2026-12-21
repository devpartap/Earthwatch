# EarthWatch Python prototype

**Work in progress.** EarthWatch explores how satellite imagery can help track changes in reservoir surface water. The current prototype analyses a single Sentinel-2 observation from February 2024 near Bhatsa Reservoir in Maharashtra, India.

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
```

From `core/`, run `uv sync --locked`, then `uv run uvicorn api:app --app-dir src --reload`. Check [health](http://127.0.0.1:8000/healthz) and [OpenAPI](http://127.0.0.1:8000/docs). Run offline tests with `uv run --locked --offline pytest -q` after syncing.

```sh
curl -N http://127.0.0.1:8000/api/v1/investigations \
  -H 'Content-Type: application/json' \
  -d '{"question":"In what year after 2020 was Dal Lake the driest?"}'
```

Send only a question (1–500 trimmed characters). Invalid bodies return HTTP 422. A valid body returns an SSE stream with one JSON object per data field. Use a streaming POST via fetch from Nuxt on localhost port 3000. Parse complete SSE frames across network chunks and dispatch on `type`.

| Type | Meaning |
| --- | --- |
| `scope_checked` | Proposed metric, inclusive first_year and last_year, and number of quarters |
| `location_resolved` | Camera target with name, latitude and longitude in decimal degrees. Nominatim results also have `attribution` and `cached` |
| `preview_complete` | Terminal message explaining the limits of this preview |
| `unsupported` | Terminal explanation of a scope, location, date, configuration, quota or provider issue. No camera movement |

The preview recognises annual minimum questions for a single lake or reservoir, including “When was Dal Lake at its smallest?” It defaults to after 2020 and ends at the last complete calendar year. At most six years fit the 24-quarter limit. No imagery or database calls occur.

Each valid question within quota goes to a Gemini or Gemma text model via LangChain. Pydantic checks the response schema. Python checks the requested objective, years, country and named camera target. Missing credentials or exhausted fallback options stop the preview. Offline tests use a fake model.

Only `INDIA_ONLY=false` enables international camera targets. Try “When was Lake Tahoe driest?” to check both modes. This setting does not authorize imagery retrieval.

The stream has no replay or stored history.

The Dal Lake camera point comes from the [joint committee report, section 8](https://www.greentribunal.gov.in/sites/default/files/news_updates/REPORT%20BY%20JOINT%20COMMITTEE%20IN%20OA%20NO.%20351-2019%20%28RAJA%20MUZAFFAR%20BHAT%20VS%20STATE%20OF%20JAMMU%20AND%20KASHMIR%20%26%20ORS%29.pdf#page=153). Bhatsa uses the observation centre in EarthWatch.py. The approximate Lake Tahoe point comes from the [ASTER Users Handbook, section 11.2](https://lpdaac.usgs.gov/documents/262/ASTER_User_Handbook_v2.pdf#page=45). These points do not define study boundaries.

### Model routing

The [model pool](src/model_pool.py) uses this project's AI Studio quota snapshot and model IDs from Google's catalog. It balances usage between Gemini 3.1 and 3.5 Flash Lite first, then the two Gemma 4 models, keeping 20-request daily pools in reserve. Zero-quota models and unlisted IDs are excluded. Check [AI Studio](https://aistudio.google.com/rate-limit) before using another project or changing limits.

| Model | Requests/min | Input tokens/min | Requests/day |
| --- | ---: | ---: | ---: |
| Gemini 3.1 and 3.5 Flash Lite, each | 15 | 250,000 | 500 |
| Gemma 4 26B and 31B, each | 30 | 16,000 | 14,400 |
| Gemini 2.5 Flash Lite | 10 | 250,000 | 20 |
| Gemini 3.6 Flash, 3.8 Flash, 4 Hydrogen and Helium, each | 5 | 250,000 | 20 |

The server reserves a request and estimates input tokens from UTF-8 bytes before each call. It replaces the estimate with reported input usage when available. It tracks a rolling minute and resets daily counters at midnight Pacific time. These process-local estimates reset on restart and cannot see other clients. [Google applies limits per project](https://ai.google.dev/gemini-api/docs/rate-limits). Quotas do not guarantee availability or zero charges. Use a free-tier project for the preview and enforce shared spending limits before public deployment.

A question gets at most three distinct attempts within 30 seconds, each capped at 14 seconds. The SDK has retries disabled. Temporary failures put that model on cooldown for at least a minute. A missing model is skipped for an hour. A reported daily quota exhaustion skips the model for the rest of the quota day. Invalid credentials, bad requests and a valid unsupported intent end the request immediately.

### Nominatim searches

Try “When was Chilika Lake driest?” The backend uses local camera points where available. Otherwise it sends the extracted lake or reservoir name and optional region to Nominatim on submission. Avoid personal or confidential data. India mode requests `countrycodes=in` and checks the returned country code. Multiple matching water bodies require a more specific question. Map coverage and feature tags can limit matches.

**Follow the [public Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/).** Use only for moderate, user-triggered traffic. The maximum is one request per second across the entire application. No autocomplete, scheduled searches or systematic queries. Display [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) alongside map results and indicate cache hits. Data is available under ODbL.

Run a single preview process. It identifies EarthWatch, serializes requests, waits at least one second after each response and caches up to 512 successful searches including empty results in memory until restart. A 429 or 503 pauses new lookups for at least a minute. Use a shared limiter and cache before scaling out. To switch services, set `NOMINATIM_URL` to a compatible full search endpoint and restart. The default is `https://nominatim.openstreetmap.org/search`.

### Server logs

Run the **EarthWatch API** PyCharm configuration or the Uvicorn command above. Follow a single stream by its random `request_id` in the console. Application logs include elapsed milliseconds, model quota, lookup source, cache hits and the terminal event. Warnings indicate map search failures or exhausted local quota. Model failures log at ERROR with the HTTP code, Google status and up to 500 characters of the redacted provider message when available. Raw exceptions and response bodies stay out of application logs. Browser responses omit provider details. Use Uvicorn's `--log-level warning` to reduce output.
