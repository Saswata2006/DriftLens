# Phase C security regression review — 20 December 2026

## Count reconciliation

The Phase A2 final reports and Phase C reports all used Trivy **0.77.0** against Debian **13.8** **ARM64** images. The A2 vulnerability database was schema 2, updated **2026-12-14 19:30:08 UTC** and downloaded **20:08:38 UTC**. The Phase C database was schema 2, updated **2026-12-20 13:09:48 UTC** and downloaded **17:19:04 UTC**. These are different vulnerability-data snapshots. The full JSON reports are [A2 backend](trivy-backend.json), [A2 frontend](trivy-frontend.json), [Phase C baseline backend](trivy-phase-c-baseline-backend.json), [Phase C baseline frontend](trivy-phase-c-baseline-frontend.json), [Phase C candidate backend](trivy-phase-c-candidate-backend.json), and [Phase C candidate frontend](trivy-phase-c-candidate-frontend.json).

| Image | A2 high occurrences | Phase C baseline high | Phase C optimized high | A2 unique high IDs | Phase C optimized unique high IDs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Backend | 44 | 48 | 47 | 12 | 15 |
| Frontend | 42 | 46 | 46 | 11 | 15 |

The **same four high advisory/package/version tuples** appear in the Phase C baseline and optimized images but not in A2:

| Advisory | Package | Installed Debian version | Phase C status | Fixed version listed |
| --- | --- | --- | --- | --- |
| `CVE-2026-91094` | `dpkg` | `1.22.22` | affected | none |
| `CVE-2026-119586` | `libsqlite3-0` | `3.46.1-7+deb13u2` | affected | none |
| `CVE-2026-154739` | `libsqlite3-0` | `3.46.1-7+deb13u2` | affected | none |
| `CVE-2026-154740` | `libsqlite3-0` | `3.46.1-7+deb13u2` | affected | none |

`dpkg` and `libsqlite3-0` have **the same installed versions** in A2, Phase C baseline, and Phase C candidate. All previously reported high advisory/package/version tuples persist, except the backend setuptools item below. The Phase C baseline therefore proves the four additional occurrences are attributable to changed vulnerability data or classification, not to the multi-stage Dockerfile. The newer two SQLite advisories show published dates of 17 December in Trivy; the other two have earlier published dates but were absent from the 14 December DB snapshot. Their precise DB ingestion or severity-change time is not established by these reports.

Across the recorded package inventories, the only A2-to-Phase-C baseline version differences were `login.defs` and `passwd` 4.17.4 → 4.17.5; neither accounts for any of the new high tuples. No package version changed between the Phase C baseline and candidate inventories. The optimized candidate omits build tooling rather than upgrading the affected OS packages.

The optimized backend removes `CVE-2025-47273` for setuptools 70.3.0, taking backend high occurrences from the refreshed baseline's **48 to 47**. It also removes two lower-severity setuptools findings. No other high tuple was added or removed between the Phase C baseline and candidate. The frontend Dockerfile and lock were unchanged. Its A2-to-Phase-C increase is exactly the four scan-data findings above.

The eleven common high advisory IDs in both services are `CVE-2025-69720`, `CVE-2026-119373`, `CVE-2026-119374`, `CVE-2026-119379`, `CVE-2026-16742`, `CVE-2026-54369`, `CVE-2026-76642`, `CVE-2026-78408`, `CVE-2026-78409`, `CVE-2026-78410`, and `CVE-2026-9538`. Their package/version tuples are unchanged; the linked JSON reports provide every occurrence.

The current candidate tags were rescanned by exact image ID after a later Docker build changed their manifest IDs. The rescans contain the **identical 196 backend and 192 frontend advisory/package/version/severity tuples** as the saved candidate scans. The candidate JSON files now identify the current images: backend `sha256:8c17be67a98ab3e7ee2c5589853aa2c60cea9f2b27ce860f1ac50ad556d2816c` and frontend `sha256:b8e95494cbf67ad61f78bc3203a76ec774bf4db28931a4086b9313a711351585`. This corrected a scan-to-tag evidence mismatch; it did not change the application or finding counts.

## Security controls and integration

`mount` remains explicitly removed in both runtime Dockerfiles and `dpkg-query -W mount` found no package in either optimized image. The effective Compose configuration binds backend and frontend only to `127.0.0.1`, sets `cap_drop: [ALL]` and `no-new-privileges:true` for both, and retains the named DuckDB volume. Image metadata declares non-root `driftlens` and `node` users. The backend still runs one Uvicorn worker. `docker-compose.yml`, `frontend/Dockerfile`, and `scripts/check_image_security.py` are unchanged from `origin/feat/security-hardening`; the strict gate has no suppressions or exceptions.

The Phase B4 compatibility test file matches commit `0aea06e` byte-for-byte (Git blob `1f61ae60903f693dd484ca7abfff7b7e2e3521f6`). The merged `backend`, `ml`, held-out summary, and scientific evaluation scripts have no differences from `main`; the frozen `evidence_v2` logic and evidence files are intact. The focused B4 and alert reliability/boundary suite passed **68 tests**. Phase C's earlier clean full Python run passed **290 tests at 95.22% coverage**, and its isolated five-spec browser run passed both scientific benchmarks and export privacy assertions.

## Decision and blockers

No newly introduced high vulnerability or security-control regression was found. The only corrections in this review are the current candidate scan artifacts, image IDs and size in the Phase C report, and this explanation. The strict image gate remains **BLOCKED**: the candidate backend has **47 high** and frontend **46 high** finding occurrences, all in OS packages and with no fixed version listed in the current Trivy report. No finding was suppressed or accepted. A hosted AMD64 scan and hosted CI run still require a reviewed commit; neither was performed here.
