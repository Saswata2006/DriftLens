# Phase D1 authentication and API security gate

Local review of the uncommitted `feat/production-hardening` worktree on 2026-12-21. The existing Phase D implementation already provided a single owner, Argon2 password verification, opaque process-local sessions, HttpOnly/SameSite cookies, login/logout, CSRF checks, rate limits, and a Next.js route proxy. D1 verified those controls and fixed the gaps below. No commit, push, merge, workflow approval, permission change, or deployment occurred.

## Confirmed gaps and changes

- An Argon2-looking but malformed owner hash raised an exception on login. Startup now validates Argon2id format and supported parameters, failing closed before the API serves traffic.
- Reauthentication issued a new token but left the previous browser token valid. Successful login now revokes the supplied prior token. Session expiry, logout, and backend restart also revoke access.
- An invalid `DRIFTLENS_COOKIE_SECURE` value silently selected an insecure cookie. Only `true` and `false` are accepted; the default remains `true`, with `false` documented for local loopback HTTP.
- CORS configuration previously accepted unsafe overrides. Startup now permits only exact loopback HTTP(S) origins. Strict Phase D0 Host validation remains outermost and unchanged.
- The dashboard proxy previously derived its login redirect from the request URL. It now uses a validated local `DRIFTLENS_FRONTEND_ORIGIN`, independent of an untrusted Host. Failed logout requests keep the user in the workspace and display an accessible error.
- Public health and readiness responses now contain only `status`. The authenticated session response is non-cacheable. Documentation and OpenAPI remain authenticated.

## Endpoint authorization matrix

All requests pass strict Host and Origin checks. An owner session is required for every path marked **Owner**. All authenticated writes also require `X-CSRF-Token`. `OPTIONS` preflight can return only CORS metadata for allowed origins; it does not execute an endpoint.

| Method | Path | Access |
| --- | --- | --- |
| GET | `/health` | Public, status only |
| GET | `/ready` | Public, status only |
| POST | `/auth/login` | Public, rate limited |
| GET | `/auth/session` | Owner, non-cacheable CSRF token |
| POST | `/auth/logout` | Owner + CSRF |
| GET | `/api/v1/ops/metrics` | Owner |
| POST | `/api/v1/ops/backups` | Owner + CSRF |
| GET, POST | `/api/v1/models` | Owner; POST + CSRF |
| GET | `/api/v1/models/{model_id}` | Owner |
| POST | `/api/v1/models/{model_id}/versions` | Owner + CSRF |
| GET, POST | `/api/v1/runs` | Owner; POST + CSRF |
| GET | `/api/v1/runs/{run_id}` | Owner |
| GET | `/api/v1/runs/{run_id}/alerts` | Owner |
| GET | `/api/v1/runs/{run_id}/slices` | Owner |
| GET | `/api/v1/models/{model_id}/history` | Owner |
| GET | `/api/v1/demo/scenarios` | Owner |
| POST | `/api/v1/demo/runs` | Owner + CSRF, rate limited |
| GET | `/docs`, `/docs/oauth2-redirect`, `/redoc`, `/openapi.json` | Owner |

The test suite generates its authorization inventory from FastAPI OpenAPI paths plus its documentation routes, then checks missing and invalid cookies for every protected operation. A separate test checks CSRF and disallowed Origin rejection on every protected write. Browser tests cover direct navigation, invalid session, login, refresh, logout, non-readable HttpOnly cookie, local storage/URL checks, live CSRF and Origin rejection, and redirect safety.

## Verification

- Python 3.12: 317 tests passed; backend + ML coverage **95.57%** (minimum 95%). Ruff lint/format, pip check, and the 32-package runtime-lock synchronization check passed.
- Frontend: TypeScript, ESLint, 36 Vitest tests, production build, complete and production-only npm audits passed. Both audits reported zero advisories.
- Isolated Compose: read-only, non-root, loopback-bound stack became healthy. Seven Playwright tests in six specifications passed with one worker, including the five existing analytical workflows, both frozen flagship benchmarks, sanitized report export, accessibility assertions, and 88 responsive checks.
- The isolated browser script now writes session storage state to a unique temporary file and removes only that file during cleanup. It leaves any pre-existing test artifacts untouched.
- Live restart drill: a generated owner session was invalid after restarting a temporary backend container; previously stored model metadata remained readable after reauthentication. Only uniquely named temporary test resources were removed.
- Git whitespace check passed. The four CI jobs and strict image gate were not modified.

## Remaining limits and verdict

Session and per-address rate state are process-local, so restart revokes sessions and resets counters. The owner hash is supplied through the environment and is visible to privileged host/Docker operators. Local HTTP requires `Secure=false`; public TLS termination has not been built or verified. The previously scanned Phase D images had 47 backend and 46 frontend high-severity finding occurrences; those scans predate D1 code changes, and no D1 security clearance is claimed. The strict image gate remains blocked. **Phase D1 local authentication gate: PASS. Stable release readiness: BLOCKED.** Hosted checks and final-image security assessment remain outstanding.
