# Continuous integration and release verification

`.github/workflows/ci.yml` runs four separate jobs on Ubuntu 24.04: backend checks, frontend checks, full-stack browser integration, and a strict image security gate. It runs for pushes to `main` and `feat/deployment-documentation`, pull requests targeting `main`, and manual dispatch. Jobs use read-only repository token permission, pinned official action commits, timeouts, and concurrency cancellation. No publishing, cloud credentials, Docker Hub login, or `pull_request_target` is configured.

The backend job uses Python 3.12, `requirements.lock`, `pip check`, runtime-lock synchronization, Ruff, and all 281 pytest tests. Coverage covers `backend` and `ml`, uploads XML, and must reach **95%**; the measured local baseline was **95.03%**. Tests use temporary databases. The frontend job uses Node 22, `npm ci`, typecheck, ESLint, 36 Vitest tests, the production Next.js build, and both npm audits.

The Docker job builds the existing Compose services on the GitHub Ubuntu runner, which is expected to be **x86_64**. The repository's previous local container verification was **ARM64**. The CI job reports `uname -m`; an AMD64 runtime result must come from an actual hosted run. `scripts/verify_container_browser.sh` checks port availability, creates a unique Compose project and fresh named volume, waits up to 180 seconds for both services to be healthy, runs all five unchanged Playwright specs with one worker, prints logs on failure, then removes only its own containers and volume. Failure artifacts include Playwright output from this synthetic test database. The specs preserve flagship benchmark assertions, six dashboards, upload, export, 88 responsive checks, and accessibility scans.

The image security job builds both final runtime images locally in its own runner and obtains their exact Docker image IDs. Pinned Trivy Action scans OS and application packages at all severities into JSON. `scripts/check_image_security.py` prints CVE, package, installed version and available fix for critical/high findings, then **fails** if either report is missing or either image has any critical or high finding. Reports upload even when the gate fails. Functional jobs remain distinguishable from the security job. Current [local findings](security/container-scans.md) include unresolved highs; they are **not accepted** and the release gate is expected to fail until remediated or individually reviewed by the project owner.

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

If browser integration cannot start, check ports 3000 and 8000 with `lsof`, Docker health with `docker compose ps`, and backend readiness at `/ready`. Do not reuse a populated test volume, increase monitoring concurrency, or delete unrelated volumes. If security scanning fails to download its DB or produce both JSON reports, treat the security result as incomplete and failing. GitHub-hosted results are pending until the workflow is pushed and executed; local validation does not establish hosted success.
