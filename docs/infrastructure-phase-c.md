# Phase C infrastructure verification — 20 December 2026

## Integration and scope

The local `feat/infrastructure-optimization` branch was based on security commit `057b06d`. A no-commit merge of `main` (`dfac9e3`) completed without conflicts, bringing in the frozen `evidence_v2` implementation. The Phase B4 test and report from `0aea06e` were applied to the worktree. No commit, push, image publication, or deployment was performed. The merge remains pending review.

The security branch supplied `mount` removal, localhost Compose ports, `cap_drop: ALL`, `no-new-privileges`, and the strict image gate. These controls remain in place.

## Image and runtime comparison

Measurements used Docker Desktop 29.10.1 on ARM64. Image sizes are Docker's uncompressed `Size` field. Task-project build times are wall-clock `docker compose build`; their first builds reused some existing base/build cache. The separate no-cache backend builds used the same `docker build --no-cache --quiet` method for both Dockerfiles. Startup is `docker compose up -d --wait` from container creation through both health checks. Idle memory is a single `docker stats --no-stream` observation and is subject to process warming and Docker VM variation.

| Metric | Baseline | Candidate |
| --- | ---: | ---: |
| Backend image | 817,815,732 B | 794,074,924 B |
| Frontend image | 455,054,337 B | 455,054,338 B |
| First task build | 36.78 s | 40.83 s |
| Warm build | 2.35 s | 22.52 s |
| Cache-free backend build | 34.86 s | 38.18 s |
| Startup to both ready | 12.95 s | 11.54 s |
| Backend memory sample | 215.5 MiB | 329.4 MiB initially; 161.5 MiB after recreation |
| Frontend memory sample | 130.9 MiB | 35.7–37.0 MiB |

The backend image is 23,740,808 B (2.90%) smaller. The candidate's cache-free full-stack build took 42.42 s; a cache-free baseline full-stack build was not measured. Build and memory results do not establish a performance gain. Current tag image IDs, reconciled to the saved Trivy reports: baseline backend `sha256:85e0a42bb0d41337e6fb4a10c1fd6e917b92c6f321a452b82a42b24a9764fb4f`, baseline frontend `sha256:afa8e63d9a6cd4fd2b88e60b6ecdd8c817cbc8d5149d5bef8cb86ad6fb946e32`, candidate backend `sha256:8c17be67a98ab3e7ee2c5589853aa2c60cea9f2b27ce860f1ac50ad556d2816c`, candidate frontend `sha256:b8e95494cbf67ad61f78bc3203a76ec774bf4db28931a4086b9313a711351585`.

The backend now installs the exact runtime lock and generates deterministic demo data in a builder stage. The final Python 3.12 runtime copies only the virtual environment, app packages, and demo data. It retains the single Uvicorn worker, non-root UID 1000, DuckDB volume, and health checks. Runtime imports reported Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1, scikit-learn 1.10.0, and DuckDB 1.5.6. Pip is absent from the final runtime. The frontend already used Next.js standalone output; no frontend base migration was justified by the fresh scan, and its Dockerfile was left unchanged.

## Fresh security assessment

The [focused A2-to-Phase-C regression review](security/phase-c-regression-review.md) reconciles the higher high finding counts against advisory IDs, package versions, database timestamps, and security controls.

Trivy 0.77.0, database schema 2, updated 2026-12-20 13:09:48 UTC and downloaded 17:19:04 UTC, scanned both exact ARM64 runtime images. Counts are finding occurrences; unique advisory IDs are deduplicated separately. JSON evidence is in `docs/security/trivy-phase-c-{baseline,candidate}-{backend,frontend}.json`.

| Image | Critical | High | Medium | Low | Unknown | Unique advisories | Unique high | Finding occurrences with listed fixes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline backend | 0 | 48 | 72 | 68 | 11 | 106 | 16 | 3 |
| Candidate backend | 0 | 47 | 71 | 67 | 11 | 103 | 15 | 0 |
| Baseline frontend | 0 | 46 | 70 | 65 | 11 | 103 | 15 | 0 |
| Candidate frontend | 0 | 46 | 70 | 65 | 11 | 103 | 15 | 0 |

The baseline backend's three setuptools advisories disappeared in the candidate after build-only pip was excluded. One was high (`CVE-2025-47273`). The earlier discrepancy came from pip vendor SBOM attribution rather than an importable setuptools distribution. Candidate findings are OS packages in Debian 13.8; Trivy lists no fixed version for candidate high occurrences. The current reports mark most as `affected` and a smaller subset as `fix_deferred`; this is vendor status, not a project risk acceptance. Runtime exposure is bounded by localhost-only published ports, non-root users, zero effective capabilities, and `NoNewPrivs=1`; these controls do not resolve vulnerable OS packages. The strict image security script still reports **BLOCKED**.

## CI and validation

GitHub-maintained checkout, setup-python, setup-node, and upload-artifact pins now use verified official v7 release SHAs with Node 24 action metadata. Trivy action remains SHA-pinned at v0.36.0 with its existing strict scan and gate. Backend pip and frontend npm caching remain keyed to their lockfiles. `actionlint` and `git diff --check` passed locally. Hosted execution of new pins is pending review and a commit.

- Clean Python 3.12.16 environment installed `requirements.lock`: `pip check` passed; runtime lock current with 27 packages; 290 tests passed at 95.22% coverage.
- Ruff lint and format checks passed.
- Clean `npm ci`, TypeScript, ESLint, 36 Vitest tests, Next.js production build, `npm audit --omit=dev`, and full `npm audit` passed; both audits found zero vulnerabilities.
- Docker Compose configuration validation passed. Candidate containers reached healthy state, backend `/ready` returned ready, and a task-owned model remained readable after backend restart and recreation using the same isolated volume.
- Isolated five-spec Playwright run passed with one worker (1.3 minutes), including Benchmark A/B, 88 responsive checks, Axe WCAG 2.2 AA assertions, CSV upload, API connectivity, and sanitized export.

Benchmark A/B values, `evidence_v2`, and report schemas were not edited. Browser specs include both benchmark assertions, 88 responsive checks, accessibility assertions, CSV upload, API connectivity, and export privacy checks.

## Verdicts and limitations

- Functional regression: PASS locally.
- Infrastructure optimization: PASS for measured backend image reduction; build and memory improvement unproven.
- CI modernization: PASS for verified local syntax and SHA/runtime inspection; hosted execution pending.
- Security remediation: FAIL for clearance; high findings remain and strict gate is blocked.
- Stable release readiness: FAIL until security findings and hosted validation are resolved.

No alternative base image was adopted. Historical Bookworm base scans showed critical findings and were not evidence for a safer runtime. Removing scientific libraries or changing Python/Node versions solely to lower counts was rejected because it would threaten compatibility or lack comparative security evidence. A hosted AMD64 rescan and new hosted CI run remain outstanding.
