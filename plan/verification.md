# Verification and showcase readiness

[Plan index](README.md)

## Scientific checks

- Reproduce the original Bhatsa window. Inspect RGB, quality masks, alignment and shoreline classification on ten representative acquisitions before expanding the history.
- Review Dal Lake across seasons, including floating vegetation, cloud, shadow and stable shoreline cases. Record scene IDs, labels, reviewer uncertainty and sample size. Keep tuning dates separate from held-out dates.
- Test scaling, invalid denominators, projected area, overlap, duplicate tiles, missing quarters, incomplete years and ties. Check that missing shoreline pixels cannot become apparent losses.
- Report coverage and rejected dates. Use spatial IoU only with independent reference masks. Record how sensitive the annual ranking is to the cutoff and selected dates. Explain uncertainty if small changes reverse the result.

## Follow-up checks

- Test synthetic gain and loss that cancel out, water-to-green transitions, conflicting labels, zero denominators and unequal observation counts. Verify that missing cells never count as land.
- Verify the default Bhatsa run skips B11. Check 2 × 2 reflectance averaging, invalid cells and native 20 m alignment in the optional run. Compare NDWI and MNDWI on matched dates against reviewed shorelines before changing the baseline.
- Hold out seasonal examples of floating gardens, bare ground, construction and established built surfaces. Record class confusion and inspect apparent transitions before enabling each question.

## Software checks

- Keep a small offline fixture with provenance in `core/tests/fixtures/`. Label synthetic cases. Use fake catalogue and model responses for deterministic tests. Keep real published evidence separate.
- Use pytest for plan validation, boundaries, retries, timeouts, interrupted runs, stale cache entries and invalid report citations. Compare resumed and uninterrupted outputs. Verify oversized requests stop before raster downloads.
- Use Vitest for frontend states and Playwright for the Dal Lake flow. Clarify the metric, inspect actual progress, open an observation and verify the map, chart and report reference the same date. Try a follow-up, a cancelled run, a failed provider and an out-of-scope query.
- Verify that reconnecting restores progress, private results stay session-scoped and published links work without credentials.

## Benchmark and release

Record commit, configuration, region, dates, source IDs and hardware in `benchmarks/`. Start on CPU with a target of four cores and 2 GiB RAM. Measure elapsed time, CPU time, peak worker memory, transferred bytes, cache hits, retries, model calls and storage growth for cold and warm runs. Separate estimated costs from actual spending.

Exercise the 180-second cutoff with a slow provider. Confirm that partial results list every skipped period and withhold unsupported rankings. Adjust the [initial budgets](geography.md) from measured results. Mark unavailable metrics explicitly.

Before publishing, reproduce one real investigation from its manifest, check source attribution and inspect the report against the underlying masks. Document setup, limitations, benchmark results and unresolved issues in the root README or linked reports.

## Single observation checks · 2026-12-22

The offline suite passed 118 tests with `MAX_BBOX_KM=5` in the parent environment. Tests set their own limits and cover synthetic raster reads, quality exclusions, scaling, geometry, exact-date selection and API failures. The Nuxt build and two square tests passed. Chromium at 1200 and 390 px used a mocked preflight stream and local map style with the real observation API and Earth Search. Checked resizing an oversized square, confirming, requesting a missing date, retrying 14 May 2024, switching layers and editing the area. Live [Dal Lake and Bhatsa examples](../core/README.md#live-checks) verify retrieval and calculation. The overlay revision passed the Nuxt build and offline square and raster alignment checks at full and sampled preview strides. Chromium replayed fresh Python responses for 13 and 14 May with simulated preflight. Desktop and touch-sized checks covered date suggestions, map layers, opacity, visibility, download, details, collapse, edit during processing, reset and Escape. A separate desktop run switched between live OpenFreeMap and EOX backgrounds. Independent shoreline validation, large-window benchmarking and annual comparisons remain open.

### Recent search and follow-ups · 2026-12-22

The offline Python suite passed 134 tests, including month-end handling, local quality versus tile cloud cover, bounded screening, typed follow-ups and explicit dates. The Nuxt production build and four frontend tests passed. A live [Bhatsa search](../core/README.md#live-checks) found 45 compatible scenes from 22 September through 22 December 2026. It checked six local quality masks and selected 12 December. Chromium at 390 × 820 and 1200 × 820 replayed that result with simulated preflight, follow-up actions, background tiles and a missing-date response. Checked automatic measurement, explanations, mask switching without refetching imagery, date changes, nearby-date recovery, technical details, collapse, reset, reconfirmation and Escape. Separate live LangChain calls classified recent and dated requests, a new place, exclusions, a layer switch and a date follow-up.

## Worldwide checks on 22 December 2026

With `INDIA_ONLY=false`, the live parser and location resolver returned Lake Tahoe (USA), São Paulo (Brazil) and Auckland (New Zealand). Separate recent observation requests at the resolved centres returned HTTP 200 for 1 km squares. The selected scenes were [Lake Tahoe](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_11SKD_20261214_0_L2A), [São Paulo](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2B_23KLQ_20260927_0_L2A) and [Auckland](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/S2C_60HUE_20261123_0_L2A). These checks verify retrieval and processing only.

A direct 1 km square at 46.21° N, 6.16° E near Geneva had no compatible tile. The grid selected UTM 32N while the inspected scenes used 31N. Keep this as a regression case for future support across zone boundaries.
