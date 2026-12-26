# Phase D local operations runbook

Phase D is a single-owner, single-process local deployment. It has no public registration, multi-tenant isolation, or TLS termination. The strict image security gate remains blocked; do not publish the service.

## Authentication and startup

Install the locked Python dependencies, then generate an Argon2 hash for a private owner password. Use a password manager and avoid shell history for the plaintext password:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
read -s DRIFTLENS_PASSWORD_INPUT
export DRIFTLENS_OWNER_USERNAME="your-owner-name"
export DRIFTLENS_OWNER_PASSWORD_HASH="$(DRIFTLENS_PASSWORD_INPUT="$DRIFTLENS_PASSWORD_INPUT" .venv/bin/python -c 'import os; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(os.environ["DRIFTLENS_PASSWORD_INPUT"]))')"
unset DRIFTLENS_PASSWORD_INPUT
export DRIFTLENS_COOKIE_SECURE=false
docker compose up --build -d
docker compose ps
```

The hash and username are required: backend startup fails without them. Keep the hash out of Git, logs, and shared environment files. Compose environment values can be read by operators with Docker access. The local loopback deployment uses an HTTP cookie; `DRIFTLENS_COOKIE_SECURE=false` is confined to this local workflow. For a TLS deployment, set it to `true` and review host, origin, and proxy settings before any exposure. Password rotation requires a new hash and backend restart, which invalidates in-memory sessions. Sessions expire after one hour by default and logout invalidates a session immediately. The server accepts at most five login attempts per client address per minute and 60 analysis submissions per address per minute by default. Direct API clients must retain the login cookie and send the CSRF token from `GET /auth/session` on writes.

The owner hash must be a valid Argon2id hash with supported memory and time costs; malformed or weak parameters stop startup. `DRIFTLENS_COOKIE_SECURE` accepts only `true` or `false` and defaults to `true`. Every successful login issues a new server token and revokes any prior session token supplied by that browser. The cookie is HttpOnly and SameSite=Lax; the CSRF token is returned only through the authenticated, non-cacheable session endpoint. The dashboard proxy redirects unauthenticated requests to `/login` under the validated local `DRIFTLENS_FRONTEND_ORIGIN`, independent of the incoming Host. Compose sets this origin to its published frontend port. The login page does not accept a caller-provided redirect URL.

Host-header validation accepts `localhost`, `127.0.0.1`, and `[::1]` by default. Compose adds its internal `backend` service name so the Next.js proxy can reach the API. `DRIFTLENS_ALLOWED_HOSTS` may select only from these four exact local names; empty lists, wildcards, arbitrary domains, and port-bearing entries fail closed. Normal HTTP port suffixes on requests are accepted, while malformed, duplicated, or out-of-range Host headers return `400`. Keep `DRIFTLENS_CORS_ORIGINS` restricted to the exact local frontend origins. Host validation is additional protection and does not replace authentication.

`DRIFTLENS_CORS_ORIGINS` accepts only exact loopback HTTP or HTTPS origins, with no wildcard, path, query, or credentials. Browser requests from any other Origin fail before authorization. The OpenAPI JSON, Swagger UI, and ReDoc endpoints require an owner session; health and readiness expose only `{"status": ...}`.

`DRIFTLENS_SESSION_TTL_SECONDS`, `DRIFTLENS_MAX_SESSIONS`, `DRIFTLENS_LOGIN_ATTEMPTS_PER_MINUTE`, `DRIFTLENS_EXPENSIVE_REQUESTS_PER_MINUTE`, `DRIFTLENS_MAX_FILE_SIZE_BYTES`, `DRIFTLENS_MAX_COMBINED_UPLOAD_BYTES`, `DRIFTLENS_MAX_REQUEST_BODY_BYTES`, `DRIFTLENS_MAX_ROWS`, and `DRIFTLENS_UPLOAD_TIMEOUT_SECONDS` control limits. Defaults are one worker, one active run, 25 MiB per CSV, 50 MiB combined, 52 MiB body, 250,000 rows, and 120 seconds for upload streaming. Analysis itself runs in a thread and cannot be forcibly stopped safely; client cancellation does not guarantee calculation cancellation.

## Monitoring and troubleshooting

`GET /health` is process liveness and `GET /ready` performs a database ping; both return minimal status. Authenticated `GET /api/v1/ops/metrics` reports request counts by route template, status, method, analysis outcomes, active runs, and database readiness. JSON logs include request ID, route template, status, and duration, without credentials, uploaded CSV contents, prediction records, or raw record IDs. Use `docker compose logs --tail=100 backend frontend` and the `X-Request-ID` response header to investigate failures. A `401` means login is required or the session expired; `403` means Origin or CSRF failed; `429` means a rate limit was reached; `503` may indicate the one-run gate or database readiness. The local endpoints bind to loopback only.

Both containers run as non-root with read-only root filesystems, dropped capabilities, and no-new-privileges. Backend `/tmp` is a 192 MiB tmpfs and frontend `/tmp` and Next cache are bounded tmpfs mounts. Backend and frontend memory caps are 1536 MiB and 512 MiB; CPU caps are 2 and 1. These are local workload limits, not a measured safe maximum for arbitrary datasets. Keep one backend worker to preserve DuckDB write locking.

For an isolated restart drill against a locally built backend image, run `.venv/bin/python scripts/verify_auth_restart.py <backend-image-tag>`. It uses a generated credential, a uniquely named container and volume, and checks that the old session is revoked while model metadata survives restart. It removes only its own temporary resources.

## Backup, restore, and retention

The DuckDB file and derived reports live in the `duckdb_data` named volume at `/app/data/driftlens.duckdb`. Uploaded CSVs are temporary and removed; they are not in backups. Model metadata, contracts, historical runs, metrics, alerts, and report JSON are retained until an operator deletes the volume or restores a different database. Backups contain these sensitive records and must be stored in a private location with restricted operator access. There is no automatic deletion of the database or backups.

For a live service, authenticate and call `POST /api/v1/ops/backups` with the session cookie and CSRF token. It exports DuckDB while holding the database manager lock, so concurrent application writes cannot interleave. The artifact is a timestamped directory under `DRIFTLENS_BACKUP_DIR` (default `/app/data/backups`) with exported database files and a SHA-256 manifest. A large backup pauses API database operations. For a stopped backend, the offline CLI can create the same artifact:

```bash
.venv/bin/python -m scripts.duckdb_backup backup data/driftlens.duckdb /private/backup-root
.venv/bin/python -m scripts.duckdb_backup verify /private/backup-root/<artifact>
.venv/bin/python -m scripts.duckdb_backup restore /private/backup-root/<artifact> /private/recovery/restored.duckdb
```

Run the CLI from the repository root. Restore first verifies all export checksums, imports into a temporary database, verifies model/run/alert row counts, checkpoints, and atomically publishes the database at a **new** destination path without replacing an existing file. Inspect restored models, runs, and reports in the isolated recovery location before any operator-directed cutover. Do not copy an active DuckDB file or overwrite a live volume.

Retention is disabled by default (`DRIFTLENS_BACKUP_RETENTION_DAYS=0`). To identify verified artifacts older than a chosen period, run `python -m scripts.duckdb_backup prune /private/backup-root --retention-days 30`; this lists candidates only. Add `--confirm` only after operator review to delete those verified expired artifacts. No retention cleanup runs automatically. Store independent encrypted copies and test recovery regularly.

## Known limits

### Phase D2 resource and recovery notes

`DRIFTLENS_MAX_COLUMNS` (100), `DRIFTLENS_MAX_FIELD_SIZE_CHARS` (131072), `DRIFTLENS_MAX_CELLS` (2000000), and `DRIFTLENS_MAX_ESTIMATED_DATAFRAME_BYTES` (256 MiB) now apply to live CSV ingestion. The estimate is a preflight check, not a hard bound on pandas peak memory. Login and analysis rate-limit address maps cap at 4096 entries and deny a new address while all buckets are active. They reset on process restart.

The backup endpoint is owner and CSRF protected. `DRIFTLENS_MAX_BACKUP_BYTES` defaults to 1 GiB; the offline CLI accepts `--max-bytes`. Export happens in a private pending directory. The artifact is verified and published only after completion; failure removes the pending directory. Restore publishes the verified database without replacing an existing destination, including one created concurrently. The SHA-256 manifest detects accidental corruption but is not an authenticity signature against an operator who can modify both data and manifest. Protect backup directories and independent copies accordingly. Retention is manual and disabled by default.

For planned shutdown, run `docker compose stop frontend backend`. For restart, run `docker compose up -d`, then check `docker compose ps`, `GET /ready`, owner login, the model registry, and historical runs. For recovery, leave the original volume untouched, verify the selected backup, restore to a separate database path, start an isolated app against that path, and compare models, versions, runs, reports, alerts, and history before any separately authorized cutover. The potential data-loss boundary is the last verified completed backup: later writes are absent from it. See [the D2 operational gate](security/phase-d2-operational-gate.md) for controlled recovery times; no production RTO or RPO is promised.

The authenticated operational metrics include process-local request, analysis, authentication, and backup outcome counters and current active runs. Public health and readiness remain status only. Generated synthetic CSV paths and uploaded CSV temp paths are omitted from application logs.

Sessions and rate counters are process-local and reset on restart. Rate limits keyed by client address are appropriate for this loopback deployment but require trusted proxy configuration before any other topology. The backend hash is currently supplied through the process environment, visible to privileged host/Docker operators. Container memory bounds and CSV preflight reduce resource exposure but do not prove a hard peak for all analytical inputs. Image vulnerability findings remain unresolved and the strict CI gate remains enforced. No security clearance or public release readiness is claimed.
