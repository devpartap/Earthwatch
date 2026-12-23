# Satellite analysis and evidence

[Plan index](README.md)

## Single observation baseline

The [current implementation](../core/README.md#one-water-observation) measures one acquisition in a confirmed square. When no date is supplied, search three rolling months ending today UTC. Shortlist up to six covering passes by the lowest maximum tile cloud cover, newest first on ties. Rank by local SCL class 4–6 count, keeping the first equal score. Stop at full coverage. Report screening counts and final valid NDWI coverage separately. For a specified date, use only that day. Nearby dates are suggestions only. Use a covering tile when available. Otherwise combine up to four aligned tiles from the same UTC day, platform and relative orbit (or datatake), requiring their union to cover the projected window. In overlaps choose the first clear SCL in scene ID order and keep all bands from that tile. If none is clear, exclude the cell from measurements. Count projected grid cells whose centres fall inside the square. Report provisional water and missing area together. Validate the threshold independently before using it for historical conclusions.

## Define the comparison

For “after 2020”, start in 2021. For the initial demo compare 2021–2025, the five complete years in the example. Resolve relative dates at request time. Disclose any scope limit and list partial years separately. Ask before narrowing an explicit range.

- Default to calendar quarters, one selected acquisition per quarter and up to 20 selections for five years. For an explicit year pair, check and sample four quarters per named year, skipping intervening years. Report the change in mean area on shared pixels and label partial comparisons with the matched quarters. For a two-date question, fetch only the relevant observations.
- Prefer high usable coverage over the study area and dates close to each quarter's midpoint. Use a consistent tie-breaker and log rejected candidates. Scene-wide cloud cover is only a search hint.
- Rank annual means using the same quarters and comparable valid spatial coverage across years. Start with all four quarters required for a full-year ranking. If quarters are missing, show a labelled matched-quarter comparison where possible and withhold an unsupported annual winner. Never turn gaps into zero water.
- A quarterly sample cannot establish a daily minimum. Additional observations may refine a suspected low period within budget. Keep them separate from the quarterly ranking.

## Process each observation

1. Discover Sentinel-2 Level-2A imagery via [Earth Search STAC](https://earth-search.aws.element84.com/v1). Deduplicate overlapping acquisitions and combine adjacent tiles without counting pixels twice.
2. Read B03 and B08 for NDWI, B02/B03/B04 for RGB and SCL for quality. Apply documented offsets and scaling once. Align all dates to a fixed projected grid appropriate to the region. Resample categorical masks with nearest neighbour.
3. Exclude missing, saturated, cloudy, shadowed, cirrus and snow pixels. Reject invalid denominators. Compute NDWI as `(green - NIR) / (green + NIR)`. Start with NDWI above zero, then benchmark the cutoff. SCL water labels cannot serve as independent validation.
4. Calculate area from the projected pixel transform. Report usable coverage alongside visible open-water area. Compare on common valid pixels and reject inadequate overlap. Record gain and loss separately. Inspect floating vegetation and gardens at Dal Lake before attributing a change to loss of open water.
5. Save a measurement ID, scene IDs and dates, source links and attribution, polygon version, grid, mask rules, thresholds, processing version, coverage, units, preview and mask references. Link summaries to their input measurements and rejected dates.

## Reusable measurements

Compute these in Python over a fixed study boundary. Record the grid, usable area and denominator alongside each result.

- **Extent and share.** Sum projected cell areas in km² or hectares. Divide class area by usable area for percentage cover. Report missing area separately.
- **Change.** On the common valid footprint, report gross gain, gross loss and net change (gain minus loss). Divide net change by initial area for relative change. Distinguish percentage change from percentage points of cover.
- **Frequency and seasonality.** Divide water detections per cell by valid observations and show the count. Compare like seasons across years. Sparse quarterly samples cannot prove year-round water. Report shoreline movement only where displacement exceeds mapping uncertainty.
- **Green cover.** Compute NDVI as `(NIR - red) / (NIR + red)` from B08 and B04. Validate a green-cover threshold on seasonally matched imagery. Greenness alone cannot identify forests, crop types or plant health.
- **Ratios and transitions.** Use mutually exclusive classes on shared valid cells. Flag ambiguous pixels separately. Divide open-water area by green area for the water-to-vegetation ratio. Withhold ratios and relative changes with zero denominators. Intersect earlier water with later green cover to map the transition. Show its area and share of earlier water. Vegetation can obscure water underneath.
- **Local comparisons.** Reuse the same operations inside reviewed sectors or buffers. Keep thresholds, resolution and seasonal selection consistent across locations and years.

## Optional B11 analysis

Request Sentinel-2 B11 (SWIR1, Earth Search `swir16`) only for a selected method that uses it. Budget its native 20 m reads and record it in the evidence. Average valid 10 m reflectance over aligned 2 × 2 blocks before computing the index. Require complete blocks and valid B11. Compare methods on a common 20 m footprint.

| Index | Formula | Intended use |
| --- | --- | --- |
| MNDWI | `(green - SWIR1) / (green + SWIR1)` | Compare water masks near built surfaces with NDWI |
| NDBI | `(SWIR1 - NIR) / (SWIR1 + NIR)` | Candidate built surfaces |
| BSI | `((SWIR1 + red) - (NIR + blue)) / ((SWIR1 + red) + (NIR + blue))` | Exposed ground that may resemble built surfaces |
| NDMI | `(NIR - SWIR1) / (NIR + SWIR1)` | Relative vegetation moisture on vegetated pixels |

Keep NDWI as the first ranking method. Require held-out evidence before changing methods. Validate built-up and exposed ground against independent labels across seasons before reporting urban growth. Compare with [Dynamic World](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1) as a candidate classifier if needed. Neither an index cutoff nor a second model provides ground truth.

Defer depth and soil quality. Keep water level, volume, drought and causal claims outside this capability.

## Quarterly square history

After annual preflight, use the confirmed square on one fixed projected grid, normally 10 m. Large two-year jobs use 20 m reflectance overviews with native SCL when needed to fit the budget. Group same-day Sentinel-2 tiles by platform and orbit, using datatake or individual scene when orbit metadata is missing. Only aligned tiles in the selected UTM zone qualify. For two-year histories, compare all pairs within each calendar quarter. Deduplicate identical tile grids within each pass by cloud cover then ID. For repeated passes with the same day, platform and tile grids keep the whole pass with the lowest maximum cloud cover. Use the maximum tile cloud percentage per pass. Prefer pairs within seven days on a common leap-year calendar, with at most 10% cloud and a difference of at most five percentage points. Fallback limits are 15 days, 25% and 15 points. Within each tier minimize 0.4 × maximum cloud / 20 + 0.2 × cloud difference / 20 + 0.4 × days / 30. Break ties by gap, maximum cloud, cloud difference, summed midpoint distance and stable candidate order. Try up to two acquisitions per year per quarter, reusing masks. Accept the first ranked pair with 80% shared usable pixels. Retain the highest-overlap failed pair for gap evidence. Leave a gap if no pair qualifies. The same calendar matching applies in both hemispheres. These thresholds are provisional.

For other histories screen up to two acquisitions per quarter by lowest worst-tile cloud fraction then midpoint distance, with at most four tiles per acquisition. Fill each pixel from the first usable scene in ID order. Prefer the largest usable footprint for the requested indices, then proximity to mid-quarter. Keep rejected candidates and distinguish unscreened dates.

Use SCL 4–6 and NDWI > 0 for water. Single and quarterly vegetation measurements use B08 and B04 with provisional NDVI > 0.3. Combined mode uses all three bands from the same tile per cell and requires finite reflectances and positive denominators for both indices. Count double positives as unclear, neither as other usable, and missing cells separately. Compute water-to-green ratios on exclusive classes. Withhold ratios with no green area. The transition map intersects first-year water with last-year green for each matched quarter. Its display pools blocks to at most 512 pixels per side, prioritising transitions over earlier water. Measurements use full resolution. Seasonal review remains open.

A gap removes that season from every year. Choose the largest subset of quarters with at least 80% of the square valid across every included sample. Break ties by greatest shared coverage, then earliest quarter sequence. Withhold means if no quarter qualifies. Count excluded cells using the last screened SCL value for each unresolved cell after tile overlap. For qualifying subsets show equally weighted matched-season means and report all tied annual minima only for multiple complete years. These are provisional engineering choices. Independent seasonal reference labels are still missing. The selected square can include other water or miss part of the named feature. Quarterly samples cannot establish volume, drought or daily extrema.

For explicit year pairs only, automatically preview the selected matched quarter. Sample both dates from the same projected grid origin at up to 512 pixels per side. Show each date's usable pixels separately. Report values continue to use full-resolution shared coverage. A water-only preview includes NDVI for context while its mask remains based on NDWI.

### Square exploration

Change compares the first and last year on the same matched footprint as the plotted series. Split the projected grid at its row and column midpoints. Withhold each quadrant’s net change below 80% local shared coverage. Frequency instead uses all selected quarterly masks, including dates excluded from ranking. Divide candidate water detections by usable views at each sampled centre. Conflicts in combined analysis remain usable but never count as water. Grey cells have no usable views.

Optional single-scene B11 layers average four clear 10 m pixels before calculating each index. Compare positive MNDWI and NDWI only where both are valid. Show NDMI on valid cells with 20 m NDVI above 0.3. The layers do not alter 10 m measurements. Seasonal validation and shoreline uncertainty remain open.
