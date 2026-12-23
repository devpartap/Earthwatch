# Product and interface

[Plan index](README.md)

## Current map preview

The Nuxt preview uses a custom WebGL globe. When Python resolves a camera target, load the MapLibre destination view with OpenFreeMap tiles during the flight. Show the editable square once the destination and region are ready. For single requests, confirmation runs a recent search or the specified UTC day. Present the result as a chat reply and keep the composer visible for explanations, layer switches and new observations. Change date opens an optional UTC picker. Use the analysis from the question (water, green cover or both). Keep confirmation focused on the place, square dimensions and any explicit dates. Show true colour, the selected NDWI and/or NDVI layers and a classified mask. Reproject the previews onto MapLibre and keep the observation date separate from the background mosaic. Both single observations and annual comparisons use a left panel that becomes a collapsible bottom sheet on mobile. The annual reply uses an SVG line per year with selectable quarters, dated measurements and gaps for excluded quarters. Show archive search, imagery download with cumulative MB, then measurement. Report the measured areas, usable coverage and excluded area. Keep measurements scoped to the selected square. Group sources, methods, limitations and pixel counts under Info, collapsed by default. Keep coverage gaps visible in the report. Keep the globe available on map failure. Show the point and attribution without implying an approved boundary. Keep the default Earth view separate from investigation evidence. Label its EOX Sentinel-2 mosaic with the source year, independent of the proposed comparison.

## First investigation

> In what year after 2020 was Dal Lake the driest?

1. Open a full-screen, slowly rotating CesiumJS globe with a bottom chat box and a few supported Indian examples. Build in Nuxt and TypeScript. Load the globe on the client, support pausing rotation and respect reduced motion.
2. Stop rotation on interaction. Fly to Dal Lake in Srinagar once resolved. Highlight the lake and the fixed study boundary. Let the user correct the selection.
3. Explain that the proposed comparison uses average visible open-water area across comparable quarters. Ask if the user means a different measure when this would change the investigation. Show the exact years being compared.
4. Stream actual milestones and counts, including cached observations, rejected dates and retries. Offer cancellation. Aim for a first cached comparison within 60 seconds and 1–3 minutes for a new bounded investigation.
5. Present the supported conclusion first, including uncertainty or missing evidence. Show a quarterly ECharts timeline, annual summaries, before/after imagery, a change overlay, scale and legend. Selecting a point synchronises the map and evidence panel.
6. Let visitors inspect scene IDs, acquisition dates, masks, valid coverage, methods, attribution and rejection reasons. Provide shareable links for published examples. Keep private conversation history out of public links.
7. Handle “Which part changed most?” using the same region and dates. Show loss and gain over the common usable footprint. Ask which dates to compare if the selection is ambiguous.

## Follow-up investigations

After the first water ranking, let visitors explore the same evidence through progressively validated questions.

| Question | Result |
| --- | --- |
| Where was water seen most often? | Frequency map with valid observation counts |
| How many km² changed between two summers? | Gain, loss, net change and percentage change |
| What was the ratio of water to green cover? | Both areas, their ratio and unclassified area |
| Where did open water give way to visible vegetation? | Transition overlay and paired imagery for checking floating gardens |
| How much land within 500 m of a lake became built-up? | Validated land-cover changes in a fixed buffer |

Let chat refine the boundary, buffer, dates, season, sampling interval, baseline, grouping and units. Show the active choices. Offer RGB, index and change views. Keep experimental threshold comparisons separate from published results. Check support and budget again before rerunning.

## Scope

Keep the globe global and default to India for search and analysis. Allow worldwide use with `INDIA_ONLY=false`. Support only validated capabilities. Offer smaller nearby regions for oversized requests, map selection for unresolved boundaries and supported Indian examples for out-of-scope locations. Explain when a question needs unavailable data such as water levels or rainfall.

Keep chat and evidence usable on mobile and by keyboard. Provide a text and table view if the globe fails. Distinguish loading, missing imagery, insufficient evidence, cancellation and provider failure.

Multi-year reports automatically show a draggable map divider for matched quarters. Label both scene dates and switch both sides together between RGB, NDVI, mask and NDWI where applicable. Cache viewed pairs in the mounted report. Compare the first and last years on the map. Show loading through image alignment. Keep cumulative data usage and unit controls in the header.
