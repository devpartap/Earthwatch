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

Contains modified Copernicus Sentinel data (2024).

## Anonymous FastAPI preview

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
| `location_resolved` | Camera target with name, latitude and longitude in decimal degrees |
| `preview_complete` | Terminal message explaining the limits of this preview |
| `unsupported` | Terminal message for an unsupported question or interval, with no camera movement |

The preview recognises annual minimum questions for Dal Lake and Bhatsa Reservoir, including “When was Dal Lake at its smallest?” It defaults to after 2020 and ends at the last complete calendar year. At most six years fit the 24-quarter limit. No imagery, model or database calls occur. The stream has no replay or stored history.

The Dal Lake camera point comes from the [joint committee report, section 8](https://www.greentribunal.gov.in/sites/default/files/news_updates/REPORT%20BY%20JOINT%20COMMITTEE%20IN%20OA%20NO.%20351-2019%20%28RAJA%20MUZAFFAR%20BHAT%20VS%20STATE%20OF%20JAMMU%20AND%20KASHMIR%20%26%20ORS%29.pdf#page=153). Bhatsa uses the observation centre in EarthWatch.py. Neither point defines a study boundary.
