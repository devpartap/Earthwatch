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

Leave `MAX_BBOX_KM` unset by default. A positive whole-kilometre value limits the server and editor. For single observations and quarterly histories the server reconstructs the WGS84 square and selects the UTM zone and hemisphere at its centre. Reject squares outside 80°S to 84°N or crossing the 180° meridian before projection. Only `INDIA_ONLY=false` enables worldwide search and analysis. By default the server checks the bundled [Natural Earth geometry](../core/README.md#one-water-observation). Coastal squares may extend beyond the country polygon if their centre is within 10 km of it and they overlap no foreign land. Coastal water counts within the square. Choose the finest of 10, 20, 40, 80, 160 and 320 m whose padded projected grid fits 350 MB. Budget two bytes per unique reflectance band plus one SCL byte per cell, multiplied by periods and candidate count. Use two candidates per quarter and one winning acquisition for single observations including RGB and NIR with optional B11. Keep one grid across all dates. Require matching overviews for each source relative to its native resolution. Check overlap and recent mask reads for single observations after discovery. Keep actual transfer and time limits for every path. Defer cross-zone mosaics and feature masking.

## Budget before retrieval

Start with these experimental limits. Calibrate them using [benchmarks](verification.md).

| Constraint | Initial limit |
| --- | ---: |
| Projected input estimate | 350 MB |
| Sample periods | 24 |
| Remote reads per investigation | 500 MB |
| Active execution including retries | 180 seconds by default (`INVESTIGATION_TIMEOUT_SECONDS`) |
| Agent tool calls | 12 |
| Retries per failed operation | 2 |
| Concurrent investigations across workers | 2 |

Estimate intersecting tiles, source windows, bands, dates, candidate scenes, pixel work, transfer and time. Bound catalogue pagination and check the estimate again after discovery. Deduct reusable measurements. Track real bytes, elapsed time and attempts during execution. Stop scheduling work at the limit and enforce timeouts on reads.

Display the chosen resolution and flag potential loss of small features. Never silently sample a subset and report it as the full region.

For [quarterly history](analysis.md#quarterly-square-history), estimate two green, NIR and SCL windows per period before retrieval. Adjacent aligned tiles can contribute within one zone. Actual range reads including overlap share the 500 MB limit across all quarters and resumes.
