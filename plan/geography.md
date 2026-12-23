# Geography and computation budgets

[Plan index](README.md)

## Resolve the study area

1. Resolve the name and country. Offer candidates for ambiguous names. A point locates a place but cannot define its extent.
2. Prefer a reviewed GeoJSON polygon in `regions/`. Otherwise look for a suitable waterbody, protected-area or administrative polygon from a documented source such as HydroLAKES or OpenStreetMap. Record source, licence, date and geometry version. If the outline is unreliable, let the user draw or select a smaller area.
3. Validate coordinates, geometry and complexity on the server. In India-only mode, check containment in the supported India region and flag cross-border features for a narrower selection. Label any partial extent explicitly.
4. Store the original feature and study polygon separately. For lakes, prefer a reviewed historical inundation envelope. As a fallback, try a 20% increase in area using a metric buffer in a suitable projection. Inspect for neighbouring water bodies and missed shorelines. Keep the same approved footprint across dates. Respect user-drawn boundaries.
5. Generate a grid over the study area. Keep intersecting cells, query the catalogue for matching scenes, group reads by asset and request only required raster windows. Mask pixels outside the polygon. Use bounding boxes for retrieval only.

A forest stretching 1,000 km can cross many scenes even if narrow. Reject excessive span before constructing a huge grid. Offer a park, district or user-drawn section. For Karnataka-wide queries, offer a smaller area and explain what the result would cover.

## Current square implementation

`MAX_BBOX_KM` sets the server and editor side limit in whole kilometres (1–100, default 100). For single observations and quarterly histories the server reconstructs the WGS84 square and selects the UTM zone and hemisphere at its centre. Reject squares outside 80°S to 84°N or crossing the 180° meridian before projection. Only `INDIA_ONLY=false` enables worldwide search and analysis. By default the server checks the bundled [Natural Earth geometry](../core/README.md#one-water-observation). Coastal squares may extend beyond the country polygon if their centre is within 10 km of it and they overlap no foreign land. Coastal water counts within the square. Check the projected 10 m window and estimated uncompressed inputs against the transfer budget before discovery. For two-year histories that exceed the 10 m estimate, try a single 20 m grid for all eight dates. Budget two candidates per date with native SCL and two or three 2× reflectance overviews (10 or 14 bytes per cell per date). Reject over-budget grids before discovery and enforce the same live byte and time limits. For a single observation, require coverage by up to four aligned tiles from one pass. Include overlapping source windows in the estimate and cap actual raster reads independently. A valid size alone does not guarantee coverage. Defer feature masking and cross-zone mosaics.

## Budget before retrieval

Start with these experimental limits. Calibrate them using [benchmarks](verification.md).

| Constraint | Initial limit |
| --- | ---: |
| Study area | 10,000 km² (100 × 100 km square) |
| Maximum span | 150 km |
| Sample periods | 24 |
| Remote reads per investigation | 500 MB |
| Active execution including retries | 180 seconds by default (`INVESTIGATION_TIMEOUT_SECONDS`) |
| Agent tool calls | 12 |
| Retries per failed operation | 2 |
| Concurrent investigations across workers | 2 |

Estimate intersecting tiles, source windows, bands, dates, candidate scenes, pixel work, transfer and time. Bound catalogue pagination and check the estimate again after discovery. Deduct reusable measurements. Track real bytes, elapsed time and attempts during execution. Stop scheduling work at the limit and enforce timeouts on reads.

Start at 10 m for small lakes. Benchmark 20 m for medium regions and 50–100 m for large features only when scientifically useful. Coarser output may still require full source reads. Offer a reduced scope, shorter interval or coarser resolution before changing the requested analysis. Never silently sample a subset and report it as the full region.

For [quarterly history](analysis.md#quarterly-square-history), estimate two green, NIR and SCL windows per period before retrieval. Adjacent aligned tiles can contribute within one zone. Actual range reads including overlap share the 500 MB limit across all quarters and resumes.
