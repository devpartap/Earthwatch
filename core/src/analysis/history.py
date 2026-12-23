"""Quarterly Sentinel-2 samples on a fixed square grid."""

from base64 import b64encode
from collections import defaultdict
from itertools import combinations
from datetime import UTC, date, datetime, timedelta

import numpy as np
from pydantic import Field, model_validator
from rasterio.features import geometry_mask
from rasterio.transform import from_origin

from satellite.catalogue import FIRST_FULL_YEAR
from satellite.imagery import INVESTIGATION_TIMEOUT_SECONDS, MAX_BYTES, Reads, Unavailable, covering_scenes, read_band
from analysis.measurements import GREEN_THRESHOLD, Selection, areas, classify, png, previews, study_grid


class WaterSeries(Selection):
    day: None = None
    first_year: int = Field(strict=True, ge=FIRST_FULL_YEAR)
    last_year: int = Field(strict=True)
    endpoints_only: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def interval(self):
        if (
            self.last_year < self.first_year
            or (self.endpoints_only and self.first_year == self.last_year)
            or (not self.endpoints_only and self.last_year - self.first_year >= 6)
            or self.last_year >= datetime.now(UTC).year
        ):
            raise ValueError("Choose one to six complete years.")
        return self

    @property
    def years(self):
        if self.endpoints_only:
            return (self.first_year, self.last_year)
        return range(self.first_year, self.last_year + 1)

    @property
    def periods(self):
        return 4 * len(self.years)


def mosaic(reads, tiles, epsg, extent, inside, analysis="water", *, preview_stride=None):
    """Fill each cell once, preferring the first valid tile in stable ID order."""
    left, bottom, right, top = extent
    if preview_stride:
        inside = inside[::preview_stride, ::preview_stride]
        rgb = np.full((3, *inside.shape), np.nan, dtype="float32")
        layers = {"ndvi": np.full(inside.shape, np.nan, dtype="float32")}
        if analysis != "vegetation":
            layers["ndwi"] = np.full(inside.shape, np.nan, dtype="float32")
    classes = np.full(inside.shape, 255, dtype="uint8")
    sources = []
    quality = np.zeros(inside.shape, dtype="uint8")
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
        if preview_stride:
            # Align every tile to the same sampling origin on the full grid.
            step = preview_stride
            sample = tuple(slice(-axis.start % step, None, step) for axis in window)
            window = tuple(slice(-(-axis.start // step), -(-axis.stop // step)) for axis in window)
        dest = classes[window]
        needed = inside[window] & (dest == 255)
        if not needed.any():
            continue

        def band(name, scene=tile, bounds=(a, b, c, d)):
            reads.timeout()
            data = read_band(reads, scene, name, epsg, bounds)
            return data[sample].copy() if preview_stride else data

        scl = band("scl")
        quality[window][needed] = scl[needed]
        if not (needed & (scl >= 4) & (scl <= 6)).any():
            continue
        nir = band("nir")
        green = band("green") if analysis != "vegetation" or preview_stride else None
        red = band("red") if analysis != "water" or preview_stride else None
        values, indices = classify(
            nir, scl, needed, green=green if analysis != "vegetation" else None,
            red=red if analysis != "water" else None,
        )
        good = values != 255
        if good.any():
            dest[good] = values[good]
            sources.append(tile["id"])
            if preview_stride:
                if analysis == "water":
                    _, vegetation = classify(nir, scl, good, red=red)
                    indices.update(vegetation)
                for channel, data in zip(rgb, (red, green, band("blue"))):
                    channel[window][good] = data[good]
                for name, data in indices.items():
                    layers[name][window][good] = data[good]
    if preview_stride:
        return previews(layers, classes, inside, rgb)
    # Only count cells still missing after all overlapping tiles have been tried.
    counts = np.bincount(quality[inside & (classes == 255)], minlength=12)
    reasons = {
        "cloud or cirrus": counts[8:11].sum(),
        "cloud shadow": counts[3],
        "snow or ice": counts[11],
        "missing data or tile coverage": counts[0],
        "invalid reflectance": counts[4:7].sum(),
        "dark, defective or unclassified pixels": counts[1] + counts[2] + counts[7],
    }
    return classes, sources, {key: int(n) for key, n in reasons.items() if n}


class History:
    def __init__(self, request):
        self.request = request
        self.bbox, self.epsg, polygon, self.extent, shape = study_grid(request)
        # Two candidates with two or three uint16 bands and quarter-resolution SCL.
        bytes_per_cell = 12.5 if request.analysis == "combined" else 8.5
        if shape[0] * shape[1] * bytes_per_cell * request.periods > MAX_BYTES:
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
        self.preview_tiles = {}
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
        start = date(self.request.years[year], 1 + 3 * q, 1)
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
            analysis = self.request.analysis
            classes, sources, excluded = mosaic(
                self.reads, tiles, self.epsg, self.extent, self.inside, analysis
            )
            valid = classes != 255
            count = int(valid.sum())
            score = count, -abs((day - middle).days)
            if not count and not best and "excluded" not in row:
                row.update(excluded=excluded, screened_day=str(day))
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
            if self.request.periods > 4 and year in (0, len(self.request.years) - 1):
                self.preview_tiles[len(self.rows)] = [t for t in tiles if t["id"] in sources]
            best = score
            row.pop("screened_day", None)
            row.update(
                day=str(day),
                scenes=sources, excluded=excluded,
                pixels=count,
                **areas(analysis, *(int((classes == code).sum()) for code in (1, 2, 3))),
            )
            codes = {"water": (1,), "vegetation": (2,), "combined": (1, 2, 3)}[analysis]
            masks = (np.packbits(valid), *(np.packbits(classes == code) for code in codes))
        if masks is not None:
            self.masks[len(self.rows)] = masks
        self.attempts = 0
        self.rows.append(row)
        return row

    def preview_pair(self, quarter):
        # Two dates of RGB, NIR and quarter-resolution SCL, before tile overlap.
        if self.reads.downloaded + self.inside.size * 16.5 > MAX_BYTES:
            raise Unavailable("The remaining download budget is too small for both previews.")
        stride = (max(self.inside.shape) + 511) // 512
        left, _, _, top = self.extent
        images = []
        for i in (quarter - 1, self.request.periods - 4 + quarter - 1):
            self.reads.timeout()
            images.append(mosaic(
                self.reads, self.preview_tiles[i], self.epsg, self.extent, self.inside,
                self.request.analysis, preview_stride=stride,
            ))
        return dict(
            images=images, bbox=self.bbox, preview_stride=stride,
            grid=dict(epsg=self.epsg, transform=[10, 0, left, 0, -10, top], shape=self.inside.shape),
        )

    def compare(self):
        # Choose by coverage alone, before looking at water or green area.
        shared = {}
        coverage = {}
        for q in range(4):
            mask = np.packbits(self.inside)
            for i in range(q, self.request.periods, 4):
                if i not in self.masks:
                    coverage[q + 1] = None
                    break
                mask &= self.masks[i][0]
            else:
                n = int(np.bitwise_count(mask).sum())
                coverage[q + 1] = n
                if n * 5 >= self.total * 4:
                    shared[q] = mask

        quarters, pixels = (), 0
        for size in range(len(shared), 0, -1):
            for group in combinations(shared, size):
                candidate = shared[group[0]].copy()
                for q in group[1:]:
                    candidate &= shared[q]
                n = int(np.bitwise_count(candidate).sum())
                if n * 5 >= self.total * 4 and n > pixels:
                    quarters, pixels, common = group, n, candidate
            if quarters:
                break
        matched = {}
        analysis = self.request.analysis
        comparisons = {}
        transitions = {}
        totals = defaultdict(int)
        green_totals = defaultdict(int)
        if pixels >= 0.8 * self.total:
            for i, (_, primary, *extra) in self.masks.items():
                if i % 4 in quarters:
                    year = self.rows[i]["year"]
                    count = int(np.bitwise_count(common & primary).sum())
                    if extra:
                        comparisons[i] = areas(analysis, count, *(
                            int(np.bitwise_count(common & mask).sum()) for mask in extra
                        ))
                        green_totals[year] += comparisons[i]["green_pixels"]
                    matched[i] = count / 10000
                    totals[year] += count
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
        breakdown = {}
        if len(means) > 1:
            for q in quarters:
                end = len(self.rows) - 4 + q
                names = ("water", "green") if comparisons else (
                    "green" if analysis == "vegetation" else "water",
                )
                breakdown[q + 1] = {
                    name: self.change(common, self.masks[q][k], self.masks[end][k])
                    for k, name in enumerate(names, 1)
                }
                first = matched[q]
                last = matched[end]
                changes[q + 1] = round(last - first, 4)
                if comparisons:
                    earlier = common & self.masks[q][1]
                    changed = earlier & self.masks[end][2]
                    n = int(np.bitwise_count(changed).sum())
                    initial = comparisons[q]["water_pixels"]
                    transitions[q + 1] = dict(
                        km2=n / 10000, share=n / initial if initial else None,
                        image=self.transition_preview(common, earlier, changed),
                    )
        largest = max(map(abs, changes.values()), default=0)
        leaders = [q for q, delta in changes.items() if abs(delta) == largest]
        return {
            "change": breakdown,
            "frequency": self.frequency() if analysis != "vegetation" and self.masks else None,
            "excluded_km2": (self.total - pixels) / 10000,
            "analysis": analysis,
            "green_threshold": GREEN_THRESHOLD if analysis != "water" else None,
            "comparisons": comparisons,
            "green_means": {
                year: n / (10000 * len(quarters)) for year, n in green_totals.items()
            },
            "transitions": transitions,
            "largest_change_quarter": leaders[0] if len(changes) > 1 and len(leaders) == 1 else None,
            "quarter_change_km2": changes,
            "mean_change_km2": (
                round(means[self.request.last_year] - means[self.request.first_year], 6)
                if self.request.endpoints_only and means else None
            ),
            "common_pixels": pixels,
            "quarter_pixels": coverage,
            "quarters": [q + 1 for q in quarters],
            "matched": matched,
            "means": means,
            "minima": minima,
        }

    def transition_preview(self, common, earlier, changed):
        # North-up grid. Pool for display so isolated transitions stay visible.
        h, w = self.inside.shape
        step = (max(h, w) + 511) // 512

        def pooled(bits):
            cells = np.unpackbits(bits, count=h * w).reshape(h, w)
            padded = np.pad(cells, ((0, -h % step), (0, -w % step)))
            return padded.reshape(padded.shape[0] // step, step, -1, step).any(axis=(1, 3))

        valid = pooled(common)
        image = np.full((*valid.shape, 3), (60, 65, 75), dtype=np.uint8)
        image[valid] = (244, 235, 213)
        image[pooled(earlier)] = (0, 160, 235)
        image[pooled(changed)] = (35, 175, 87)
        return png(image)

    def change(self, common, before, after):
        def cells(bits):
            return np.unpackbits(bits, count=self.inside.size).reshape(self.inside.shape)

        initial = int(np.bitwise_count(before & common).sum())
        gain = cells(common & after & ~before)
        loss = cells(common & before & ~after)
        gained, lost = int(gain.sum()), int(loss.sum())
        h, w = self.inside.shape
        zones = {}
        valid = cells(common)
        for name, region in zip(("NW", "NE", "SW", "SE"), (
            np.s_[:h//2, :w//2], np.s_[:h//2, w//2:],
            np.s_[h//2:, :w//2], np.s_[h//2:, w//2:],
        )):
            shared = int(valid[region].sum())
            total = int(self.inside[region].sum())
            zones[name] = dict(
                shared=shared, total=total,
                net_km2=(int(gain[region].sum()) - int(loss[region].sum())) / 10000
                if shared and shared * 5 >= total * 4 else None,
            )
        return dict(gain_km2=gained / 10000, loss_km2=lost / 10000,
                    net_km2=(gained - lost) / 10000, zones=zones,
                    relative=(gained - lost) / initial if initial else None)

    def frequency(self):
        # Sample the same grid centres every time. Keep gaps out of both counts.
        step = (max(self.inside.shape) + 511) // 512
        views = np.zeros_like(self.inside[::step, ::step], dtype=np.uint8)
        hits = np.zeros_like(views)
        for valid, water, *_ in self.masks.values():
            for target, bits in ((views, valid), (hits, valid & water)):
                target += np.unpackbits(bits, count=self.inside.size).reshape(self.inside.shape)[::step, ::step]
        def shade(values):
            image = np.empty((*views.shape, 3), dtype=np.uint8)
            for channel, ends in enumerate(((244, 0), (235, 105), (213, 185))):
                image[..., channel] = np.interp(values, [0, 1], ends)
            image[views == 0] = (60, 65, 75)
            return png(image)

        return dict(samples=len(self.masks), stride=step,
                    counts=b64encode(np.stack((hits, views), axis=-1)).decode(),
                    water=shade(hits / np.maximum(views, 1)),
                    views=shade(views / len(self.masks)))
