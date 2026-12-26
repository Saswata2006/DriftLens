# DriftLens local full-stack deployment

> This guide describes the unmerged `feat/production-hardening` branch. Owner authentication is mandatory; initialize it using the [operations runbook](operations-phase-d.md#authentication-and-startup) before the commands below. The default `main` branch is earlier. The strict image security gate remains blocked.

Phase C image, startup, persistence, and CI measurements are in the [infrastructure verification report](infrastructure-phase-c.md). The strict image security gate remains blocked by high severity findings.

## 1. Local Development

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
python scripts/generate_demo_data.py
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

## 2. Docker & Docker Compose

```bash
docker compose up --build -d
docker compose ps
```

- **Non-root User**: Container runs as `driftlens`.
- **Persistent Volume**: the named `duckdb_data` volume persists `/app/data/driftlens.duckdb`; generated demo CSVs are baked separately into `/app/demo-data`.
- **Local-only Ports**: frontend `127.0.0.1:3000:3000` and API `127.0.0.1:8000:8000`.
- **Single Worker**: `--workers 1` is enforced for DuckDB write-lock safety.
- **Defense in depth**: both services use read-only root filesystems, drop all Linux capabilities, and enable `no-new-privileges`; bounded temporary mounts support runtime writes, while the backend retains only the named DuckDB volume as persistent writable storage. Compose applies CPU, memory, and PID limits.

Install Docker Desktop and Compose first. Both images use native ARM64 on Apple Silicon. Wait for both services to show `healthy`, then verify browser connectivity at http://127.0.0.1:3000. API health, readiness, and docs are at http://127.0.0.1:8000/health, http://127.0.0.1:8000/ready, and http://127.0.0.1:8000/docs. A successful build alone does not establish readiness.

`DRIFTLENS_FRONTEND_PORT` and `DRIFTLENS_BACKEND_PORT` change the published host ports. `NEXT_PUBLIC_API_BASE_URL` defaults to `http://127.0.0.1:8000` and is embedded at **frontend build time**; rebuild after changing it. The browser cannot resolve `backend` as an API hostname. `DRIFTLENS_CORS_ORIGINS` defaults to exact `http://127.0.0.1:3000,http://localhost:3000` origins. Add a custom frontend port's exact origin when changing ports. Wildcard CORS is disabled. Local `.env` files are ignored and excluded from image contexts.

```bash
docker compose logs --tail=100 backend frontend
docker compose restart
docker compose stop
docker compose up -d
docker compose down
```

`down` keeps the named volume; never use `down -v` for a deployment whose data should persist. For a live service, use the authenticated, CSRF-protected backup API. The offline CLI creates and verifies SHA-256-manifested DuckDB exports and restores into a **new** database path without overwriting an existing destination. Follow the [backup and recovery procedure](operations-phase-d.md#backup-restore-and-retention); never copy a live DuckDB file or overwrite the active volume.

For port conflicts, identify the listener with `lsof -nP -iTCP:3000 -iTCP:8000 -sTCP:LISTEN` and select another published port. For browser CORS failures, verify the browser origin, build-time API URL, `/ready`, and `DRIFTLENS_CORS_ORIGINS`.

The existing limits remain: 25 MiB per upload, 50 MiB combined uploads, 52 MiB request body, 250,000 rows, and one concurrent run. Do not run multiple backend workers or writing replicas. This deployment is local-only, with single-owner authentication and no TLS termination. See [security scan results](security/container-scans.md) for image findings; `npm audit` alone is not an image assessment.

## Production dependency lock and browser verification

`requirements.lock` remains the development lock. `requirements.runtime.lock` pins the complete Python 3.12 production dependency closure of the production dependencies in `pyproject.toml`. The Docker backend installs only that runtime lock; pytest, pytest-cov, Ruff, coverage, and HTTP test tooling are excluded. After changing production dependencies or refreshing `requirements.lock`, install the development environment, run `.venv/bin/python scripts/sync_runtime_lock.py`, then run `.venv/bin/python scripts/sync_runtime_lock.py --check` before building. The script checks each selected distribution's installed metadata and exact version against the development lock. `pip check` runs during the backend build and can be run in the container.

For all seven browser tests across six specifications on a fresh database, leave ports 3000 and 8000 free and run `DOCKER_CLI=docker scripts/verify_container_browser.sh`. The script creates a unique Compose project and named DuckDB volume, waits for both health checks, runs Playwright with one worker, and removes only that newly created project and volume. It refuses to reuse a volume or occupied ports. Keep the backend's single-run concurrency limit unchanged.

## 3. Limitations

- Not intended for public or multi-tenant exposure. Single-owner authentication and rate limiting are local-first controls; this Compose deployment has no TLS termination.
- Single-process DuckDB storage does not support horizontal multi-worker scaling.
- All analytical limitations from Days 1–4 apply (data drift $\neq$ concept drift; exploratory slices $\neq$ causal proof).
