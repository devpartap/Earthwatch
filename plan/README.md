# EarthWatch implementation plan

The current [prototype](../core/EarthWatch.py) estimates candidate water inside a 10 × 10 km window near Bhatsa Reservoir from one Sentinel-2 observation. Its window covers only part of the reservoir. An optional B11 run adds an experimental MNDWI view. Use it as a regression case while building the Dal Lake investigation.

The [FastAPI preflight preview](runtime.md#current-anonymous-preview) checks supported questions and resolves one lake, reservoir, city, district, forest or park using local camera points or Nominatim. For annual previews it checks quarterly Sentinel-2 scene availability at the point for proposed water or vegetation analysis. The preview defaults to India. Each request runs independently. Nuxt streams the preview into chat and centers the WebGL globe on resolved targets. After confirmation, users can run [quarterly water, green cover or combined history](analysis.md#quarterly-square-history) or request [one recent or exact-date observation](../core/README.md#one-water-observation). See [feature status](../core/features.md).

## Topics

| Read this | For decisions about |
| --- | --- |
| [Product and interface](product.md) | India scope, globe, chat, report and follow-ups |
| [Geography and budgets](geography.md) | Boundaries, tiling, workload estimation and refusal |
| [Satellite analysis](analysis.md) | Quarterly sampling, masks, comparisons and evidence |
| [Agent and API](runtime.md) | Clarification, orchestration, jobs and progress |
| [Storage and operations](storage.md) | Neon, caching, cost and deployment |
| [Verification](verification.md) | Offline tests, benchmarks and release checks |

## Delivery order

These are planned milestones. Check a box only after verifying its outcome.

- [ ] **Establish a baseline.** Reproduce Bhatsa, extract reusable Python functions and inspect a small sample of Dal Lake masks against a reviewed polygon.
- [ ] **Answer one question in Python.** Build a bounded quarterly Dal Lake history, including rejected dates. Produce a reproducible ranking or an explanation of insufficient evidence.
- [ ] **Connect the conversation.** Run a typed plan through clarification, budget validation, processing and report verification. Exercise the investigation flow with offline fixtures before extending Gemini beyond preflight parsing.
- [ ] **Complete the browser experience.** Connect Nuxt, CesiumJS and the evidence panel. Demonstrate a real comparison, a follow-up, cancellation and an oversized request.
- [ ] **Prepare the showcase.** Measure cold and cached runs, validate storage and quotas, then publish reviewed examples. Expand towards 20–30 curated Indian locations as evidence becomes available.
- [ ] **Map water through time.** Show frequency of observed water, seasonal variation and shoreline movement where resolution permits.
- [ ] **Add green vegetation.** Validate NDVI across matched seasons, then report green area, water-to-vegetation ratios and transitions inside the Dal Lake footprint.
- [ ] **Evaluate B11 for land cover.** Compare the optional 20 m MNDWI view with the water baseline. Review built-up and exposed land together before offering urban expansion. Evaluate vegetation moisture separately.

Defer nationwide processing, scheduled alerts, multi-sensor fusion, autonomous agent teams and adaptive event detectors until a demonstrated need justifies them.
