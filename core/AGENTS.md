# EarthWatch Python

Read the [shared instructions](../AGENTS.md) first. Run commands from `core/`.

- Keep Python 3.12 and uv. Use `uv sync --locked`, `uv add`, `uv remove` and `uv run`. Commit dependency metadata and lockfile changes together.
- Keep entry points in `src/` and group modules under `investigation/`, `satellite/` and `analysis/`. Put async FastAPI routes and SSE in `api.py`, and question checks and camera target resolution in `investigation/preflight.py`. Run locally with `uv run uvicorn api:app --app-dir src --reload`.
- Keep each anonymous preflight stream independent. Defer persistent jobs and workers until long-running or resumable work requires them. Follow the [runtime plan](../plan/runtime.md) and add modules only as their responsibilities arise.
- Preserve the Bhatsa observation in `EarthWatch.py` as a regression case. Extract reusable analysis into `src/` and add offline tests in `tests/` as the prototype grows.
- Follow the [analysis plan](../plan/analysis.md) for masks, coverage and evidence. Validate [geography and budgets](../plan/geography.md) before downloading imagery.
- LangGraph will control execution and LangChain will connect Gemini to typed tools. Add dependencies when the corresponding work starts.
- Keep generated notebooks and imagery in `notebook/` and `export/`. Use paths relative to the project.
