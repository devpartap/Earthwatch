"""Quarterly Sentinel-2 samples on a fixed square grid."""

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

import numpy as np
from pydantic import Field, model_validator
from rasterio.features import geometry_mask
from rasterio.transform import from_origin

from catalogue import FIRST_FULL_YEAR
from imagery import INVESTIGATION_TIMEOUT_SECONDS, MAX_BYTES, Reads, Unavailable, covering_scenes, read_band
from measurements import Selection, study_grid, water_index


class WaterSeries(Selection):
    day: None = None
    first_year: int = Field(strict=True, ge=FIRST_FULL_YEAR)
    last_year: int = Field(strict=True)

    @model_validator(mode="after")
    def interval(self):
        if (
            not 0 <= self.last_year - self.first_year < 6
            or self.last_year >= datetime.now(UTC).year
        ):
            raise ValueError("Choose one to six complete years.")
        return self

    @property
    def periods(self):
        return 4 * (self.last_year - self.first_year + 1)


def mosaic(reads, tiles, epsg, extent, inside):
    """Fill each cell once, preferring the first valid tile in stable ID order."""
    left, bottom, right, top = extent
    index = np.full(inside.shape, np.nan, dtype="float32")
    sources = []
    for tile in sorted(tiles, key=lambda t: t["id"]):
        grid = tile["assets"]["green"]
        h, w = grid["proj:shape"]
        dx, _, x, _, dy, y = grid["proj:transform"][:6]
        a, b, c, d = map(
            int,
            (
                max(x, left),
                max(y + h * dy, bottom),
                min(x + w * dx, right),
                min(y, top),
            ),
        )
        if a >= c or b >= d or any(v % 20 for v in (a, b, c, d)):
            continue
        window = np.s_[
            (top - d) // 10 : (top - b) // 10, (a - left) // 10 : (c - left) // 10
        ]
        dest = index[window]
        needed = inside[window] & np.isnan(dest)
        if not needed.any():
            continue

        def band(name, scene=tile, bounds=(a, b, c, d)):
            reads.timeout()
            return read_band(reads, scene, name, epsg, bounds)

        scl = band("scl")
        if not (needed & (scl >= 4) & (scl <= 6)).any():
            continue
        values = water_index(band("green"), band("nir"), scl, needed)
        good = np.isfinite(values)
        if good.any():
            dest[good] = values[good]
            sources.append(tile["id"])
    return index, sources


class History:
    def __init__(self, request):
        self.request = request
        self.bbox, self.epsg, polygon, self.extent, shape = study_grid(request)
        # Two acquisition candidates, green + NIR + quarter-resolution SCL.
        if shape[0] * shape[1] * 8.5 * request.periods > MAX_BYTES:
            raise Unavailable(
                "Estimated history exceeds 500 MB. Reduce the square or year range."
            )
        self.inside = geometry_mask(
            [polygon],
            shape,
            from_origin(self.extent[0], self.extent[3], 10, 10),
            invert=True,
        )
        self.total = int(self.inside.sum())
        if not self.total:
            raise Unavailable("No grid centres inside this square.")
        self.rows = []
        self.masks = {}
        self.reads = Reads()
        self.remaining = INVESTIGATION_TIMEOUT_SECONDS
        self.attempts = 0
        self.result = None
        self.expires = float("inf")

    def sample(self):
        if self.attempts >= 3:
            raise Unavailable(
                "Quarter retry limit reached. Edit the area to start again."
            )
        self.attempts += 1
        year, q = divmod(len(self.rows), 4)
        start = date(self.request.first_year + year, 1 + 3 * q, 1)
        end = (start + timedelta(days=95)).replace(day=1) - timedelta(days=1)
        middle = start + (end - start) // 2
        groups = defaultdict(list)
        for tile in covering_scenes(
            self.reads, self.bbox, start, end, self.epsg, self.extent, partial=True
        ):
            p = tile["properties"]
            day = date.fromisoformat(p["datetime"][:10])
            if start <= day <= end:
                groups[
                    day,
                    p.get("platform"),
                    p.get("sat:relative_orbit", p.get("s2:datatake_id", tile["id"])),
                ].append(tile)

        def priority(pair):
            (day, *_), tiles = pair
            return (
                max(t["properties"]["eo:cloud_cover"] for t in tiles),
                abs(day - middle),
                day,
                min(t["id"] for t in tiles),
            )

        rejected = []
        row = {"year": start.year, "quarter": q + 1, "rejected": rejected, "pixels": 0}
        best = masks = None
        ranked = sorted(groups.items(), key=priority)
        # Within the shortlist, try the closest date first. Full coverage
        # then proves that no further read can improve the selection.
        ranked[:2] = sorted(ranked[:2], key=lambda pair: abs(pair[0][0] - middle))
        for i, ((day, *_), tiles) in enumerate(ranked):
            candidate = {"day": str(day), "scenes": [t["id"] for t in tiles]}
            if i >= 2 or len(tiles) > 4:
                rejected.append(dict(**candidate, reason="screening limit"))
                continue
            if row["pixels"] == self.total:
                rejected.append(
                    dict(
                        **candidate,
                        reason="closer or equal date already has full coverage",
                    )
                )
                continue
            index, sources = mosaic(
                self.reads, tiles, self.epsg, self.extent, self.inside
            )
            valid = np.isfinite(index)
            count = int(valid.sum())
            score = count, -abs((day - middle).days)
            if not count or (best and score <= best):
                rejected.append(
                    dict(
                        **candidate,
                        pixels=count,
                        reason="lower priority or no usable pixels",
                    )
                )
                continue
            if best:
                rejected.append(
                    {
                        "day": row["day"],
                        "scenes": row["scenes"],
                        "pixels": row["pixels"],
                        "reason": "better candidate",
                    }
                )
            best = score
            row.update(
                day=str(day),
                scenes=sources,
                pixels=count,
                water_km2=int((index > 0).sum()) / 10000,
            )
            masks = np.packbits(valid), np.packbits(index > 0)
        if masks is not None:
            self.masks[len(self.rows)] = masks
        self.attempts = 0
        self.rows.append(row)
        return row

    def compare(self):
        quarters = [
            q
            for q in range(4)
            if all(i in self.masks for i in range(q, len(self.rows), 4))
        ]
        common = np.packbits(self.inside)
        for i, (valid, _) in self.masks.items():
            if i % 4 in quarters:
                common &= valid
        pixels = int(np.bitwise_count(common).sum()) if quarters else 0
        matched = {}
        totals = defaultdict(int)
        if pixels >= 0.8 * self.total:
            for i, (_, water) in self.masks.items():
                if i % 4 in quarters:
                    count = int(np.bitwise_count(common & water).sum())
                    matched[i] = count / 10000
                    totals[self.rows[i]["year"]] += count
        means = {
            year: n / (10000 * len(quarters))
            for year, n in sorted(totals.items(), key=lambda item: item[1])
        }
        minima = (
            [y for y, v in means.items() if v == min(means.values())]
            if len(quarters) == 4 and len(means) > 1
            else []
        )
        changes = {}
        if len(means) > 1:
            for q in quarters:
                first = matched[q]
                last = matched[len(self.rows) - 4 + q]
                changes[q + 1] = round(last - first, 4)
        largest = max(map(abs, changes.values()), default=0)
        leaders = [q for q, delta in changes.items() if abs(delta) == largest]
        return {
            "largest_change_quarter": leaders[0] if len(changes) > 1 and len(leaders) == 1 else None,
            "quarter_change_km2": changes,
            "common_pixels": pixels,
            "quarters": [q + 1 for q in quarters],
            "matched": matched,
            "means": means,
            "minima": minima,
        }
