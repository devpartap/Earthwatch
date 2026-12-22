# EarthWatch features

Checked items have a working path. Scientific validation and broader coverage have their own milestones. See the [project plan](../plan/README.md) and [single-observation example](README.md#one-water-observation).

## Question and study area

- [x] Interpret water and vegetation questions and resolve a map target.
- [x] Check quarterly catalogue availability at the point and stream the preview.
- [x] Fly from the globe to the map, then move, resize, reset and confirm a square.
- [x] Share the server's `MAX_BBOX_KM` limit with the editor and enforce it before retrieval.

## Phase 1 · One water observation

- [x] Search three recent months for undated water queries and check local quality on low-cloud scenes.
- [x] Show evidence in chat and support session follow-ups for explanations, layers, dates and new places.
- [x] Choose an exact UTC date for a confirmed square and check the configured geographic restriction and resource limits.
- [x] Find a covering Sentinel-2 L2A tile or suggest nearby dates when available.
- [x] Read SCL first, align 20 m classes to the 10 m grid and exclude unusable pixels.
- [x] Calculate NDWI and candidate water area, usable coverage and missing area in Python.
- [x] Reproject true colour, NDWI and mask previews onto MapLibre with opacity, visibility, legends and original PNG downloads.
- [x] Inspect one observation in a collapsible panel with scene provenance, coverage and exclusions.
- [x] Retry a suggested acquisition, edit during processing and reset without restoring stale layers.
- [x] Return scene ID, source, date, attribution, grid, method, threshold and pixel counts.
- [x] Check live Dal Lake and Bhatsa squares and test synthetic and failure cases offline.

## Phase 2 · Historical analysis

- [ ] Validate thresholds across seasons against independently reviewed labels.
- [x] Combine adjacent tiles and deduplicate overlap.
- [x] Select quarterly observations by local coverage and date, logging rejected candidates.
- [x] Compare matched pixels and seasons, handle gaps and rank supported annual means.
- [x] Present a timeline and evidence for the minimum year or explain insufficient coverage.

## Phase 3 · AI orchestration

- [x] Expose a typed water time-series tool with validated arguments and budgets.
- [x] Stream completed operations and support cancellation and resumption.
- [x] Give Gemini verified measurements and validate report numbers and citations.

## Phase 4 · More investigations

Use the Sentinel-2 scene classification layer (SCL) to skip unusable pixels in every measurement. Compare only pixels usable on both dates. Tests using B11 are experimental and use a 20 m grid.

### Any band set · Reuse existing maps

- [ ] Show area in km² or hectares, percentage of usable area and missing area.
- [ ] Show area gained, area lost, net change and percentage change.
- [ ] Compare parts of the study area or fixed zones around a feature.

### B03 (green) + B08 (near-infrared) · Water

- [ ] Map how often NDWI detects water and how many clear views each pixel had.
- [ ] Show how water area changes by season and compare the same season across years.
- [ ] Show where the shoreline moved far enough to measure reliably.

### B04 (red) + B08 (near-infrared) · Vegetation

- [x] Measure provisional NDVI green cover for a single view and matched quarters.
- [ ] Check the NDVI cutoff for green cover against reviewed images from the same season.

### B03 + B04 + B08 · Water and vegetation

- [x] Show the ratio of open water to green cover. Count unclear pixels separately and skip the ratio if there is no green cover.
- [x] Map where earlier candidate water appears green in the same quarter of the last year. Show the area and percentage of earlier water affected. Plants may hide water underneath.

### B03 + B11 (shortwave infrared) · Water near buildings

- [ ] Test MNDWI near buildings. Add B08 to compare it with NDWI on the same pixels.

### B08 + B11 · Built-up areas and plant moisture

- [ ] Test NDBI to find possible built-up areas.
- [ ] Test NDMI to compare moisture in areas already mapped as vegetation.

### B02 (blue) + B04 + B08 + B11 · Bare soil and urban growth

- [ ] Test BSI to find bare soil that looks like built-up land.
- [ ] Check NDBI and BSI against independent labels across seasons before reporting urban growth.
