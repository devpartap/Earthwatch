# %% [markdown]
# # EarthWatch | Bhatsa Reservoir
# Single Sentinel-2 L2A observation. Run in order with numpy, rasterio, requests
# and matplotlib. The 10 km square covers part of the reservoir.
# Contains modified Copernicus Sentinel data (2024), via Earth Search.

# %%
import ctypes
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import matplotlib.pyplot as plt
import numpy as np
import rasterio as rio
from rasterio.warp import transform, transform_bounds
from rasterio.windows import Window
import requests

from src.indices import mndwi_20m, normalized_difference

log = logging.getLogger("earthwatch")
log.handlers.clear()
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
log.addHandler(handler)
log.propagate = False
log.setLevel(logging.INFO)

DATE_RANGE = "2024-02-01T00:00:00Z/2024-02-29T23:59:59Z"
MAX_CLOUD = 10  # exclusive, percent of the entire tile
BANDS = ("blue", "green", "red", "nir", "scl")
WITH_MNDWI = "--mndwi" in sys.argv
if WITH_MNDWI:
    BANDS += ("swir16",)
CENTER = (73.431, 19.548)  # longitude, latitude
SIZE = 1000  # 10 m pixels per side
WATER_THRESHOLD = 0.0

# %% [markdown]
# ## Find the clearest matching tile
# Search the exact analysis footprint. Cloud cover ranks whole scenes, so
# we still check local quality with SCL. Search results already include band URLs.

# %%
def search_scenes(bbox, interval, max_cloud):
    """Return matching Level-2A items in ascending order of cloud cover."""
    payload = {
        "collections": ["sentinel-2-l2a"],
        "bbox": bbox,
        "datetime": interval,
        "query": {"eo:cloud_cover": {"lt": max_cloud}},
        "sortby": [{"field": "properties.eo:cloud_cover", "direction": "asc"}],
        "limit": 20,
    }
    while True:
        response = requests.post("https://earth-search.aws.element84.com/v1/search",
                                 json=payload, timeout=30)
        response.raise_for_status()
        page = response.json()
        log.info("Search matched %s scenes, received %d | downloaded %s bytes",
                 page.get("numberMatched", "?"), len(page["features"]), f"{response.raw.tell():,}")
        yield from page["features"]
        link = next((l for l in page["links"] if l["rel"] == "next"), None)
        if not link:
            return
        payload.update(link["body"])


start = perf_counter()
# Snap the window to the 20 m SCL grid in Bhatsa's UTM zone.
crs = "EPSG:32643"
x, y = transform("EPSG:4326", crs, [CENTER[0]], [CENTER[1]])
left, top = round(x[0]/20)*20 - SIZE*5, round(y[0]/20)*20 + SIZE*5
right, bottom = left + SIZE*10, top - SIZE*10
bbox = transform_bounds(crs, "EPSG:4326", left, bottom, right, top)

for candidate in search_scenes(bbox, DATE_RANGE, MAX_CLOUD):
    # STAC intersection alone can return tiles covering only a corner.
    if candidate["properties"].get("proj:epsg") != 32643 or not all(
        key in candidate["assets"] for key in BANDS
    ):
        continue
    grid = candidate["assets"]["green"]
    dx, _, west, _, dy, north = grid["proj:transform"][:6]
    rows, cols = grid["proj:shape"]
    if west <= left and north >= top and west+cols*dx >= right and north+rows*dy <= bottom:
        item = candidate
        break
else:
    raise LookupError(f"No compatible tile for {bbox}, {DATE_RANGE}, cloud < {MAX_CLOUD}%")

props = item["properties"]
assets = item["assets"]
log.info("Selected %s | %s | %.6f%% cloud | %s upper left %d %d",
         item["id"], props["datetime"], props["eo:cloud_cover"], crs, left, top)

# %% [markdown]
# ## Fetch only the five required windows

# %%
# Read GDAL's HTTP counters from the same library Rasterio uses.
try:
    gdal = ctypes.CDLL(rio._base.__file__)
    get_stats = gdal.VSINetworkStatsGetAsSerializedJSON
    get_stats.argtypes = [ctypes.c_void_p]
    get_stats.restype = ctypes.c_void_p
    free_stats = gdal.VSIFree
    free_stats.argtypes = [ctypes.c_void_p]
    free_stats.restype = None
except (AttributeError, OSError):
    get_stats = None
    log.warning("GDAL download counters unavailable on this installation")


def downloaded_bytes():
    """Snapshot compressed HTTP response bytes per band, excluding headers."""
    ptr = get_stats(None)
    if not ptr:
        raise RuntimeError("Could not read GDAL network statistics")
    try:
        stats = json.loads(ctypes.string_at(ptr))
    finally:
        free_stats(ptr)
    files = stats.get("handlers", {}).get("vsicurl", {}).get("files", {})
    return {
        key: files.get("/vsicurl/" + assets[key]["href"], {})
                  .get("methods", {}).get("GET", {}).get("downloaded_bytes", 0)
        for key in BANDS
    }


def fetch(key):
    """Read one aligned COG window with an independent GDAL handle."""
    t = perf_counter()
    asset = assets[key]
    with rio.Env(CPL_VSIL_NETWORK_STATS_ENABLED="YES",
                 GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="2",
                 GDAL_HTTP_TIMEOUT="45", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rio.open(asset["href"]) as src:
            step = 20 if key in ("scl", "swir16") else 10
            row, col = src.index(left, top)
            n = SIZE * 10 // step
            if (src.crs != crs or src.res != (step, step) or
                    src.xy(row, col, offset="ul") != (left, top) or
                    min(row, col) < 0 or row+n > src.height or col+n > src.width):
                raise ValueError(f"Misaligned or incomplete window for {key}")
            a = src.read(1, window=Window(col, row, n, n), out_shape=(n, n) if key == "swir16" else (SIZE, SIZE),
                         resampling=rio.enums.Resampling.nearest)
    log.info("%s fetched in %.2fs", key, perf_counter()-t)
    if key == "scl":
        return a
    band = asset["raster:bands"][0]
    # The original metadata offset can remain after COG harmonization.
    offset = 0 if props["earthsearch:boa_offset_applied"] else band["offset"]
    result = a.astype("float32")
    result[a == band["nodata"]] = np.nan
    result *= band["scale"]
    result += offset
    return result


# Subtract earlier notebook runs so cached reads count as zero.
if get_stats:
    before = downloaded_bytes()
with ThreadPoolExecutor(max_workers=5) as pool:
    blue, green, red, nir, scl, *extra = pool.map(fetch, BANDS)
if get_stats:
    after = downloaded_bytes()
    sizes = {key: after[key] - before[key] for key in BANDS}
    total = sum(sizes.values())
    log.info("Imagery downloaded %.2f MiB (%s bytes) | %s", total / 2**20, f"{total:,}",
             ", ".join(f"{key} {size:,} bytes" for key, size in sizes.items()))
log.info("Total fetch %.2fs", perf_counter()-start)

# %% [markdown]
# ## Vegetation and open water
# Keep SCL vegetation, bare surfaces and water (4–6). Exclude uncertain
# classes and missing pixels. NDWI above zero is a provisional water mask.
# Report area only in the observed window. No temporal inference.

# %%
valid = (scl >= 4) & (scl <= 6)
for band in (red, green, blue, nir):
    valid &= np.isfinite(band)
ndvi = normalized_difference(nir, red, valid)
ndwi = normalized_difference(green, nir, valid)
layers = [("NDVI", ndvi, "vegetation", "RdYlGn"), ("NDWI", ndwi, "water", "BrBG")]
if WITH_MNDWI:
    layers.append(("MNDWI", mndwi_20m(green, extra[0], valid), "experimental 20 m", "BrBG"))
for name, values, _, _ in layers:
    sample = values[np.isfinite(values)]
    if not sample.size:
        print(f"{name} | no usable pixels")
        continue
    assert sample.min() >= -1 and sample.max() <= 1
    print(f"{name} | usable {sample.size/values.size:.2%} | mean {sample.mean():.3f} | "
          f"5th–95th percentile {np.percentile(sample, [5,95]).round(3)}")
water = ndwi > WATER_THRESHOLD
if np.isfinite(ndwi).any():
    print(f"Candidate water in window (NDWI) {water.sum()*0.0001:.2f} km²")

# %%
# Stretch only the displayed RGB. Leave the raw view visible for mask checks.
rgb = np.clip(np.stack((red, green, blue), axis=-1)*4, 0, 1)**0.7
fig, axes = plt.subplots(1, len(layers) + 1, figsize=(18 if WITH_MNDWI else 14, 5), layout="constrained")
fig.suptitle(f"Bhatsa Reservoir  /  {props['datetime'][:10]}  /  10 km × 10 km", fontsize=16)
axes[0].imshow(np.nan_to_num(rgb))
axes[0].set_title("True colour")
for ax, (name, data, label, cmap) in zip(axes[1:], layers):
    im = ax.imshow(data, cmap=plt.get_cmap(cmap).with_extremes(bad="lightgray"), vmin=-1, vmax=1)
    ax.set_title(f"{name} · {label}")
    fig.colorbar(im, ax=ax, orientation="horizontal", shrink=.85, pad=.03)
for ax in axes:
    ax.set_axis_off()
root = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
if root.name == "notebook":
    root = root.parent
image_dir = root / "export" / "images"
image_dir.mkdir(parents=True, exist_ok=True)
fig.savefig(image_dir / ("bhatsa-mndwi.png" if WITH_MNDWI else "bhatsa.png"), dpi=150)
plt.show()

