# Agent runtime and API

[Plan index](README.md)

Use FastAPI and Pydantic in `core/`, shared Python analysis functions and a Nuxt client in `app/`. Keep entry points under `core/src/`. Group orchestration and question handling in `investigation/`, scene search and imagery access in `satellite/` and scientific calculations in `analysis/`. [api.py](../core/src/api.py) handles async HTTP and SSE. [preflight.py](../core/src/investigation/preflight.py) checks the question and resolves the camera target.

When orchestration is needed, use LangGraph for state transitions and LangChain for Gemini and Gemma integration.

## Planned investigation lifecycle

1. **Preflight.** Extract the place, interval, metric and objective. Check supported capabilities and sample limits. Emit `location_resolved` once the target is clear. The camera point alone cannot authorise imagery retrieval. Ask the smallest question that resolves a material ambiguity. Save the thread and pause with a LangGraph interrupt. Resume from the answer without redoing completed work. Explain inaccessible data and unsupported capabilities.
2. **Planning.** Produce a typed selection of supported tools and arguments. Python validates the plan, resolves the polygon, checks cached evidence and enforces [budgets](geography.md). Route excessive requests back to the user with feasible alternatives.
3. **Execution.** A Python worker retrieves and processes approved observations. Emit progress from completed operations. Persist per-observation checkpoints. Check cancellation and the remaining deadline before each operation. Time waiting for clarification does not consume compute time.
4. **Reporting.** Give Gemini compact verified measurements and evidence IDs. Compute rankings, differences and percentages in Python. Validate cited IDs and numbers against the results. Fall back to a deterministic table and limitations if generation or verification fails.

Expose only typed, allowlisted tools. Keep arbitrary code, file paths, remote URLs and credentials out of model control. Revalidate follow-ups when parameters change. Reuse evidence when the question changes but inputs stay the same.

## Current anonymous preview

The async `POST /api/v1/investigations` route accepts a JSON question. The model extracts one free-form `location` including any stated city, state or country. A name alone is sufficient for lookup. Python verifies the country using the registry or geocoder. The model classifies visible water area, minimum-year and green vegetation cover requests, including keyword searches. Water and vegetation comparisons use the combined objective. Every scope includes `analysis` (water, vegetation or combined). For single observations, `scope_checked` carries `metric` and `observation` (either `recent` or YYYY-MM-DD). Defer imagery checks until confirmation. For one whole year the model sets both inclusive year fields to that year, covering four quarters. For a recent or exact-day snapshot it sets both to zero. Undated snapshots use a recent search. Undated minimum-year and change questions default to 2021 through the last complete year. “After Y” excludes Y and “since Y” includes it. An open-ended annual request ends at the last complete calendar year, even when only one year qualifies. Allow up to six complete calendar years starting no earlier than 2016. Before sending an annual preview, check [Earth Search](../core/src/satellite/catalogue.py) at the camera point for at least one Sentinel-2 L2A scene per requested quarter. Report missing quarters with 422. Return 503 for incomplete pagination or provider errors. A point check does not establish usable pixels or full-area coverage. Green cover is an NDVI proxy and cannot confirm forest loss. Resolve and validate the camera target before sending HTTP 200 with three SSE frames by default. Return JSON with type `unsupported` and a message for refusals (422), local quota exhaustion (429), unavailable services (503) or unexpected errors (500). Invalid request bodies retain FastAPI's 422 detail format. Concurrent requests each have their own stream. Keep blocking I/O and heavy computation off the API event loop. The [Python README](../core/README.md) documents the event payloads. The Nuxt [usePreflight composable](../app/app/composables/usePreflight.ts) streams the POST response with fetch and dispatches on the JSON type. The globe moves on `location_resolved`. Replacement, reset and unmount abort the active request. No account, user ID, persisted question or shared event channel is needed. Disconnecting loses the stream. A fresh POST starts over.

Clients can send `"include_region": true` to receive a fourth frame. The order is `scope_checked`, `location_resolved`, `region_suggested`, `preview_complete`. Start the flight on location. Reuse search bounds or look up a registry target during the flight. The suggestion includes `max_side_km`. Confirmation locks the square locally. Single water requests submit automatically on confirmation. Annual previews offer an explicit recent water view instead of prompting for a date. A failed recent search offers retry and optional date selection. See the [wire format](../core/README.md#anonymous-fastapi-preview).

Each valid question uses a server-side Google API key and LangChain. The [model pool](../core/src/investigation/model_pool.py) selects an eligible text model and reserves capacity before each call. Try at most three distinct models in 28 seconds for provider overload, rate limits, timeouts, unavailable models or schema failures. Stop on authentication failures and valid refusals. See [routing and quotas](../core/README.md#model-routing). Pydantic validates structured output. Python checks the objective, inclusive interval, named target and country. Use the reviewed camera registry first. For other names, [nominatim.py](../core/src/investigation/nominatim.py) searches for the specified place type (water body, city, district, forest or park) on submission, checks response coordinates and caches results by query and India mode. Preflight checks the returned country and rejects unresolved or ambiguous searches. Allow up to nine seconds for geocoding and six seconds for catalogue metadata. Display the returned `location_resolved.attribution` with the map and show when `cached` is true. The [public service policy](https://operations.osmfoundation.org/policies/nominatim/) limits the whole application to one request per second. Use one preview process until a shared limiter and cache or another provider are available. Only an explicit `INDIA_ONLY=false` permits international camera targets and worldwide square analysis. Validate each square and its resource limits in both modes. Send a specific `unsupported.message` for out-of-scope requests, provider failures, missing credentials or quota exhaustion. Model usage estimates and cooldowns reset on restart. Public deployment needs a shared spending limit. Before any imagery work, require the full geometry and resource checks above. If work must survive disconnects, move to the job interface below with unguessable scoped access tokens, expiry and event replay. Keep tokens out of URLs and logs.

## Analysis selection

Both measurement endpoints accept optional `analysis` with values `water` (default), `vegetation` or `combined`. The confirmed choice is part of the checkpoint identity. Single responses include RGB, mask and the requested `ndwi` or `ndvi` PNGs or both. The follow-up action `ndvi` selects the vegetation index when available. Observations and usable quarter rows include water or green pixel counts and km² according to the request. Combined results include both, `unclear_pixels`, `unclear_km2` and `water_to_green` (null without green cover).

The complete frame includes `analysis` and `green_threshold` (null for water). For vegetation, matched values, means, minima and changes use green area. Combined mode keeps water as the chart metric and adds `green_means` by year, matched `comparisons` by row index and `transitions` by quarter. Each transition has `km2`, `share` of earlier water (fraction or null) and a north-up PNG data URL in `image`. Missing or insufficient shared coverage leaves these mappings empty.

## Single observation

`POST /api/v1/observations` accepts `latitude`, `longitude`, integer `side_meters` and optional ISO `day`. Omitting it starts a [recent search](analysis.md#single-observation-baseline). The response reports the actual `selection.day`, `sources` and `search` (null for exact dates, otherwise start, end, candidates and checked, counting passes). Each source includes `scene_id`, `source`, `acquired` and `cloud_percent`. The top-level versions describe the first tile for compatibility. Display all source links for a mosaic. No model call or job is needed. Run blocking processing in the thread pool with two slots per process. Return one no-store JSON response with the [measurement and evidence](../core/README.md#one-water-observation). Selection and evidence failures return 422, a busy worker returns 429 and retrieval failures return 503. Editing or leaving the view discards the client response. An in-flight server read may still finish.

## Page session

Nuxt keeps the active square, result and messages in page memory. Reset or reload clears the conversation. `POST /api/v1/follow-ups` accepts `question`, `place`, `acquired` and up to six history strings of 500 characters each. The existing LangChain quota pool returns a validated `action` and `day` (empty unless requesting a date). Use the current evidence for explanations and layer changes. Rerun the observation endpoint for another day or recent search. A new place restarts preflight and requires confirmation. Python stores no conversation.

## When to introduce jobs

Add `jobs.py` and `db.py` when work becomes long-running or needs to resume after a disconnect. Use one [PostgreSQL job](storage.md) per investigation. Keep two independent fields on that job.

- `stage` identifies the current or last stage — `preflight`, `planning`, `execution` or `reporting`.
- `status` records whether the job is `queued`, `running`, `awaiting_input`, `completed`, `partial`, `unsupported`, `cancelled` or `failed`.

For example, a clarification leaves the job in `preflight` with status `awaiting_input`. Resume the same job when the answer arrives. Queue excess work and enforce the [active investigation limit](geography.md) across workers.

## Proposed durable HTTP interface

These proposed routes use a new API version. Creation returns HTTP 202 with the job ID and state. The client subscribes to events separately.

| Method and path | Purpose |
| --- | --- |
| POST /api/v2/investigations | Submit a question and optional map selection, return an ID and state |
| POST /api/v2/investigations/{id}/answers | Resume a pending clarification |
| GET /api/v2/investigations/{id}/events | Stream progress and terminal states over SSE |
| GET /api/v2/investigations/{id} | Restore current state, report and evidence after reconnect |
| POST /api/v2/investigations/{id}/cancel | Stop further work and retain verified results |
| GET /api/v2/assets/{id} | Serve authorised evidence by opaque ID |
| GET /healthz | Check service health |

Keep frontend types aligned with OpenAPI. Scope private records to the requesting session. Make retries idempotent. On timeout, return verified partial evidence and identify skipped work. Never invent progress or imply a cached observation was downloaded live.

## Anonymous quarterly history

Annual scopes include the supported `objective` so chat can distinguish minimum-year questions from area comparisons. They also include `endpoints_only` and the selected quarter count. Explicit comparisons such as “2024 vs in 2020” check each named year separately in the catalogue. Ranges such as “2020 through 2024” include intermediate years.

POST /api/v1/water-series accepts latitude, longitude, side_meters, first_year and last_year with an optional opaque resume token. The optional boolean `endpoints_only` defaults to false. When true, require distinct complete years in chronological order and budget and sample eight quarters. Keep the flag identical on resume. The complete frame includes `mean_change_km2` for a pair with sufficient shared data, calculated as later minus earlier over matched quarters. Otherwise it is null. The same configured geography and square checks apply. Allow one to six complete years, a 500 MB read counter, an active time budget set by `INVESTIGATION_TIMEOUT_SECONDS` (default 180 seconds) and two concurrent operations shared with single observations. Check estimated windows before discovery. LangGraph schedules one quarter at a time and a final comparison.

The SSE data field contains JSON. A started frame gives the token, restored rows, total grid pixels and EPSG. Each quarter frame carries one row with year, quarter, usable pixels, rejected candidates and, where available, day, scenes and measured areas. Complete returns common_pixels, matched quarters, matched km² by zero-based row index, means by year, minima and verification status. For multiple years, `quarter_change_km2` maps each comparable quarter to the last year’s matched area minus the first year’s, omitting unavailable comparisons. When at least two quarters are comparable, `largest_change_quarter` identifies the unique largest absolute change, otherwise it is null, including ties. A unique minimum includes quarter citations. Send only Python means and quarter measurements to the existing model pool and accept an exact structured match. Otherwise retain Python results. An error frame carries a safe message.

Disconnect to cancel. An in-flight read can finish. Repost identical inputs with resume to reuse completed quarters and the remaining budgets. Allow two retries per interrupted quarter. Tokens are held in the mounted panel. A single server process keeps up to four histories in memory, expiring inactive tokens after 15 minutes or earlier under pressure. Restart loses checkpoints.

A terminal water-series error includes `retryable: false`. Keep completed quarters visible and offer area editing. Stop before starting a read with less than one second left. Retry a timed-out imagery range once within the original limits.

History frames after job allocation include cumulative `downloaded_bytes`, preserved across retries and resume. Like single observations this counts imagery range payloads and decoded catalogue bodies against the server budget. It excludes preflight, browser basemap traffic and protocol overhead. Rows can include `excluded` pixel counts by reason for the selected day or `screened_day` for the first completely unusable candidate when no selection succeeds. Complete frames include `quarter_pixels`, shared usable pixels by quarter before subset selection, null for missing observations. Only the retained quarters contribute to matched values.

After a completed history with at least two years, POST `/api/v1/water-series/preview` with the checkpoint `token` and a matched `quarter` (1–4). The response includes two chronological `images` objects for the first and last years, `bbox`, `grid`, `preview_stride` and cumulative `downloaded_bytes`. Reuse the job's chosen source tiles, time, download limit and concurrency slots. Release the checkpoint before streaming completion. Busy previews return 409 for retry. Missing or expired checkpoints return 410 so the panel can start a fresh report. Preview failures leave the report available. Clients accepting gzip receive compressed JSON for responses of at least 512 bytes, including previews and single observations. SSE remains unbuffered by compression.

### Optional land indices

Only `POST /api/v1/observations` accepts `land_indices: true` (default false). Reserve an additional 0.5 bytes per 10 m pixel for native B11. Return `images.ndbi` and `images.bsi` on the same preview grid, repeating each 20 m value before sampling. The separate `land` object records `bands`, `resolution_m`, `usable_cells`, `positive_ndbi` and `both_positive` on the common full-resolution 20 m footprint. Zero usable cells means no evidence. Existing area and coverage fields remain scoped to the selected water or vegetation analysis. Follow-up actions `ndbi` and `bsi` switch available layers. No urban change metric is returned.

Single observations return nullable fractions `water_share` and `green_share` of usable cells. The experimental option also provides `mndwi`, `ndwi20` and `ndmi` images and corresponding follow-up actions. The land object adds paired water-index cell count `paired`, zero-cutoff disagreement count `different`, usable NDMI count `vegetated` and the 20 m NDVI `threshold`.

History completion adds `excluded_km2` outside shared coverage and `change[quarter][water|green]` with gain, loss and net km², nullable relative change as a fraction, and quadrant counts and net km². For water analyses with samples, `frequency` carries `water` and `views` PNGs, sample count, 10 m grid stride and base64 `counts` as alternating detection and usable uint8 counts in preview row order. No extra reads are needed.
