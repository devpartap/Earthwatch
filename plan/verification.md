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
