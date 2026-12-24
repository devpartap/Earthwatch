"""Bounded reads of Earth Search Sentinel-2 COG windows."""

import io
import logging
import os
import re
from datetime import UTC, date, datetime, timedelta
from time import monotonic, sleep

import numpy as np
import rasterio as rio
import requests
import shapely
from rasterio.windows import Window, from_bounds
from urllib3.exceptions import HTTPError, ProtocolError, ReadTimeoutError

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


def retry_read(reads, operation, request):
    for attempt in range(3):
        try:
            return request()
        except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError,
                requests.HTTPError, ReadTimeoutError, ProtocolError) as exc:
            if isinstance(exc, requests.exceptions.SSLError):
                raise
            if isinstance(exc, requests.HTTPError) and (
                exc.response is None or exc.response.status_code not in (408, 500, 502, 503, 504)
            ):
                raise
            logger.warning("event=%s_failure error=%s attempt=%d downloaded_bytes=%d",
                           operation, type(exc).__name__, attempt + 1, reads.downloaded)
            reads.timeout()
            if attempt == 2:
                raise
            sleep(0.5 * 2**attempt)


class Reads(requests.Session):
    def __init__(self, progress=None):
        super().__init__()
        self.progress = progress
        self.deadline = monotonic() + INVESTIGATION_TIMEOUT_SECONDS
        self.downloaded = 0
        self.imagery_bytes = 0
        self.imagery_total_bytes = None

    def timeout(self):
        remaining = self.deadline - monotonic()
        # Leave enough time for a round trip instead of issuing millisecond requests.
        if remaining < 1:
            raise Unavailable("Time limit reached. Try a smaller square or fewer years.")
        return min(remaining, 20)

    def report_imagery(self):
        if self.progress:
            self.progress("downloading", self.downloaded, imagery_bytes=self.imagery_bytes,
                          imagery_total_bytes=self.imagery_total_bytes)

    def fetch_range(self, url, start, length):
        def request():
            self.report_imagery()
            return self._range(url, start, length)

        return retry_read(self, "range", request)

    def _range(self, url, start, length):
        if self.downloaded + length > MAX_BYTES:
            raise Unavailable("Download limit reached. Try a smaller square.")
        headers = {"Range": f"bytes={start}-{start + length - 1}", "Accept-Encoding": "identity"}
        with self.get(url, headers=headers, stream=True, timeout=self.timeout(), allow_redirects=False) as r:
            r.raise_for_status()
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", ""))
            if r.status_code != 206 or not match:
                raise OSError("Missing range response")
            first, last, size = map(int, match.groups())
            if first != start or last != min(start + length, size) - 1:
                raise OSError("Incorrect range")
            # Socket timeouts measure inactivity. A trickling response can
            # outlast the job, so check the deadline between socket reads.
            remaining = last - first + 1
            data = bytearray()
            while remaining:
                self.timeout()
                chunk = r.raw.read1(remaining)
                if not chunk:
                    raise ProtocolError("Incomplete range")
                self.downloaded += len(chunk)
                data.extend(chunk)
                remaining -= len(chunk)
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

    def request_page():
        if reads.progress:
            reads.progress("metadata", reads.downloaded)
        response = reads.post(SEARCH, json=payload, timeout=reads.timeout())
        reads.downloaded += len(response.content)
        if reads.downloaded > MAX_BYTES:
            raise Unavailable("Catalogue exceeds the download limit. Try a smaller square.")
        response.raise_for_status()
        return response

    for number in range(1, MAX_PAGES + 1):
        response = retry_read(reads, "catalogue", request_page)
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


def read_band(reads, scene, key, epsg, extent, *, resolution=10, use=None):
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
        # Wide overview windows span adjacent compressed blocks. Avoid splitting
        # each block across multiple round trips on high-latency connections.
        wide = resolution > 10 and (extent[2] - extent[0]) >= 512 * resolution
        buffer_size = 524288 if wide and key != "scl" else 65536
        return io.BufferedReader(handle, buffer_size=buffer_size)

    try:
        with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
            values = read_window(opener, key, epsg, extent, resolution, reads, use)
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


def read_window(opener, key, epsg, extent, resolution, reads, use):
    with rio.open("band.tif", driver="GTiff", opener=opener) as src:
        step = 20 if key in ("scl", "swir16") else 10
        if src.crs != rio.CRS.from_epsg(epsg) or src.res != (step, step):
            raise OSError("Incompatible source grid")
        window = from_bounds(*extent, transform=src.transform).round_offsets().round_lengths()
        if (src.window_bounds(window) != extent or min(window.col_off, window.row_off) < 0
                or window.col_off + window.width > src.width or window.row_off + window.height > src.height):
            raise OSError("Misaligned window")
        factor = max(1, resolution // step)
        if factor > 1:
            levels = src.overviews(1)
            if factor not in levels:
                logger.warning("event=missing_overview band=%s factor=%d available=%s", key, factor, levels)
                raise Unavailable(f"Missing {resolution} m overview for {key}. Choose a smaller square.")
            if window.height % factor or window.width % factor:
                raise OSError("Misaligned overview window")
        height, width = int(window.height) // factor, int(window.width) // factor
        if not reads.progress or reads.imagery_total_bytes is None or key == "scl":
            return src.read(1, window=window, out_shape=(height, width))

        # Keep the dataset open so adjacent strips reuse GDAL's decoded blocks.
        values = np.empty((height, width), dtype=src.dtypes[0])
        # Give small selections intermediate updates too.
        rows = min(128, (height + 15) // 16)
        for start in range(0, height, rows):
            stop = min(start + rows, height)
            strip = Window(window.col_off, window.row_off + start * factor,
                           window.width, (stop - start) * factor)
            src.read(1, window=strip, out=values[start:stop])
            # Overlapping tiles contribute only the samples assigned by the quality mask.
            count = (stop - start) * width if use is None else np.count_nonzero(use[start:stop])
            reads.imagery_bytes += 2 * count
            reads.report_imagery()
        return values
