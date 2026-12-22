"""One exact-date, square-scoped Sentinel-2 open-water observation."""

from base64 import b64encode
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
from imagery import MAX_BYTES, Reads, Unavailable, find_scene, read_band
from indices import normalized_difference
from preflight import max_bbox_km, square_bounds


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    side_meters: int = Field(strict=True, ge=10)
    day: date


@cache
def india():
    area = shapely.from_geojson(Path(__file__).with_name("india.geojson").read_bytes())
    shapely.prepare(area)
    return area


def study_grid(selection):
    limit = max_bbox_km()
    if selection.side_meters > limit * 1000:
        raise Unavailable(f"Resize the square to at most {limit} km per side.")
    if selection.day.year < FIRST_FULL_YEAR or selection.day > datetime.now(UTC).date():
        raise Unavailable(f"Choose a date between {FIRST_FULL_YEAR} and today.")
    bounds = square_bounds(selection.latitude, selection.longitude, selection.side_meters)
    bbox = (bounds["west"], bounds["south"], bounds["east"], bounds["north"])
    square = shapely.box(*bbox)
    if not india().covers(square):
        raise Unavailable("The whole square must fit inside the supported India boundary.")
    epsg = 32601 + floor((selection.longitude + 180) / 6)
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


def measure_water(selection: Selection) -> dict:
    bbox, epsg, polygon, extent, shape = study_grid(selection)
    grid = from_origin(extent[0], extent[3], 10, 10)
    inside = geometry_mask([polygon], shape, grid, invert=True)
    with Reads() as reads:
        scene = find_scene(reads, bbox, selection.day, epsg, extent)

        def band(key):
            reads.timeout()
            return read_band(reads, scene, key, epsg, extent)

        scl = band("scl")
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
