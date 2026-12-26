# Phase D image and application security assessment

These scans cover the exact locally built ARM64 runtime images, using Trivy 0.77.0 and vulnerability DB version 2, updated 2026-12-20 13:09:48 UTC (downloaded 2026-12-20 17:19:04 UTC). JSON evidence is in `trivy-phase-d-backend.json` and `trivy-phase-d-frontend.json` in this directory.

| Runtime image | Image ID | Size | Critical | High | Medium | Low | Unknown | Unique advisory IDs |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Backend | `sha256:ba71e51d1c55cac9e42f1fecf0b2c1e942295f692cfe44f2fd1ddef868314a60` | 797,374,637 bytes | 0 | 47 | 71 | 67 | 11 | 103 |
| Frontend | `sha256:4ca44419a9ee27a458ef77c951fa61cc76e3ab7cc54964186af2a6b893bfec97` | 455,550,834 bytes | 0 | 46 | 70 | 65 | 11 | 103 |

Counts are finding occurrences, not distinct vulnerabilities. Trivy reported no fixed version for these findings in the scanned database. High findings are concentrated in Debian base packages including `util-linux`, `libmount1`, `libsqlite3-0`, `bsdutils`, `libblkid1`, and `libuuid1`. The runtime backend still removes the `mount` executable package, runs as non-root, and uses exact Python runtime locks; both services retain dropped capabilities and no-new-privileges. These controls reduce exposure but do not clear vulnerable packages. The strict image gate is unchanged and remains blocked. No risk acceptance or security clearance is recorded.

Phase D adds owner authentication, CSRF checks, rate limits, private operational metrics, and consistent backup/restore. The browser tests exercise unauthorized access, login, logout, and the prior analytical workflows. The application remains local-only. The process environment exposes the owner password hash to privileged host/Docker operators; session and rate state are process-local; and backend analytical peak memory is not formally bounded by CSV preflight. See the [operations runbook](../operations-phase-d.md).
