# EarthWatch

EarthWatch explores changes in surface water using satellite imagery. The [Python prototype](core/EarthWatch.py) analyses one February 2024 Sentinel-2 observation near Bhatsa Reservoir in Maharashtra, India. The [Nuxt frontend](app/) features a rotating WebGL globe and a question box. The local FastAPI preview streams scope checks and camera coordinates for supported questions. The browser displays the proposed comparison, loads an interactive OpenStreetMap view from OpenFreeMap and zooms from the globe to the map target. The default Earth view displays a 2025 Sentinel-2 mosaic for context under the [EOX noncommercial imagery terms](app/README.md#destination-map). Satellite investigations through chat are [planned](plan/README.md).

## Local development

Open `core/` in PyCharm and `app/` in WebStorm, or open the repository root to work across both. Both projects share the root Git repository and active branch. Select `core/.venv/bin/python` as the Python interpreter after syncing.

Run each block from the repository root in a separate terminal.

### [Python prototype](core/README.md)

```sh
cd core
uv sync --locked
uv run EarthWatch.py
```

The script downloads imagery through Earth Search and writes `core/export/images/bhatsa.png`. The water estimate applies only to a 10 × 10 km window covering part of the reservoir.

### [FastAPI preview](core/README.md)

```sh
cd core
uv sync --locked
uv run uvicorn api:app --app-dir src --reload
```

See [API docs](http://127.0.0.1:8000/docs). The preview runs without credentials or a database.

### [Nuxt frontend](app/README.md)

```sh
cd app
pnpm install --frozen-lockfile
pnpm dev
```

Open [localhost:3000](http://localhost:3000). Start the FastAPI preview above to ask questions. The browser connects to `http://127.0.0.1:8000` by default. Override `NUXT_PUBLIC_API_BASE` in `app/.env` and restart Nuxt to change it. See the [frontend README](app/README.md) for controls and imagery credits.

Contains modified Copernicus Sentinel data (2024).
