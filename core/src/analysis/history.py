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
from satellite.imagery import INVESTIGATION_TIMEOUT_SECONDS, MAX_BYTES, Reads, Unavailable, covering_scenes, grid_window, group_passes, read_band, tile_bounds
from analysis.measurements import GREEN_THRESHOLD, Selection, areas, classify, jpeg, plan_grid, previews, study_grid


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


def mosaic(reads, tiles, epsg, extent, inside, analysis="water", *, preview_stride=None, resolution=10):
    """Fill each cell once, preferring the first valid tile in stable ID order."""
    if preview_stride:
        inside = inside[::preview_stride, ::preview_stride]
        rgb = np.full((3, *inside.shape), np.nan, dtype="float32")
        layers = {"ndvi": np.full(inside.shape, np.nan, dtype="float32")}
        if analysis != "vegetation":
            layers["ndwi"] = np.full(inside.shape, np.nan, dtype="float32")
    classes = np.full(inside.shape, 255, dtype="uint8")
    sources = []
    quality = np.zeros(inside.shape, dtype="uint8")
    for number, tile in enumerate(sorted(tiles, key=lambda t: t["id"]), 1):
        bounds = tile_bounds(tile, extent, resolution)
        if bounds is None:
            continue
        window = grid_window(bounds, extent, resolution)
        if preview_stride:
            # Align every tile to the same sampling origin on the full grid.
            step = preview_stride
            sample = tuple(slice(-axis.start % step, None, step) for axis in window)
            window = tuple(slice(-(-axis.start // step), -(-axis.stop // step)) for axis in window)
        dest = classes[window]
        needed = inside[window] & (dest == 255)
        if not needed.any():
            continue

        def band(name, scene=tile, bounds=bounds):
            reads.timeout()
            data = read_band(reads, scene, name, epsg, bounds, resolution=resolution)
            return data[sample].copy() if preview_stride else data

        if reads.progress:
            reads.imagery_bytes = 0
            reads.imagery_total_bytes = None
            reads.progress("downloading", reads.downloaded, tile=number)
        scl = band("scl")
        quality[window][needed] = scl[needed]
        if not (needed & (scl >= 4) & (scl <= 6)).any():
            continue
        if reads.progress:
            # Each candidate can skip cloudy tiles. Only this tile's bands are known.
            reads.imagery_total_bytes = scl.size * 2 * (3 if analysis == "combined" else 2)
            reads.report_imagery()
        nir = band("nir")
        green = band("green") if analysis != "vegetation" or preview_stride else None
        red = band("red") if analysis != "water" or preview_stride else None
        if reads.progress:
            reads.progress("measuring", reads.downloaded, imagery_bytes=reads.imagery_bytes,
                           imagery_total_bytes=reads.imagery_total_bytes)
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


def pair_rank(left, right):
    # Use a leap year so February 29 exists and March dates match exactly.
    a, b = left["cloud"], right["cloud"]
    gap = abs((left["day"].replace(year=2000) - right["day"].replace(year=2000)).days)
    worst, difference = max(a, b), abs(a - b)
    if gap > 15 or worst > 25 or difference > 15:
        return None
    fallback = gap > 7 or worst > 10 or difference > 5
    score = 0.4 * worst / 20 + 0.2 * difference / 20 + 0.4 * gap / 30
    return fallback, score, gap, worst, difference, left["distance"] + right["distance"]


class History:
    def __init__(self, request):
        self.request = request
        self.bbox, self.epsg, polygon, self.extent, shape = study_grid(request)
        bands = ["nir"]
        if request.analysis != "vegetation":
            bands.append("green")
        if request.analysis != "water":
            bands.append("red")
        self.extent, shape, self.resolution = plan_grid(self.extent, bands, request.periods, candidates=2)
        self.cells_per_km2 = (1000 / self.resolution) ** 2
        self.inside = geometry_mask(
            [polygon],
            shape,
            from_origin(self.extent[0], self.extent[3], self.resolution, self.resolution),
            invert=True,
        )
        self.total = int(self.inside.sum())
        if not self.total:
            raise Unavailable("No grid centres inside this square.")
        self.activity = None
        self.screening = {}
        self.rows = []
        self.pending = {}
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
        if self.request.periods == 8:
            if year == 0:
                first, second = self.sample_pair(q)
                self.pending[q] = second
                row = first
            else:
                row = self.pending.pop(q)
        else:
            row = self.sample_single(year, q)
        self.attempts = 0
        self.activity = None
        self.rows.append(row)
        return row

    def candidates(self, year, q):
        start = date(year, 1 + 3 * q, 1)
        end = (start + timedelta(days=95)).replace(day=1) - timedelta(days=1)
        middle = start + (end - start) // 2
        self.screening = {}
        self.activity = ("search", year, q + 1)
        scenes = covering_scenes(self.reads, self.bbox, start, end, self.epsg)
        options = {}
        for (day, platform, _), tiles in group_passes(scenes, start, end).items():
            # Keep distinct tile footprints in a pass, dropping product variants.
            unique = {}
            for tile in sorted(tiles, key=lambda t: (t["properties"]["eo:cloud_cover"], t["id"])):
                grid = tile["assets"]["green"]
                key = tuple(grid["proj:transform"]), tuple(grid["proj:shape"])
                unique.setdefault(key, tile)
            tiles = list(unique.values())
            # Reprocessed products can also have different datatake IDs.
            # Keep one whole pass per day, platform and footprint, never mix passes.
            footprint = day, platform, frozenset(unique)
            priority = max(t["properties"]["eo:cloud_cover"] for t in tiles), tuple(t["id"] for t in tiles)
            if footprint not in options or priority < options[footprint]["priority"]:
                options[footprint] = dict(day=day, tiles=tiles, distance=abs(day - middle).days,
                                          cloud=priority[0], priority=priority)
        return sorted(options.values(), key=lambda c: (c["cloud"], c["distance"], c["day"], c["priority"]))

    def screen(self, option, candidate, candidates):
        analysis = self.request.analysis
        day = option["day"]
        self.screening = dict(day=day.isoformat(), candidate=candidate, candidates=candidates,
                              tiles=len(option["tiles"]))
        self.activity = ("imagery", day.year, (day.month - 1) // 3 + 1)
        classes, sources, excluded = mosaic(
            self.reads, option["tiles"], self.epsg, self.extent, self.inside, analysis,
            resolution=self.resolution,
        )
        valid = classes != 255
        option["pixels"] = int(valid.sum())
        option["excluded"] = excluded
        option["sources"] = sources
        option["areas"] = areas(analysis, *(int((classes == code).sum()) for code in (1, 2, 3)),
                                cells_per_km2=self.cells_per_km2)
        codes = {"water": (1,), "vegetation": (2,), "combined": (1, 2, 3)}[analysis]
        option["masks"] = (np.packbits(valid), *(np.packbits(classes == code) for code in codes))

    def record(self, year, q, options, chosen, reason="screening limit"):
        rejected = []
        row = dict(year=self.request.years[year], quarter=q + 1, rejected=rejected, pixels=0)
        for option in options:
            if option is chosen and option["pixels"]:
                index = 4 * year + q
                self.masks[index] = option["masks"]
                if self.request.periods > 4 and year in (0, len(self.request.years) - 1):
                    self.preview_tiles[index] = [t for t in option["tiles"] if t["id"] in option["sources"]]
                row.update(day=str(option["day"]), scenes=option["sources"], pixels=option["pixels"],
                           excluded=option["excluded"], **option["areas"])
                continue
            item = dict(day=str(option["day"]), scenes=[t["id"] for t in option["tiles"]], reason=reason)
            if "pixels" in option:
                item.update(pixels=option["pixels"], reason="lower priority or insufficient coverage")
                if not option["pixels"] and not row["pixels"] and "excluded" not in row:
                    row.update(excluded=option["excluded"], screened_day=item["day"])
            rejected.append(item)
        if row["pixels"]:
            row.pop("screened_day", None)
        if self.reads.progress and any("pixels" in option for option in options):
            self.activity = ("imagery", row["year"], row["quarter"])
            self.screening = {}
            self.reads.progress("measuring", self.reads.downloaded, quarter_complete=True)
        return row

    def sample_single(self, year, q):
        options = self.candidates(self.request.years[year], q)
        best = None
        shortlist = sorted(options[:2], key=lambda c: c["distance"])
        for number, option in enumerate(shortlist, 1):
            self.screen(option, number, len(shortlist))
            if best is None or option["pixels"] > best["pixels"]:
                best = option
            if best["pixels"] == self.total:
                break
        return self.record(year, q, options, best)

    def sample_pair(self, q):
        sides = [self.candidates(year, q) for year in self.request.years]
        ranked = []
        for i, left in enumerate(sides[0]):
            for j, right in enumerate(sides[1]):
                rank = pair_rank(left, right)
                if rank is not None:
                    ranked.append((rank, i, j))
        # A paired search can revisit either year, but screens at most two dates per side.
        limits = [min(2, len({pair[side] for pair in ranked})) for side in (1, 2)]
        screened = [set(), set()]
        best, overlap, best_rank = (None, None), -1, None
        for rank, i, j in sorted(ranked):
            pair = sides[0][i], sides[1][j]
            if any(len(seen) >= 2 and index not in seen
                   for seen, index in zip(screened, (i, j))):
                continue
            for seen, index, option, limit in zip(screened, (i, j), pair, limits):
                if index not in seen:
                    self.screen(option, len(seen) + 1, limit)
                    seen.add(index)
            shared = int(np.bitwise_count(pair[0]["masks"][0] & pair[1]["masks"][0]).sum())
            if shared > overlap:
                best, overlap, best_rank = pair, shared, rank
            if shared * 5 >= self.total * 4:
                break
        rows = []
        for year, options in enumerate(sides):
            row = self.record(year, q, options, best[year],
                              "screening limit" if ranked else "no eligible seasonal pair")
            if best_rank is None:
                row["gap_reason"] = "No eligible seasonal pair within 15 days and cloud limits."
            else:
                row.update(fallback=best_rank[0], days_apart=best_rank[2], cloud=best[year]["cloud"])
            rows.append(row)
        return rows

    def preview_pair(self, quarter):
        # Two dates of RGB, NIR and quarter-resolution SCL, before tile overlap.
        if self.reads.downloaded + self.inside.size * (18 if self.resolution >= 20 else 16.5) > MAX_BYTES:
            raise Unavailable("The remaining download budget is too small for both previews.")
        stride = (max(self.inside.shape) + 511) // 512
        left, _, _, top = self.extent
        images = []
        for i in (quarter - 1, self.request.periods - 4 + quarter - 1):
            self.reads.timeout()
            images.append(mosaic(
                self.reads, self.preview_tiles[i], self.epsg, self.extent, self.inside,
                self.request.analysis, preview_stride=stride, resolution=self.resolution,
            ))
        return dict(
            images=images, bbox=self.bbox, preview_stride=stride,
            grid=dict(epsg=self.epsg, transform=[self.resolution, 0, left, 0, -self.resolution, top], shape=self.inside.shape),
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
                        ), cells_per_km2=self.cells_per_km2)
                        green_totals[year] += comparisons[i]["green_pixels"]
                    matched[i] = count / self.cells_per_km2
                    totals[year] += count
        means = {
            year: n / (self.cells_per_km2 * len(quarters))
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
                        km2=n / self.cells_per_km2, share=n / initial if initial else None,
                        image=self.transition_preview(common, earlier, changed),
                    )
        largest = max(map(abs, changes.values()), default=0)
        leaders = [q for q, delta in changes.items() if abs(delta) == largest]
        return {
            "change": breakdown,
            "frequency": self.frequency() if analysis != "vegetation" and self.masks else None,
            "excluded_km2": (self.total - pixels) / self.cells_per_km2,
            "analysis": analysis,
            "green_threshold": GREEN_THRESHOLD if analysis != "water" else None,
            "comparisons": comparisons,
            "green_means": {
                year: n / (self.cells_per_km2 * len(quarters)) for year, n in green_totals.items()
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
        return jpeg(image)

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
                net_km2=(int(gain[region].sum()) - int(loss[region].sum())) / self.cells_per_km2
                if shared and shared * 5 >= total * 4 else None,
            )
        return dict(gain_km2=gained / self.cells_per_km2, loss_km2=lost / self.cells_per_km2,
                    net_km2=(gained - lost) / self.cells_per_km2, zones=zones,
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
            return jpeg(image)

        return dict(samples=len(self.masks), stride=step * (self.resolution // 10),
                    counts=b64encode(np.stack((hits, views), axis=-1)).decode(),
                    water=shade(hits / np.maximum(views, 1)),
                    views=shade(views / len(self.masks)))
