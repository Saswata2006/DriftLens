FROM python:3.12-slim AS build

ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml requirements.runtime.lock README.md ./
RUN python -m venv /opt/venv \
    && /opt/venv/bin/python -m pip install --no-cache-dir pip==26.3.1 \
    && /opt/venv/bin/python -m pip install --no-cache-dir -r requirements.runtime.lock \
    && /opt/venv/bin/python -m pip check
COPY backend ./backend
COPY ml ./ml
COPY scripts ./scripts
RUN /opt/venv/bin/python -m pip install --no-cache-dir --no-deps . \
    && /opt/venv/bin/python scripts/generate_demo_data.py \
    && mv data demo-data \
    && /opt/venv/bin/python -m pip check \
    && /opt/venv/bin/python -m pip uninstall -y pip setuptools wheel

FROM python:3.12-slim

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get remove -y --no-install-recommends mount \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    DRIFTLENS_DB_PATH=/app/data/driftlens.duckdb \
    DRIFTLENS_DATA_DIR=/app/demo-data \
    DRIFTLENS_HOST=0.0.0.0 \
    DRIFTLENS_PORT=8000

WORKDIR /app

RUN useradd --create-home --shell /bin/bash driftlens \
    && python -m pip uninstall -y pip setuptools wheel \
    && mkdir -p /app/data /app/reports \
    && chown -R driftlens:driftlens /app

COPY --from=build /opt/venv /opt/venv
COPY --from=build /app/backend /app/backend
COPY --from=build /app/ml /app/ml
COPY --from=build /app/demo-data /app/demo-data

USER driftlens

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

# Single worker required for DuckDB file-level write locking
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
