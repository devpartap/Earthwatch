# EarthWatch implementation plan

The current [prototype](../core/EarthWatch.py) estimates candidate water inside a 10 × 10 km window near Bhatsa Reservoir from one Sentinel-2 observation. Its window covers only part of the reservoir. Use it as a regression case while building the Dal Lake investigation.

The [FastAPI preflight preview](runtime.md#current-anonymous-preview) checks supported questions and streams a globe target for Dal Lake or Bhatsa Reservoir. Each request runs independently. Nuxt streams the preview into chat and centers the WebGL globe on resolved targets. Imagery analysis remains a separate milestone.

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
- [ ] **Connect the conversation.** Run a typed plan through clarification, budget validation, processing and report verification. Exercise the FastAPI flow with offline fixtures before enabling Gemini.
- [ ] **Complete the browser experience.** Connect Nuxt, CesiumJS and the evidence panel. Demonstrate a real comparison, a follow-up, cancellation and an oversized request.
- [ ] **Prepare the showcase.** Measure cold and cached runs, validate storage and quotas, then publish reviewed examples. Expand towards 20–30 curated Indian locations as evidence becomes available.
- [ ] **Add vegetation change as the second capability.** Validate its own metric, seasonal comparisons and limits before offering forest questions.

Defer nationwide processing, scheduled alerts, multi-sensor fusion, autonomous agent teams and adaptive event detectors until a demonstrated need justifies them.
