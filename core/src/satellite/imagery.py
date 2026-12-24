"""Bounded reads of Earth Search Sentinel-2 COG windows."""

import io
import logging
import os
import re
from datetime import UTC, date, datetime, timedelta
from time import monotonic

import numpy as np
import rasterio as rio
import requests
import shapely
from rasterio.windows import from_bounds
from urllib3.exceptions import HTTPError, ReadTimeoutError

from satellite.catalogue import SEARCH
from investigation.preflight import config

INVESTIGATION_TIMEOUT_SECONDS = int(os.getenv(
    "INVESTIGATION_TIMEOUT_SECONDS", config.get("INVESTIGATION_TIMEOUT_SECONDS", "180")
))
if INVESTIGATION_TIMEOUT_SECONDS <= 0:
    raise ValueError("INVESTIGATION_TIMEOUT_SECONDS must be positive")

logger = logging.getLogger("uvicorn.error.earthwatch")
MAX_BYTES = 500_000_000
BANDS = ("red", "green", "blue", "nir", "scl")


class Unavailable(Exception):
    """A safe, actionable explanation for a selection without a measurement."""


class Reads(requests.Session):
    def __init__(self, progress=None):
        super().__init__()
        self.progress = progress
        self.deadline = monotonic() + INVESTIGATION_TIMEOUT_SECONDS
        self.downloaded = 0

    def timeout(self):
        remaining = self.deadline - monotonic()
        # Leave enough time for a round trip instead of issuing millisecond requests.
        if remaining < 1:
            raise Unavailable("Time limit reached. Try a smaller square or fewer years.")
        return min(remaining, 20)

    def fetch_range(self, url, start, length):
        if self.progress:
            self.progress("downloading", self.downloaded)
        for attempt in range(2):
            try:
                return self._range(url, start, length)
            except (requests.Timeout, ReadTimeoutError):
                logger.warning("event=range_timeout attempt=%d requested_bytes=%d downloaded_bytes=%d",
                               attempt + 1, length, self.downloaded)
                self.timeout()  # Translate an exhausted deadline before retrying.
                if attempt:
                    raise

    def _range(self, url, start, length):
        if self.downloaded + length > MAX_BYTES:
            raise Unavailable("Download limit reached. Try a smaller square.")
        headers = {"Range": f"bytes={start}-{start + length - 1}", "Accept-Encoding": "identity"}
        with self.get(url, headers=headers, stream=True, timeout=self.timeout(), allow_redirects=False) as r:
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", ""))
            if r.status_code != 206 or not match:
                raise OSError("Missing range response")
            first, last, size = map(int, match.groups())
            if first != start or last != min(start + length, size) - 1:
                raise OSError("Incorrect range")
            try:
                data = r.raw.read(last - first + 1)
            finally:
                # Include partial transfers when a response stalls mid-body.
                self.downloaded += r.raw.tell()
            if len(data) != last - first + 1:
                raise OSError("Incomplete range")
            return data, size


class Cog(io.RawIOBase):
    """Seekable HTTP file so rasterio reads count against this request's budget."""

    def __init__(self, reads, url, header):
        self.reads, self.url = reads, url
        self.pos = 0
        self.header, self.size = header
        self.failure = None

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        return self.pos

    def readinto(self, buffer):
        length = min(len(buffer), self.size - self.pos)
        if length <= 0 or self.failure is not None:
            return 0
        if self.pos < len(self.header):
            data = self.header[self.pos:self.pos + length]
        else:
            try:
                data, _ = self.reads.fetch_range(self.url, self.pos, length)
            except (Unavailable, OSError, HTTPError) as exc:
                # Never let Python exceptions escape through GDAL's C callback.
                self.failure = exc
                return 0
        buffer[:len(data)] = data
        self.pos += len(data)
        return len(data)


# Earth Search includes every asset by default, even with fields.include.
# Keep the five measurement/preview assets and optional SWIR, without JP2 duplicates.
CATALOGUE_FIELDS = {
    "include": [f"properties.{key}" for key in (
        "datetime", "proj:epsg", "eo:cloud_cover", "platform", "sat:relative_orbit",
        "s2:datatake_id", "earthsearch:boa_offset_applied",
    )],
    "exclude": ["geometry", "links", "bbox", "assets.*-jp2", *[
        f"assets.{key}" for key in (
            "aot", "coastal", "granule_metadata", "nir08", "nir09", "rededge1",
            "rededge2", "rededge3", "swir22", "thumbnail", "tileinfo_metadata", "visual", "wvp",
        )
    ]],
}
PAGE_SIZE = 250
MAX_PAGES = 8


def covering_scenes(reads, bbox, start, end, epsg):
    payload = dict(collections=["sentinel-2-l2a"], bbox=bbox, limit=PAGE_SIZE, fields=CATALOGUE_FIELDS,
                   datetime=f"{start}T00:00:00Z/{end}T23:59:59.999Z")
    scenes = []
    before = reads.downloaded
    returned = 0
    cursors = []
    for number in range(1, MAX_PAGES + 1):
        if reads.progress:
            reads.progress("metadata", reads.downloaded)
        response = reads.post(SEARCH, json=payload, timeout=reads.timeout())
        reads.downloaded += len(response.content)
        if reads.downloaded > MAX_BYTES:
            raise Unavailable("Catalogue exceeds the download limit. Try a smaller square.")
        response.raise_for_status()
        page = response.json()
        returned += len(page["features"])
        scenes.extend(scene for scene in page["features"]
                      if scene["properties"].get("proj:epsg") == epsg
                      and all(k in scene["assets"] for k in BANDS))
        link = next((link for link in page.get("links", []) if link["rel"] == "next"), None)
        matched = page.get("context", {}).get("matched")
        logger.debug("event=catalogue_page start=%s end=%s page=%d matched=%s returned=%d bytes=%d",
                     start, end, number, matched, len(page["features"]), len(response.content))
        # Earth Search can advertise an empty next page even after the final match.
        if not link or returned == matched:
            if isinstance(matched, int) and returned < matched:
                raise OSError("Incomplete catalogue response")
            logger.info("event=catalogue_complete start=%s end=%s pages=%d records=%d compatible=%d bytes=%d",
                        start, end, number, returned, len(scenes), reads.downloaded - before)
            if reads.progress:
                reads.progress("processing_metadata", reads.downloaded)
            return scenes
        if isinstance(matched, int) and matched > PAGE_SIZE * MAX_PAGES:
            break
        cursor = link["body"]["next"]
        if cursor in cursors:
            raise OSError("Repeated catalogue cursor")
        cursors.append(cursor)
        payload = {**payload, "next": cursor}
    logger.warning("event=catalogue_limit start=%s end=%s matched=%s returned=%d", start, end, matched, returned)
    raise Unavailable(f"Catalogue search for {start} to {end} exceeds {MAX_PAGES} pages. Choose a smaller square.")


def group_passes(scenes, start, end):
    groups = {}
    for tile in scenes:
        props = tile["properties"]
        day = date.fromisoformat(props["datetime"][:10])
        if start <= day <= end:
            orbit = props.get("sat:relative_orbit") or props.get("s2:datatake_id")
            platform = props.get("platform")
            key = day, platform, orbit if platform and orbit else tile["id"]
            groups.setdefault(key, []).append(tile)
    return groups


def tile_bounds(tile, extent, resolution=10):
    """Intersect an aligned Sentinel grid with the requested projected window."""
    grid = tile["assets"]["green"]
    h, w = grid["proj:shape"]
    dx, rx, x, ry, dy, y = grid["proj:transform"][:6]
    if (dx, rx, ry, dy) != (10, 0, 0, -10) or x % 20 or y % 20:
        return None
    left, bottom, right, top = extent
    a, b = max(x, left), max(y + h * dy, bottom)
    c, d = min(x + w * dx, right), min(y, top)
    # Tile origins can differ by a fraction of a coarse pixel. Keep complete
    # cells of the common grid only, letting overlapping tiles fill the edges.
    if resolution > 20:
        a += (left - a) % resolution
        b += (top - b) % resolution
        c -= (c - left) % resolution
        d -= (d - top) % resolution
    if a < c and b < d and not any(v % 20 for v in (a, b, c, d)):
        return tuple(map(int, (a, b, c, d)))


def grid_window(bounds, extent, step=10):
    a, b, c, d = bounds
    left, _, _, top = extent
    return np.s_[(top - d) // step:(top - b) // step, (a - left) // step:(c - left) // step]


def covering_passes(reads, bbox, start, end, epsg, extent, resolution=10):
    scenes = covering_scenes(reads, bbox, start, end, epsg)
    candidates = []
    for tiles in group_passes(scenes, start, end).values():
        parts = [(tile, bounds) for tile in sorted(tiles, key=lambda t: t["id"])
                 if (bounds := tile_bounds(tile, extent, resolution))]
        full = [part for part in parts if part[1] == extent]
        if full:
            candidates.append([min(full, key=lambda part: part[0]["properties"]["eo:cloud_cover"])])
        elif 1 < len(parts) and shapely.union_all(
            [shapely.box(*bounds) for _, bounds in parts]
        ).covers(shapely.box(*extent)):
            candidates.append(parts)
    if scenes and not candidates:
        raise Unavailable("No single pass covers this square with aligned tiles in one UTM zone. Move or shrink the square.")

    def rank(parts):
        scene = parts[0][0]
        cloud = max(tile["properties"]["eo:cloud_cover"] for tile, _ in parts)
        return cloud, -datetime.fromisoformat(scene["properties"]["datetime"]).timestamp(), scene["id"]

    return sorted(candidates, key=rank)


def find_scene(reads, bbox, day, epsg, extent, resolution=10):
    start, end = day - timedelta(days=5), min(datetime.now(UTC).date(), day + timedelta(days=5))
    nearby = set()
    for parts in covering_passes(reads, bbox, start, end, epsg, extent, resolution):
        acquired = parts[0][0]["properties"]["datetime"][:10]
        if acquired == str(day):
            return parts
        nearby.add(acquired)
    if nearby:
        raise Unavailable("No compatible scene on this date. Nearby acquisitions are "
                          + ", ".join(sorted(nearby)) + ".")
    raise Unavailable("No Sentinel-2 observation on this date. Try another date.")


def reflectance(values, band, harmonized):
    result = values.astype("float32")
    result[values == band["nodata"]] = np.nan
    result *= band["scale"]
    if not harmonized:
        result += band["offset"]
    return result


def read_band(reads, scene, key, epsg, extent, *, resolution=10):
    asset = scene["assets"][key]
    url = asset["href"]
    if not re.fullmatch(r"https://sentinel-cogs\.s3\.us-west-2\.amazonaws\.com/sentinel-s2-l2a-cogs/[\w/.-]+\.tif", url):
        raise OSError("Unexpected asset source")

    started = monotonic()
    before = reads.downloaded
    header = reads.fetch_range(url, 0, 65536)
    handles = []

    def opener(path, mode="rb"):
        if str(path) != "band.tif":
            raise FileNotFoundError
        handle = Cog(reads, url, header)
        handles.append(handle)
        return io.BufferedReader(handle, buffer_size=65536)

    try:
        with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
            values = read_window(opener, key, epsg, extent, resolution)
    finally:
        # Discard partial pixels even if GDAL tolerated the short read.
        for handle in handles:
            if handle.failure is not None:
                raise handle.failure from None
    logger.debug("event=band_read band=%s resolution_m=%d shape=%s bytes=%d elapsed_ms=%d",
                 key, max(20, resolution) if key in ("scl", "swir16") else resolution,
                 values.shape, reads.downloaded - before, (monotonic() - started) * 1000)
    if key == "scl":
        return values.repeat(2, axis=0).repeat(2, axis=1) if resolution == 10 else values
    return reflectance(values, asset["raster:bands"][0], scene["properties"]["earthsearch:boa_offset_applied"])


def read_window(opener, key, epsg, extent, resolution):
    with rio.open("band.tif", driver="GTiff", opener=opener) as src:
        step = 20 if key in ("scl", "swir16") else 10
        if src.crs != rio.CRS.from_epsg(epsg) or src.res != (step, step):
            raise OSError("Incompatible source grid")
        window = from_bounds(*extent, transform=src.transform).round_offsets().round_lengths()
        if (src.window_bounds(window) != extent or min(window.col_off, window.row_off) < 0
                or window.col_off + window.width > src.width or window.row_off + window.height > src.height):
            raise OSError("Misaligned window")
        if resolution > step:
            factor = resolution // step
            levels = src.overviews(1)
            if factor not in levels:
                logger.warning("event=missing_overview band=%s factor=%d available=%s", key, factor, levels)
                raise Unavailable(f"Missing {resolution} m overview for {key}. Choose a smaller square.")
            if window.height % factor or window.width % factor:
                raise OSError("Misaligned overview window")
            shape = (int(window.height) // factor, int(window.width) // factor)
            return src.read(1, window=window, out_shape=shape, resampling=rio.enums.Resampling.nearest)
        return src.read(1, window=window)
