"""One recent or exact-date, square-scoped Sentinel-2 open-water observation."""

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

from catalogue import FIRST_FULL_YEAR, SEARCH
from imagery import MAX_BYTES, Reads, Unavailable, covering_scenes, find_scene, read_band
from indices import normalized_difference
from preflight import india_only_enabled, max_bbox_km, metres_per_degree, square_bounds


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    side_meters: int = Field(strict=True, ge=10)
    day: date | None = None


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
    if selection.side_meters > limit * 1000:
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
    # Four uint16 channels and one quarter-resolution uint8 mask.
    if shape[0] * shape[1] * 8.25 > MAX_BYTES:
        raise Unavailable("Estimated imagery exceeds 500 MB. Choose a smaller square.")
    return bbox, epsg, polygon, (left, bottom, right, top), shape


def water_index(green, nir, scl, inside):
    valid = inside & (scl >= 4) & (scl <= 6) & np.isfinite(green) & np.isfinite(nir)
    return normalized_difference(green, nir, valid)


def png(colors):
    output = BytesIO()
    Image.fromarray(colors).save(output, format="PNG")
    return "data:image/png;base64," + b64encode(output.getvalue()).decode()


def previews(index, inside, rgb):
    # The arrays here are sampled for display only. Grey marks excluded cells.
    usable = np.isfinite(index)
    mask = np.full((*index.shape, 3), (60, 65, 75), dtype=np.uint8)
    mask[usable] = (244, 235, 213)
    mask[index > 0] = (0, 160, 235)
    values = np.clip(np.nan_to_num(index), -1, 1)
    heat = np.empty_like(mask)
    for channel, ramp in enumerate(((145, 255, 0), (75, 250, 105), (20, 230, 185))):
        heat[:, :, channel] = np.interp(values, [-1, 0, 1], ramp)
    heat[~usable] = (60, 65, 75)
    image = np.stack(rgb, axis=-1)
    missing = ~inside | ~np.isfinite(image).all(axis=-1)
    image = (np.clip(np.nan_to_num(image) / 0.3, 0, 1) * 255).astype("uint8")
    image[missing] = (60, 65, 75)
    return dict(rgb=png(image), ndwi=png(heat), mask=png(mask))


def recent_start(end: date) -> date:
    month = end.month - 3
    year = end.year
    if month <= 0:
        year -= 1
        month += 12
    return date(year, month, min(end.day, monthrange(year, month)[1]))


def recent_scene(reads, bbox, epsg, extent, inside):
    end = datetime.now(UTC).date()
    start = recent_start(end)
    scenes = covering_scenes(reads, bbox, start, end, epsg, extent)
    if not scenes:
        raise Unavailable(f"No Sentinel-2 acquisitions from {start} to {end}.")
    # Reserve four reflectance bands and one 20 m quality mask per candidate.
    capacity = (MAX_BYTES - reads.downloaded - 8 * inside.size) // (inside.size // 4)
    if capacity < 1:
        raise Unavailable("Estimated imagery exceeds 500 MB. Choose a smaller square.")
    total = int(inside.sum())
    best = None
    most_clear = 0
    checked = 0
    for scene in scenes[:min(6, capacity)]:
        reads.timeout()
        scl = read_band(reads, scene, "scl", epsg, extent)
        checked += 1
        count = int(np.count_nonzero(inside & (scl >= 4) & (scl <= 6)))
        if count > most_clear:
            best, most_clear = (scene, scl), count
        if count == total and total:
            break  # Already optimal, including cloud cover and recency tie-breaks.
    if best is None:
        raise Unavailable(f"No clear pixels in {checked} shortlisted scenes from {start} to {end}.")
    return *best, dict(start=str(start), end=str(end), candidates=len(scenes), checked=checked)


def measure_water(selection: Selection) -> dict:
    bbox, epsg, polygon, extent, shape = study_grid(selection)
    grid = from_origin(extent[0], extent[3], 10, 10)
    inside = geometry_mask([polygon], shape, grid, invert=True)
    with Reads() as reads:
        search = None
        if selection.day:
            scene = find_scene(reads, bbox, selection.day, epsg, extent)
            scl = read_band(reads, scene, "scl", epsg, extent)
        else:
            scene, scl, search = recent_scene(reads, bbox, epsg, extent, inside)
            day = date.fromisoformat(scene["properties"]["datetime"][:10])
            selection = selection.model_copy(update={"day": day})

        def band(key):
            reads.timeout()
            return read_band(reads, scene, key, epsg, extent)

        if not np.any(inside & (scl >= 4) & (scl <= 6)):
            raise Unavailable("No clear pixels in the selected square. Try another date.")
        green = band("green")
        # Reuse the NIR allocation for NDWI. Bound arithmetic temporaries on large windows.
        index = band("nir")
        for start in range(0, shape[0], 512):
            rows = slice(start, start + 512)
            index[rows] = water_index(green[rows], index[rows], scl[rows], inside[rows])
        del scl
        usable = int(np.isfinite(index).sum())
        if not usable:
            raise Unavailable("No usable reflectance in the selected square. Try another date.")
        stride = ceil(max(shape) / 1024)

        def sample(array):
            return array[::stride, ::stride].copy()

        water = int((index > 0).sum())
        total = int(inside.sum())
        display_index, display_inside, display_green = sample(index), sample(inside), sample(green)
        del index, green, inside
        rgb = [sample(band("red")), display_green, sample(band("blue"))]
        images = previews(display_index, display_inside, rgb)
        reads.timeout()
    area = abs(grid.determinant) / 1e6
    return dict(
        search=search, cloud_percent=scene["properties"].get("eo:cloud_cover"),
        selection=selection.model_dump(mode="json"), bbox=bbox, scene_id=scene["id"],
        source=f"{SEARCH.removesuffix('/search')}/collections/sentinel-2-l2a/items/{scene['id']}",
        acquired=scene["properties"]["datetime"], attribution=f"Contains modified Copernicus Sentinel data ({selection.day.year}) via Earth Search",
        method="ndwi-v1", threshold=0, scl_classes=[4, 5, 6],
        grid=dict(epsg=epsg, transform=list(grid)[:6], shape=shape),
        water_km2=round(water * area, 4), usable_km2=round(usable * area, 4),
        missing_km2=round((total - usable) * area, 4), coverage=usable / total,
        water_pixels=water, usable_pixels=usable, square_pixels=total,
        downloaded_bytes=reads.downloaded, preview_stride=stride, images=images,
    )
