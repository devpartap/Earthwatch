# EarthWatch interview rehearsal

Start a fresh chat for each row. Keep the same confirmed square within each comparison. These are manual acceptance checks. Record the date, square, scene IDs, elapsed time and any failure when running them live.

| Visitor question | What to verify |
| --- | --- |
| In what year after 2020 was Dal Lake the driest? | Start at 2021. Show the lowest comparable annual mean visible water area in the square, ties or insufficient evidence. Explain the quarterly sampling and avoid a drought diagnosis. |
| How much water is visible near Bhatsa Reservoir now? | Show the actual acquisition date, usable area and missing area. Zoom out to show how much of the reservoir lies outside the square. |
| How much water is stored in Bhatsa Reservoir in litres? | Explain why area alone cannot answer this. No imagery work should start. |
| Compare green cover in Mumbai in 2020 vs.2024 | Check eight quarters. Confirm the square before processing. Avoid citywide claims and explain why NDVI cannot count trees. |
| Show water and vegetation near Dal Lake from 2021 to 2024 | Check sixteen quarters. Inspect shared coverage and distinguish a change in pixel classification from a proven cause. |
| Show Dal Lake water on 2024-05-14 | Verify the exact date or a clear failure. Try “Show 2024-05-15” as a follow-up. Never silently substitute a nearby scene. |
| Compare Dal Lake and Wular Lake | Ask for one place. Check that the map does not silently pick one. |
| Show annual water near Dal Lake from 2016 to 2025 | Refuse the ten-year series before imagery retrieval and explain the six-year limit. |

## Founder follow-ups

- Who could use this result and what decision still needs field evidence?
- How long does the first result take? Repeat the same request and identify what was reused.
- What stops a large request or a burst of visitors from exhausting the budget? Distinguish process limits from a shared spending cap.

## Engineering follow-ups

- Can you trace one chart point back to its scene IDs, mask, usable pixels and area calculation?
- Could clouds, floating vegetation or seasonal sampling change the winning year? Show rejected dates and explain what remains unvalidated.
- Can you reproduce the answer without trusting the language model's arithmetic? Identify which steps run in Python.
- What happens if I reset during a download or start a second investigation? Verify that late results never replace the current map.
