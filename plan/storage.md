# Storage, caching and deployment

[Plan index](README.md)

Target ₹0/month for development and stay within free allowances for the showcase. Verify current quotas, billing requirements and data transfer costs before enabling hosted services. Keep a local path for every demonstration that would otherwise depend on paid access.

## What to store

| Location | Contents |
| --- | --- |
| Versioned GeoJSON in Git | Reviewed regions, attribution and boundary history |
| Neon Free PostgreSQL with PostGIS | Searchable geometries, investigations, job status, conversation checkpoints, scene metadata, measurements and asset references |
| Local files, then private object storage if needed | Compressed previews, masks, overlays and published evidence manifests |
| Temporary worker storage | Raw raster windows and disposable intermediates |

Anonymous investigations live in IndexedDB in the current browser profile. History lists lightweight entries and thumbnails. Separate fields hold the question, conversation, square, camera, results and JPEG preview Blobs. The current navigation entry identifies the investigation on refresh. A fresh visit opens the globe. Browser eviction or clearing site data can remove history. No history is synced to the server. The server storage table describes possible future deployment. For long-running or resumable investigations, start with one local Python worker and a PostgreSQL queue. Persist [job stage and status](runtime.md#when-to-introduce-jobs) alongside ordered events for replay. Claim work atomically and recover expired claims. Avoid Redis and continuous database polling while idle. Keep large arrays out of LangGraph checkpoints. Expire abandoned conversations and temporary assets while retaining evidence referenced by published examples.

## Reuse and recovery

- Cache catalogue results separately from measurements. Refresh searches for recent dates so late observations can be discovered.
- Key a measurement by source items and processing versions, geometry, grid, bands, quality rules, algorithm and parameters. Reuse matching quarters across questions. Invalidate affected comparisons when any input changes.
- Write and verify assets before marking an observation complete. Resume only missing work after interruption. Publish a versioned manifest after verifying all references. Keep the previous version available for rollback.
- Precompute reviewed examples locally. Label cache hits in the UI. If inference quota runs out, keep measurements and published reports accessible.

## Hosting

Use local Nuxt and FastAPI for development. [Firebase Hosting and Nitro](../app/README.md#firebase-deployment) serve the showcase in earthwatch-61f71. The public Gen 2 function in Mumbai authenticates to the [private Cloud Run API](../core/README.md#cloud-run-api) with its runtime identity. Long API streams go directly to the function. Evaluate Cloud Run Jobs for bounded processing and a free allowance such as Cloudflare R2 for evidence. Choose hosted components only after measuring usage. Treat remote container disk as disposable.

Keep service credentials server-side, scope storage access per role and restrict public traffic by session and global quotas. Set instance caps, timeouts and daily usage ceilings. Disable new remote work when allowances run out. Budget alerts alone cannot cap spending. Document project, region, costs, rollback and teardown before deployment.
