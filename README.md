# EarthWatch

**Work in progress.** EarthWatch explores how satellite imagery can help track changes in reservoir surface water. The current prototype analyses a single Sentinel-2 observation from February 2024 near Bhatsa Reservoir in Maharashtra, India.

## Run locally

With [uv](https://docs.astral.sh/uv/) installed and an internet connection, run these commands from the repository root.

```sh
uv sync --project core --locked
uv run --project core core/EarthWatch.py
```

The script uses Python 3.12 and retrieves Sentinel-2 Level-2A imagery through [Earth Search](https://earth-search.aws.element84.com/v1). It saves a true-colour view, a vegetation index (NDVI), and a water index (NDWI) side by side in `export/images/bhatsa.png`.

The printed water estimate counts usable pixels with NDWI above zero. The 10 × 10 km study area covers only part of the reservoir, so the estimate applies only to that window.

Contains modified Copernicus Sentinel data (2024).

## Project layout

- `core/` contains the Python runtime, dependency files and local virtual environment.
- `app/` is reserved for the Nuxt frontend. Run npm commands inside `app/` so dependencies install in `app/node_modules/`.
