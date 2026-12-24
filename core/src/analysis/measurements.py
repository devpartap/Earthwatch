"""One recent or exact-date, square-scoped Sentinel-2 surface observation."""

import logging
from base64 import b64encode
from calendar import monthrange
from datetime import UTC, date, datetime
from functools import cache
from io import BytesIO
from math import ceil, floor
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.warp import transform_geom

from satellite.catalogue import FIRST_FULL_YEAR, SEARCH
from satellite.imagery import BANDS, MAX_BYTES, Reads, Unavailable, covering_passes, find_scene, grid_window, read_band
from analysis.indices import land_indices_20m, normalized_difference, water_moisture_20m
from investigation.preflight import Analysis, india_only_enabled, max_bbox_km, metres_per_degree, square_bounds


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    side_meters: int = Field(strict=True, ge=10)
    day: date | None = None
    analysis: Analysis = "water"


class ObservationSelection(Selection):
    land_indices: bool = False


@cache
def india():
    area = shapely.from_geojson(Path(__file__).with_name("india.geojson").read_bytes())
    shapely.prepare(area)
    return area


@cache
def foreign_land():
    area = shapely.from_geojson(Path(__file__).with_name("foreign_land.geojson").read_bytes())
    shapely.prepare(area)
    return area


def utm_epsg(latitude, longitude):
    zone = 1 + floor((longitude + 180) / 6)
    # Sentinel-2 uses the widened UTM zones in Norway and Svalbard.
    if 56 <= latitude < 64 and 3 <= longitude < 12:
        zone = 32
    elif 72 <= latitude < 84 and 0 <= longitude < 42:
        zone = 31 + 2 * sum(longitude >= edge for edge in (9, 21, 33))
    return (32600 if latitude >= 0 else 32700) + zone


def study_grid(selection):
    limit = max_bbox_km()
    if limit is not None and selection.side_meters > limit * 1000:
        raise Unavailable(f"Resize the square to at most {limit} km per side.")
    if selection.day and (selection.day.year < FIRST_FULL_YEAR or selection.day > datetime.now(UTC).date()):
        raise Unavailable(f"Choose a date between {FIRST_FULL_YEAR} and today.")
    bounds = square_bounds(selection.latitude, selection.longitude, selection.side_meters)
    bbox = (bounds["west"], bounds["south"], bounds["east"], bounds["north"])
    if bounds["south"] < -80 or bounds["north"] > 84:
        raise Unavailable("Select a square within the supported UTM range of 80°S to 84°N.")
    if bounds["west"] < -180 or bounds["east"] > 180:
        raise Unavailable("Move or shrink the square so it does not cross the 180° meridian.")
    square = shapely.box(*bbox)
    if india_only_enabled() and not india().covers(square):
        centre = shapely.Point(selection.longitude, selection.latitude)
        horizontal, vertical = metres_per_degree(selection.latitude)
        nearest = shapely.shortest_line(centre, india()).coords[-1]
        distance = np.hypot((nearest[0] - centre.x) * horizontal,
                            (nearest[1] - centre.y) * vertical)
        # Generalized country outlines omit coastal waters, including backwaters.
        # Permit nearby coastal squares without permitting foreign land.
        if distance > 10_000 or foreign_land().intersection(square).area > 0:
            raise Unavailable("Select a square in India or its nearby coastal waters, without crossing into another country.")
    epsg = utm_epsg(selection.latitude, selection.longitude)
    # Densify before projection. Only cells centred inside the drawn square count.
    polygon = transform_geom(4326, epsg, shapely.geometry.mapping(square.segmentize(0.01)))
    west, south, east, north = shapely.geometry.shape(polygon).bounds
    left, bottom = floor(west / 20) * 20, floor(south / 20) * 20
    right, top = ceil(east / 20) * 20, ceil(north / 20) * 20
    shape = ((top - bottom) // 10, (right - left) // 10)
    return bbox, epsg, polygon, (left, bottom, right, top), shape


TARGET_BYTES = 350_000_000
RESOLUTIONS = (10, 20, 40, 80, 160, 320)
logger = logging.getLogger("uvicorn.error.earthwatch")


def plan_grid(extent, bands, periods=1, candidates=1):
    """Budget the enclosing projected raster, including padding and one SCL per candidate."""
    left, bottom, right, top = extent
    bands = sorted(set(bands) - {"scl"})
    for resolution in RESOLUTIONS:
        rows = ceil((top - bottom) / resolution)
        cols = ceil((right - left) / resolution)
        cells = rows * cols
        estimate = cells * (2 * len(bands) + 1) * periods * candidates
        if estimate > TARGET_BYTES:
            logger.debug("event=grid_skipped resolution_m=%d cells=%d estimated_bytes=%d",
                         resolution, cells, estimate)
            continue
        logger.info("event=grid_selected projected_km2=%.3f bands=%s mask=scl observations=%d "
                    "candidates=%d resolution_m=%d overview=%dx rows=%d cols=%d "
                    "estimated_bytes=%d target_bytes=%d limit_bytes=%d",
                    (right-left)*(top-bottom)/1e6, ",".join(bands), periods, candidates,
                    resolution, resolution // 10, rows, cols, estimate, TARGET_BYTES, MAX_BYTES)
        return (left, top - rows * resolution, left + cols * resolution, top), (rows, cols), resolution
    raise Unavailable("Even the 320 m grid exceeds the processing budget. Reduce the square or year range.")


def water_index(green, nir, scl, inside):
    valid = inside & (scl >= 4) & (scl <= 6) & np.isfinite(green) & np.isfinite(nir)
    return normalized_difference(green, nir, valid)


def jpeg(colors):
    output = BytesIO()
    Image.fromarray(colors).save(output, format="JPEG", quality=90, subsampling=0)
    return "data:image/jpeg;base64," + b64encode(output.getvalue()).decode()


GREEN_THRESHOLD = 0.3


def classify(nir, scl, inside, green=None, red=None):
    """0 other, 1 water, 2 green, 3 conflicting, 255 excluded."""
    indices = {}
    classes = np.zeros(inside.shape, dtype="uint8")
    valid = inside & (scl >= 4) & (scl <= 6) & np.isfinite(nir)
    if green is not None:
        indices["ndwi"] = water_index(green, nir, scl, inside)
        valid &= np.isfinite(indices["ndwi"])
        classes[indices["ndwi"] > 0] = 1
    if red is not None:
        indices["ndvi"] = normalized_difference(nir, red, valid & np.isfinite(red))
        valid &= np.isfinite(indices["ndvi"])
        classes[indices["ndvi"] > GREEN_THRESHOLD] += 2
    classes[~valid] = 255
    for index in indices.values():
        index[~valid] = np.nan
    return classes, indices


def areas(analysis, water, green, unclear, *, cells_per_km2=10000):
    result = {}
    if analysis != "vegetation":
        result.update(water_pixels=water, water_km2=water / cells_per_km2)
    if analysis != "water":
        result.update(green_pixels=green, green_km2=green / cells_per_km2)
    if analysis == "combined":
        result.update(unclear_pixels=unclear, unclear_km2=unclear / cells_per_km2,
                      water_to_green=water / green if green else None)
    return result


def previews(indices, classes, inside, rgb):
    mask = np.full((*classes.shape, 3), (60, 65, 75), dtype=np.uint8)
    for code, color in enumerate(((244, 235, 213), (0, 160, 235), (35, 175, 87), (245, 153, 47))):
        mask[classes == code] = color
    images = {"mask": jpeg(mask)}
    for key, index in indices.items():
        values = np.clip(np.nan_to_num(index), -1, 1)
        heat = np.empty_like(mask)
        high = (0, 105, 185) if key in ("ndwi", "ndwi20", "mndwi") else (0, 120, 50)
        for channel, ramp in enumerate(zip((145, 75, 20), (255, 250, 230), high)):
            heat[:, :, channel] = np.interp(values, [-1, 0, 1], ramp)
        heat[~np.isfinite(index)] = (60, 65, 75)
        images[key] = jpeg(heat)
    image = np.stack(rgb, axis=-1)
    missing = ~inside | ~np.isfinite(image).all(axis=-1)
    image = (np.clip(np.nan_to_num(image) / 0.3, 0, 1) * 255).astype("uint8")
    image[missing] = (60, 65, 75)
    return dict(rgb=jpeg(image), **images)


def recent_start(end: date) -> date:
    month = end.month - 3
    year = end.year
    if month <= 0:
        year -= 1
        month += 12
    return date(year, month, min(end.day, monthrange(year, month)[1]))


def quality_grid(reads, parts, epsg, extent, shape, resolution):
    """Use one source for all bands of a cell, preferring clear SCL in overlaps."""
    if len(parts) == 1:
        return read_band(reads, parts[0][0], "scl", epsg, extent, resolution=resolution), None
    scl = np.zeros(shape, dtype="uint8")
    owner = np.zeros(shape, dtype="uint16")
    for index, (tile, bounds) in enumerate(parts):
        window = grid_window(bounds, extent, resolution)
        values = read_band(reads, tile, "scl", epsg, bounds, resolution=resolution)
        dest = scl[window]
        use = (dest == 0) | (((dest < 4) | (dest > 6)) & (values >= 4) & (values <= 6))
        dest[use] = values[use]
        owner[window][use] = index
    return scl, owner


def observation_band(reads, parts, owner, key, epsg, extent, resolution):
    step = 2 if resolution == 10 and key == "swir16" else 1
    if owner is None:
        return read_band(reads, parts[0][0], key, epsg, extent, resolution=resolution)
    # SCL and B11 share a 20 m grid. Each aligned 2x2 block has one owner.
    owners = owner[::step, ::step]
    result = np.full(owners.shape, np.nan, dtype="float32")
    for index, (tile, bounds) in enumerate(parts):
        window = grid_window(bounds, extent, resolution * step)
        use = owners[window] == index
        if use.any():
            values = read_band(reads, tile, key, epsg, bounds, resolution=resolution, use=use)
            result[window][use] = values[use]
    return result


def reflectance_bytes(cells, land, resolution):
    # RGB and NIR use the output grid. B11 has a minimum pixel size of 20 m.
    swir_cells = cells // 4 if resolution == 10 else cells
    return 2 * (4 * cells + (swir_cells if land else 0))


def input_bytes(parts, land, resolution):
    cells = sum((c - a) * (d - b) // resolution**2 for _, (a, b, c, d) in parts)
    quality = cells // 4 if resolution == 10 else cells
    return quality, reflectance_bytes(cells, land, resolution)


def recent_scene(reads, bbox, epsg, extent, inside, land_indices, resolution):
    end = datetime.now(UTC).date()
    start = recent_start(end)
    passes = covering_passes(reads, bbox, start, end, epsg, extent, resolution)
    if not passes:
        raise Unavailable(f"No Sentinel-2 acquisitions from {start} to {end}.")
    total = int(inside.sum())
    best = None
    most_clear = checked = reserved = 0
    for parts in passes[:6]:
        reads.timeout()
        quality, reflectance = input_bytes(parts, land_indices, resolution)
        if reads.downloaded + quality + max(reserved, reflectance) > MAX_BYTES:
            continue
        scl, owner = quality_grid(reads, parts, epsg, extent, inside.shape, resolution)
        checked += 1
        count = int(np.count_nonzero(inside & (scl >= 4) & (scl <= 6)))
        if count > most_clear:
            best, most_clear = (parts, scl, owner), count
            reserved = reflectance
        if count == total and total:
            break
    if not checked:
        raise Unavailable("Estimated imagery exceeds 500 MB. Choose a smaller square.")
    if best is None:
        raise Unavailable(f"No clear pixels in {checked} shortlisted passes from {start} to {end}.")
    return *best, dict(start=str(start), end=str(end), candidates=len(passes), checked=checked)


def measure_water(selection: ObservationSelection, progress=None) -> dict:
    bbox, epsg, polygon, extent, shape = study_grid(selection)
    land = selection.land_indices
    extent, shape, resolution = plan_grid(extent, (*BANDS, "swir16") if land else BANDS)
    if progress:
        progress("started", 0, resolution)
    grid = from_origin(extent[0], extent[3], resolution, resolution)
    inside = geometry_mask([polygon], shape, grid, invert=True)
    with Reads(progress) as reads:
        search = None
        if selection.day:
            parts = find_scene(reads, bbox, selection.day, epsg, extent, resolution)
            if reads.downloaded + sum(input_bytes(parts, land, resolution)) > MAX_BYTES:
                raise Unavailable("Estimated imagery exceeds 500 MB. Choose a smaller square.")
            scl, owner = quality_grid(reads, parts, epsg, extent, shape, resolution)
        else:
            parts, scl, owner, search = recent_scene(reads, bbox, epsg, extent, inside, land, resolution)
            day = date.fromisoformat(parts[0][0]["properties"]["datetime"][:10])
            selection = selection.model_copy(update={"day": day})

        def band(key):
            reads.timeout()
            return observation_band(reads, parts, owner, key, epsg, extent, resolution)

        if not np.any(inside & (scl >= 4) & (scl <= 6)):
            raise Unavailable("No clear pixels in the selected square. Try another date.")
        # One output grid, independent of tile overlap and rejected quality masks.
        reads.imagery_total_bytes = reflectance_bytes(inside.size, land, resolution)
        analysis = selection.analysis
        stride = ceil(max(shape) / 1024)
        display_inside = inside[::stride, ::stride]
        display_classes = np.empty(display_inside.shape, dtype="uint8")
        display_indices = {}
        visible = {}
        rgb = []
        land_bands = {}
        for name in ("red", "green", "blue"):
            values = band(name)
            rgb.append(values[::stride, ::stride].copy())
            if (name == "red" and analysis != "water") or (name == "green" and analysis != "vegetation"):
                visible[name] = values
            if land:
                land_bands[name] = values
            del values
        nir = band("nir")
        if land:
            if any("swir16" not in tile["assets"] for tile, _ in parts):
                raise Unavailable("B11 is unavailable. Try another date or disable experimental layers.")
            swir = band("swir16")
            ratio = 2 if resolution == 10 else 1
            paired = different = vegetated = 0
            usable_cells = positive = overlap = 0
        if progress:
            progress("measuring", reads.downloaded)
        counts = np.zeros(256, dtype=np.int64)
        # Align processing blocks to preview rows. Counts always use every cell.
        block = (512 // (2 * stride)) * (2 * stride)
        for start in range(0, shape[0], block):
            rows = slice(start, start + block)
            dest = slice(start // stride, (start + block) // stride)
            classes, indices = classify(nir[rows], scl[rows], inside[rows],
                                        **{k: v[rows] for k, v in visible.items()})
            if land:
                valid = inside[rows] & (scl[rows] >= 4) & (scl[rows] <= 6)
                signals = land_indices_20m(
                    land_bands["red"][rows], land_bands["blue"][rows], nir[rows],
                    swir[start // ratio:(start + block) // ratio], valid)
                signals.update(water_moisture_20m(
                    land_bands["green"][rows], land_bands["red"][rows], nir[rows],
                    swir[start // ratio:(start + block) // ratio], valid, GREEN_THRESHOLD))
                paired += int(np.isfinite(signals["mndwi"]).sum())
                different += int(((signals["mndwi"] > 0) != (signals["ndwi20"] > 0)).sum())
                vegetated += int(np.isfinite(signals["ndmi"]).sum())
                built = signals["ndbi"] > 0
                usable_cells += int(np.isfinite(signals["ndbi"]).sum())
                positive += int(built.sum())
                overlap += int((built & (signals["bsi"] > 0)).sum())
                for key, signal in signals.items():
                    indices[key] = signal.repeat(ratio, axis=0).repeat(ratio, axis=1)
            counts += np.bincount(classes.ravel(), minlength=256)
            display_classes[dest] = classes[::stride, ::stride]
            for key, values in indices.items():
                if key not in display_indices:
                    display_indices[key] = np.empty(display_inside.shape, dtype="float32")
                display_indices[key][dest] = values[::stride, ::stride]
        usable = int(counts[:4].sum())
        if not usable:
            raise Unavailable("No usable reflectance in the selected square. Try another date.")
        total = int(inside.sum())
        if progress:
            progress("previews", reads.downloaded)
        images = previews(display_indices, display_classes, display_inside, rgb)
        reads.timeout()
    sources = [
        dict(scene_id=tile["id"], acquired=tile["properties"]["datetime"],
             cloud_percent=tile["properties"].get("eo:cloud_cover"),
             source=f"{SEARCH.removesuffix('/search')}/collections/sentinel-2-l2a/items/{tile['id']}")
        for tile, _ in parts
    ]
    area = abs(grid.determinant) / 1e6
    return dict(
        **({"land": dict(usable_cells=usable_cells, positive_ndbi=positive, both_positive=overlap,
                         paired=paired, different=different, vegetated=vegetated, threshold=GREEN_THRESHOLD,
                         resolution_m=max(20, resolution), bands=["B02", "B03", "B04", "B08", "B11"])} if land else {}),
        search=search, sources=sources, **sources[0],
        selection=selection.model_dump(mode="json", exclude_unset=True), bbox=bbox,
        attribution=f"Contains modified Copernicus Sentinel data ({selection.day.year}) via Earth Search",
        method="-".join(display_indices) + "-v1", threshold=0 if analysis != "vegetation" else GREEN_THRESHOLD,
        green_threshold=GREEN_THRESHOLD if analysis != "water" else None, scl_classes=[4, 5, 6],
        grid=dict(epsg=epsg, transform=list(grid)[:6], shape=shape),
        **areas(analysis, *map(int, counts[1:4]), cells_per_km2=(1000 / resolution)**2), usable_km2=round(usable * area, 4),
        missing_km2=round((total - usable) * area, 4), coverage=usable / total,
        water_share=int(counts[1]) / usable if analysis != "vegetation" else None,
        green_share=int(counts[2]) / usable if analysis != "water" else None,
        usable_pixels=usable, square_pixels=total,
        downloaded_bytes=reads.downloaded, preview_stride=stride, images=images,
    )
