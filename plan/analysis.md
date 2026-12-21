# Satellite analysis and evidence

[Plan index](README.md)

## Define the comparison

For “after 2020”, start in 2021. For the initial demo compare 2021–2025, the five complete years in the example. Resolve relative dates at request time. Disclose any scope limit and list partial years separately. Ask before narrowing an explicit range.

- Default to calendar quarters, one selected acquisition per quarter and up to 20 selections for five years. For a two-date question, fetch only the relevant observations.
- Prefer high usable coverage over the study area and dates close to each quarter's midpoint. Use a consistent tie-breaker and log rejected candidates. Scene-wide cloud cover is only a search hint.
- Rank annual means using the same quarters and comparable valid spatial coverage across years. Start with all four quarters required for a full-year ranking. If quarters are missing, show a labelled matched-quarter comparison where possible and withhold an unsupported annual winner. Never turn gaps into zero water.
- A quarterly sample cannot establish a daily minimum. Additional observations may refine a suspected low period within budget. Keep them separate from the quarterly ranking.

## Process each observation

1. Discover Sentinel-2 Level-2A imagery via [Earth Search STAC](https://earth-search.aws.element84.com/v1). Deduplicate overlapping acquisitions and combine adjacent tiles without counting pixels twice.
2. Read B03 and B08 for NDWI, B02/B03/B04 for RGB and SCL for quality. Apply documented offsets and scaling once. Align all dates to a fixed projected grid appropriate to the region. Resample categorical masks with nearest neighbour.
3. Exclude missing, saturated, cloudy, shadowed, cirrus and snow pixels. Reject invalid denominators. Compute NDWI as `(green - NIR) / (green + NIR)`. Start with NDWI above zero, then benchmark the cutoff. SCL water labels cannot serve as independent validation.
4. Calculate area from the projected pixel transform. Report usable coverage alongside visible open-water area. Compare on common valid pixels and reject inadequate overlap. Record gain and loss separately. Inspect floating vegetation and gardens at Dal Lake before attributing a change to loss of open water.
5. Save a measurement ID, scene IDs and dates, source links and attribution, polygon version, grid, mask rules, thresholds, processing version, coverage, units, preview and mask references. Link summaries to their input measurements and rejected dates.

Keep water level, volume, drought and causal claims outside this capability. Benchmark alternative masks only if the baseline fails reviewed examples. For later vegetation work, validate NDVI against comparable seasons before making any forest-change claim.
