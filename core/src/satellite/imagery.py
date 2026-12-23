"""Bounded reads of Earth Search Sentinel-2 COG windows."""

import io
import os
import re
from datetime import UTC, datetime, timedelta
from time import monotonic

import numpy as np
import rasterio as rio
import requests
from rasterio.windows import from_bounds
from urllib3.exceptions import HTTPError, ReadTimeoutError

from satellite.catalogue import SEARCH
from investigation.preflight import config

INVESTIGATION_TIMEOUT_SECONDS = int(os.getenv(
    "INVESTIGATION_TIMEOUT_SECONDS", config.get("INVESTIGATION_TIMEOUT_SECONDS", "180")
))
if INVESTIGATION_TIMEOUT_SECONDS <= 0:
    raise ValueError("INVESTIGATION_TIMEOUT_SECONDS must be positive")

MAX_BYTES = 500_000_000
BANDS = ("red", "green", "blue", "nir", "scl")


class Unavailable(Exception):
    """A safe, actionable explanation for a selection without a measurement."""


class Reads(requests.Session):
    def __init__(self):
        super().__init__()
        self.deadline = monotonic() + INVESTIGATION_TIMEOUT_SECONDS
        self.downloaded = 0

    def timeout(self):
        remaining = self.deadline - monotonic()
        # Leave enough time for a round trip instead of issuing millisecond requests.
        if remaining < 1:
            raise Unavailable("Time limit reached. Try a smaller square or fewer years.")
        return min(remaining, 20)

    def fetch_range(self, url, start, length):
        for attempt in range(2):
            try:
                return self._range(url, start, length)
            except (requests.Timeout, ReadTimeoutError):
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


def covering_scenes(reads, bbox, start, end, epsg, extent, *, partial=False):
    payload = dict(collections=["sentinel-2-l2a"], bbox=bbox, limit=100,
                   datetime=f"{start}T00:00:00Z/{end}T23:59:59.999Z")
    scenes = []
    for _ in range(4):
        response = reads.post(SEARCH, json=payload, timeout=reads.timeout())
        response.raise_for_status()
        reads.downloaded += len(response.content)
        if reads.downloaded > MAX_BYTES:
            raise Unavailable("Catalogue exceeds the download limit. Try a smaller square.")
        page = response.json()
        scenes.extend(page["features"])
        link = next((link for link in page.get("links", []) if link["rel"] == "next"), None)
        if not link:
            break
        payload["next"] = link["body"]["next"]
    else:
        raise OSError("Incomplete catalogue search")

    compatible = []
    for scene in scenes:
        props, assets = scene["properties"], scene["assets"]
        if (props.get("proj:epsg") != epsg or not all(k in assets for k in BANDS)):
            continue
        grid = assets["green"]
        rows, cols = grid["proj:shape"]
        dx, _, x, _, dy, y = grid["proj:transform"][:6]
        left, bottom, right, top = extent
        if partial or (x <= left and y >= top and x + cols * dx >= right and y + rows * dy <= bottom):
            compatible.append(scene)
    if scenes and not compatible and not partial:
        raise Unavailable("No single compatible tile covers this square. Try a smaller square or another date.")

    def rank(scene):
        props = scene["properties"]
        return props["eo:cloud_cover"], -datetime.fromisoformat(props["datetime"]).timestamp(), scene["id"]

    return sorted(compatible, key=rank)


def find_scene(reads, bbox, day, epsg, extent):
    start, end = day - timedelta(days=5), min(datetime.now(UTC).date(), day + timedelta(days=5))
    nearby = set()
    for scene in covering_scenes(reads, bbox, start, end, epsg, extent):
        acquired = scene["properties"]["datetime"][:10]
        if acquired == str(day):
            return scene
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


def read_band(reads, scene, key, epsg, extent):
    asset = scene["assets"][key]
    url = asset["href"]
    if not re.fullmatch(r"https://sentinel-cogs\.s3\.us-west-2\.amazonaws\.com/sentinel-s2-l2a-cogs/[\w/.-]+\.tif", url):
        raise OSError("Unexpected asset source")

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
            values = read_window(opener, key, epsg, extent)
    finally:
        # Discard partial pixels even if GDAL tolerated the short read.
        for handle in handles:
            if handle.failure is not None:
                raise handle.failure from None
    if key == "scl":
        return values.repeat(2, axis=0).repeat(2, axis=1)
    return reflectance(values, asset["raster:bands"][0], scene["properties"]["earthsearch:boa_offset_applied"])


def read_window(opener, key, epsg, extent):
    with rio.open("band.tif", driver="GTiff", opener=opener) as src:
        step = 20 if key in ("scl", "swir16") else 10
        if src.crs != rio.CRS.from_epsg(epsg) or src.res != (step, step):
            raise OSError("Incompatible source grid")
        window = from_bounds(*extent, transform=src.transform).round_offsets().round_lengths()
        if (src.window_bounds(window) != extent or min(window.col_off, window.row_off) < 0
                or window.col_off + window.width > src.width or window.row_off + window.height > src.height):
            raise OSError("Misaligned window")
        return src.read(1, window=window)
