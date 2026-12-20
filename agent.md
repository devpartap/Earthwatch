# EarthWatch

Build an interactive satellite change detection demo for Earth observation engineers. Use Python for all scientific processing and a Vue single-page application to drive the backend. Deploy on Google Cloud using the gcloud CLI.

Work in /tmp/earthwatch. Keep this brief at /tmp/agent.md. Inspect existing files before editing. Keep a short README with setup, commands, data provenance and measured results.

## What the demo must answer

Can we detect meaningful changes in reservoir water extent while reducing false alerts and unnecessary model calls? Show a reviewer what changed, which observations support the conclusion, and what the detector missed. Never present this as a diagnosis of drought, water volume or cause.

Start with a fixed 10 × 10 km region around a shoreline of Bhatsa Reservoir, Maharashtra. Check the footprint visually and commit the actual polygon. Report the area of visible water inside that polygon. Only call it whole-reservoir area if the boundary actually covers the reservoir. Target 2023–2025 Sentinel-2 Level-2A observations. Allow another region through the offline CLI. Keep imagery sources and detectors replaceable. Only implement Sentinel-2 and water change for v1.

## Stack and responsibilities

- Use uv as the Python package manager. Run `uv sync` to set up the environment, `uv add` or `uv remove` to change dependencies, and `uv run` to run Python commands. Keep `pyproject.toml` and `uv.lock` in Git.
- Use Python 3.12, uv, FastAPI, Pydantic, NumPy, Rasterio, PySTAC Client, Shapely, PyProj, SciPy, pytest and psutil. Use SQLite for local checkpoints and Parquet for feature histories. Pin dependencies and commit lockfiles.
- Use Vue 3, TypeScript, Vite, Vue Router, MapLibre GL JS and ECharts. Use Vitest and Playwright. Keep the SPA client-rendered.
- Use a single repository with backend/earthwatch for the Python package, frontend for Vue, regions for polygons, tests/fixtures for a small offline dataset, benchmarks for reports and infra for deployment scripts.
- Use a multi-stage Docker build. Build Vue with Node and serve the compiled assets and /api/v1 from one FastAPI service on Cloud Run. Bind to 0.0.0.0 on PORT, default 8080. Route browser deep links to index.html. Preserve API errors and missing asset 404s.
- Use the same image with a CLI entry point for batch processing in Cloud Run Jobs. Store durable inputs, checkpoints, previews and published results in a private Cloud Storage bucket. Use local files in development. Treat container disk as disposable.

## Reviewer experience

A visitor should reach the first real before/after comparison within 60 seconds without signing in or supplying keys. Provide a shareable URL for each observation or event.

1. Open on a reviewed example with dates, geographical boundary, before/after imagery, change overlay, scale and legend. If no verified event exists, show an observation comparison and label its status.
2. Play or scrub historical observations. Show usable coverage, water area, expected range and rejected dates with reasons. Distinguish missing data from zero change. Clearly label precomputed imagery and historical replay.
3. Let users select the detector, sensitivity, minimum changed area and persistence. On Run, call the Python API to recompute detection over stored evidence. Display updated events and comparison metrics. Cancel stale requests. Provide a reset button.
4. Selecting an event synchronises map, chart and evidence panel. Show first observation, confirmation date, water gain/loss, valid overlap, quality flags and why it triggered. Allow users to inspect rejected candidates.
5. Link to benchmarks, methods, limitations, source code and reproduction commands. Show empty, loading and error states. Support keyboard controls and mobile layouts.

## API contract

Use typed request and response models. Generate or check frontend types against OpenAPI. Keep domain logic in Python shared by the API and CLI.

- GET /api/v1/regions lists published regions, data versions, coverage and supported dates.
- GET /api/v1/regions/{id}/observations returns an ordered timeline with quality flags, measurements and preview references.
- POST /api/v1/backtests accepts a published region and version, date range, detector and bounded parameters. Return effective configuration, run fingerprint, timeline scores, events, rejection reasons and available metrics. Read earlier observations for warm-up only. Exclude warm-up from scoring.
- GET /api/v1/assets/{version}/{asset_id} serves allowlisted preview or overlay files from the published manifest. Never accept arbitrary paths or URLs.
- GET /api/v1/benchmarks returns measured results, workload, versions and evaluation set. Return unavailable for missing metrics.
- GET /healthz reports service health.

Keep public backtests bounded and synchronous over precomputed features and candidate change patches. Cache by dataset version, algorithm version and normalised configuration. The SPA drives real Python analysis. Playback alone must never masquerade as a live processing run. Public requests cannot initiate satellite downloads, launch jobs, upload arbitrary regions or invoke paid inference. Keep ingestion operator-controlled.

## Processing pipeline

1. Discover Sentinel-2 L2A scenes with Earth Search STAC at https://earth-search.aws.element84.com/v1. Inspect collection metadata and asset keys. Record item IDs, timestamps, processing versions, provenance, attribution and applicable data terms. Deduplicate overlapping acquisitions before counting persistence.
2. Read only required GeoTIFF windows. Use B03 green and B08 near-infrared for NDWI, B02/B03/B04 for RGB and SCL for quality. Apply documented scaling and offsets exactly once. Align all dates to one fixed projected 10 m grid. Resample categorical masks with nearest neighbour. Check alignment visually.
3. Mask cloud, cirrus, shadow, invalid, saturated and snow pixels before analysis. Never use the SCL water class as independent truth. Exclude invalid denominators. Calculate NDWI as (green - NIR) / (green + NIR). Keep the water classification cutoff separate from the event threshold. Record thresholds and tune only on development data.
4. Compare the current observation with the previous usable observation on their common valid footprint. Reject pairs with inadequate overlap. Store gained and lost water separately, connected patch areas and georeferenced polygons. Compute area from the projected pixel transform. Keep coverage explicit. Avoid treating obscured shoreline as lost water.
5. Save immutable per-observation features, pair evidence, previews and masks. Precompute patch geometry before applying adjustable minimum area. Version the quality rules and water mask parameters. A change to those rules requires rebuilding dependent features.
6. Implement fixed change threshold first, rolling median/MAD second, then adaptive detection incorporating historical variation, patch size and persistence. Use comparable coverage for historical measurements. Handle irregular dates, insufficient history, zero MAD and long observation gaps explicitly. Only use seasonal estimates when sufficient prior observations exist.
7. Process chronologically without future leakage. Record a candidate on its first date and confirm only when subsequent usable observations support it. Deduplicate persistent changes. Document event matching, reset and expiry rules.
8. Make runs resumable and idempotent. Key checkpoints by region, source item and processing configuration. Write outputs before marking completion. For cloud jobs persist per-item completion manifests in Cloud Storage. Publish a dataset version only after validating all artifacts. Update the current-version pointer last. Rebuild affected comparisons if a late observation arrives.

## Compute and AI constraints

Target CPU-only processing with at most four cores and 2 GiB RAM. Use windowed reads and bounded concurrency. Measure peak memory across workers. No GPU, model training or paid service is required. Aim for ₹0–500 development spend. Cloud costs depend on usage. Report estimates separately from actual bills.

Optional AI interpretation comes after the core evaluation. Pass only flagged events with before/after previews and verified measurements to an optional vision-language model. Validate structured outputs, distinguish observations from hypotheses, cache by input and model version, and keep model failures independent of detection. Default inference off. Report simulated calls as estimates. If AI only summarises events, evaluate alert quality separately from summary quality.

## Evaluation and tests

- Start with ten observations and inspect masks before downloading a full history. Freeze a small reviewed set containing true changes, stable dates, cloud and shadow cases. Keep development and held-out dates separate. Document how labels were obtained, sample size and uncertain examples.
- Compare all detectors on the same held-out dates. Report precision, recall, false alerts per monitored month, confirmation delay, coverage and candidate inference count. Report spatial IoU only with independent reference masks. Show unavailable when a metric cannot be computed. Never invent benchmark values.
- Measure peak RAM, CPU time, elapsed time, remote bytes where measurable, cache hits, cold and warm runs, and repeated work after interruption. Record hardware, dataset IDs, commit and configuration. Compare an interrupted run with an uninterrupted run.
- Test NDWI, invalid pixels, cloud gaps, alignment, area conversion, zero variance, event persistence, cache invalidation, duplicates, recovery and chronological isolation. Appending future observations must not change previously emitted decisions.
- Add API validation tests and one end-to-end browser test that changes a parameter, verifies the backend response changes on a known fixture and opens the resulting map evidence. Test missing and failed requests.
- Include a small offline fixture with provenance. Clearly distinguish synthetic test fixtures from real imagery. Never quietly substitute synthetic results for the public demo.

## Local use and deployment

Provide docker compose up --build for a working offline demo at http://localhost:8080. Include make test, make benchmark, make backtest, make failure-test and a documented CLI for fetching and processing another GeoJSON region. A reviewer should need no credentials for fixture runs.

Provide infra/deploy.sh and infra/teardown.sh using gcloud with explicit project, region, bucket, repository and image tag. Document prerequisites, estimated costs and rollback. Do not hardcode credentials or personal project IDs.

- Build once with Cloud Build, push to Artifact Registry and deploy the same immutable image to the job and service.
- Use separate service accounts. Grant the job access to its input/output objects and the web service read-only access to published data. Keep credentials out of Vue and Git. Use Secret Manager for optional API keys.
- Start with one batch task, a small service instance cap and zero minimum service instances. Limit public request size, date ranges and concurrency. Set timeouts. Instance caps and budget alerts do not guarantee a hard spending limit.
- Run ingestion, verify the published manifest, deploy the service, then smoke-test the public demo, deep links, API, asset loading and a real backtest. Record the URL and exact image version. Keep the last working revision available for rollback.
- Deploy only to the intended Google Cloud project. If no project is specified or configured, finish local verification and request the missing project ID before provisioning. Never delete shared resources or source datasets during cleanup.

## Delivery order

1. Deliver one end-to-end slice using real observations, fixed detection, a Python endpoint and a Vue before/after view.
2. Add quality checks, chronological replay, historical and adaptive detectors, and evaluation.
3. Add recovery, profiling, offline reproduction and Google Cloud deployment.
4. Add optional AI interpretation only if time permits.

Target four to five focused development days. Preserve scientific correctness, reviewer access and reproducibility if scope must shrink. Document unfinished work and failed experiments.
