# Continuous integration and release verification

`.github/workflows/ci.yml` runs four separate jobs on Ubuntu 24.04: backend checks, frontend checks, full-stack browser integration, and a strict image security gate. It runs for pushes to `main` and `feat/deployment-documentation`, pull requests targeting `main`, and manual dispatch. Jobs use read-only repository token permission, pinned official action commits, timeouts, and concurrency cancellation. No publishing, cloud credentials, Docker Hub login, or `pull_request_target` is configured.

The backend job uses Python 3.12, `requirements.lock`, `pip check`, runtime-lock synchronization, Ruff, and the complete pytest suite. Coverage covers `backend` and `ml`, uploads XML, and must reach **95%**. The [latest hosted PR #7 run](https://github.com/Saswata2006/DriftLens/actions/runs/50808295645) passed **328 tests at 95.69%**. Tests use temporary databases. The frontend job uses Node 22, `npm ci`, typecheck, ESLint, 36 Vitest tests, the production Next.js build, and both npm audits.

The Docker job builds the existing Compose services on the GitHub Ubuntu runner, which is expected to be **x86_64**. The repository's previous local container verification was **ARM64**. The CI job reports `uname -m`; an AMD64 runtime result must come from an actual hosted run. `scripts/verify_container_browser.sh` checks port availability, creates a unique Compose project and fresh named volume, waits up to 180 seconds for both services to be healthy, runs seven browser tests across six Playwright specifications with one worker, prints logs on failure, then removes only its own containers and volume. Failure artifacts include Playwright output from this synthetic test database. The specs preserve flagship benchmark assertions, six dashboards, upload, export, 88 responsive checks, and accessibility scans.

The image security job builds both final runtime images locally in its own runner and obtains their exact Docker image IDs. Pinned Trivy Action scans OS and application packages at all severities into JSON. `scripts/check_image_security.py` prints CVE, package, installed version and available fix for critical/high findings, then **fails** if either report is missing or either image has any critical or high finding. Reports upload even when the gate fails. Functional jobs remain distinguishable from the security job. The [latest hosted AMD64 scan](security/phase-e1-1-rollback.md) found 47 backend and 46 frontend high occurrences, with no listed fixed versions for highs. They are **not accepted**; the strict release gate failed and remains mandatory.

## Local reproduction

```bash
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pip check
.venv/bin/python scripts/sync_runtime_lock.py --check
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
.venv/bin/python -m pytest -q --cov=backend --cov=ml --cov-report=term-missing --cov-report=xml:coverage.xml --cov-fail-under=95
cd frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
npm audit --omit=dev
npm audit
cd ..
docker compose config --quiet
scripts/verify_container_browser.sh
```

For image scans, build with `docker compose -p driftlens_ci_security build`, inspect each image's ID, and run `trivy image --image-src docker --scanners vuln --format json --output <report>.json <image-id>`. Then run `python scripts/check_image_security.py <backend-report>.json <frontend-report>.json`. This command is expected to fail the strict gate while high findings remain.

If browser integration cannot start, check ports 3000 and 8000 with `lsof`, Docker health with `docker compose ps`, and backend readiness at `/ready`. Do not reuse a populated test volume, increase monitoring concurrency, or delete unrelated volumes. If security scanning fails to download its DB or produce both JSON reports, treat the security result as incomplete and failing. The [advisory-specific exception policy](security/vulnerability-exception-policy.md) requires fresh Debian evidence and exact, signed owner-approved, expiring tuples; all current entries remain candidates, so the image gate remains blocked. The [Phase G3 closure](security/phase-g3-security-closure.md) records the remaining security limitations. The [latest hosted PR #7 run at `47cf19d`](https://github.com/Saswata2006/DriftLens/actions/runs/51836754444) passed backend, frontend, and container browser integration; the image security gate failed. The Phase G policy work has not been committed or verified by hosted CI.
