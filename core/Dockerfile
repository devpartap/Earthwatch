FROM ghcr.io/astral-sh/uv:0.13.8 AS uv
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache
COPY src/ src/
RUN PYTHONPATH=src .venv/bin/python -c "import api"
ENV PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 GDAL_CACHEMAX=128
CMD ["sh", "-c", "exec .venv/bin/uvicorn api:app --app-dir src --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
