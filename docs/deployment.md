# DriftLens Deployment & Developer Guide (Day 5)

## 1. Local Development

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
python scripts/generate_demo_data.py
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

## 2. Docker & Docker Compose

```bash
docker build -t driftlens-backend:0.1.0 .
docker compose up --build
```

- **Non-root User**: Container runs as `driftlens`.
- **Persistent Volume**: `./data:/app/data` persists DuckDB (`driftlens.duckdb`) and demo datasets across container restarts.
- **Local-only Port**: `127.0.0.1:8000:8000` binds to localhost by default.
- **Single Worker**: `--workers 1` is enforced for DuckDB write-lock safety.

## 3. Limitations

- Not intended for public multi-tenant exposure without authentication, rate limiting, and TLS.
- Single-process DuckDB storage does not support horizontal multi-worker scaling.
- All analytical limitations from Days 1–4 apply (data drift $\neq$ concept drift; exploratory slices $\neq$ causal proof).
