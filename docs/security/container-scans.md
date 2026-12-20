# Container image security evidence

The fresh Phase C scans and before/after image IDs, sizes, and finding counts are recorded in the [infrastructure verification report](../infrastructure-phase-c.md), with four `trivy-phase-c-*.json` reports in this directory. The [focused regression review](phase-c-regression-review.md) reconciles the A2 and Phase C high counts. The Phase C candidate remains blocked by the strict image gate.

## Phase A2 targeted remediation — 15 December 2026

The [deduplicated assessment](high-advisory-assessment.md) reviews all **12 unique high advisories** across both images. Removing the optional `mount` package after simulated dependency checks removed its executable and **four high, one medium and one low finding occurrence per image**. The same 12 unique high advisory IDs remain because other affected packages are still present. The final [backend](trivy-backend.json) and [frontend](trivy-frontend.json) reports retain the strict release block. The preceding reports are preserved as [backend pre-A2](trivy-backend-pre-a2.json) and [frontend pre-A2](trivy-frontend-pre-a2.json). The exact setuptools attribution was resolved to pip's vendor SBOM; no exception was added. No final base distribution was changed.

| Image | Final local Docker image ID | Bytes | Critical | High | Medium | Low | Unknown |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Backend | `sha256:d667639dbc8a3464eaa2b38bd6aed609bf9a05711a9ccf01302064b6c0e13ab4` | 869,878,202 | 0 | 44 | 61 | 68 | 14 |
| Frontend | `sha256:dec4ee8b29e53d88dd22692ed4b5540b92a60260c82cb068bb68b6df5f6168bb` | 505,391,716 | 0 | 42 | 59 | 65 | 14 |

Both final scans used Trivy **0.77.0** and the same [database metadata](trivy-db-metadata-2026-12-15.json) as the pre-A2 scans. Actual functionality, browser integration and persistence are covered in the [advisory assessment](high-advisory-assessment.md). No hosted CI run has executed these uncommitted changes.

## Earlier Phase A1 baseline (preserved for comparison)

The Phase A1 **Trivy 0.77.0** scans used the local Docker image source and complete OS plus application dependency detection. Database schema version **2** was updated **2026-12-14 19:30:08 UTC** and downloaded **20:08:38 UTC**; its next scheduled update was **2026-12-15 19:30:08 UTC**. See the captured [DB metadata](trivy-db-metadata-2026-12-15.json), preserved [backend JSON](trivy-backend-pre-a2.json), preserved [frontend JSON](trivy-frontend-pre-a2.json), and final occurrence-level [findings register](findings-register.csv). The Phase A1 images had no Dockerfile remediation; Phase A2 removed `mount` as documented above.

| Image | Docker image ID / local digest | Platform | Bytes | Critical | High | Medium | Low | Unknown | Unique high advisories |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Backend | `sha256:32dcc394efff253cdc1712c8012aa3153537e2676c8f495ee86d44c736ade88d` | linux/arm64 | 869,860,352 | 0 | 48 | 62 | 69 | 14 | 12 |
| Frontend | `sha256:459c1f66bf49242c9e857e384754b9e03fff550411d2b2c9263659ad3bd43ca6` | linux/arm64 | 505,379,331 | 0 | 46 | 60 | 66 | 14 | 11 |

Trivy's platform-specific artifact IDs in the JSON are `sha256:2e8da6a5d922e9da4c40539c2b19ff68bc4452e594e11f21bfd6b669d1d3fd09` (backend) and `sha256:0a3d7a071cd3f7f14c438d69fae660b6fc7beadcf31f8427e82728077454e2d2` (frontend). Both identify Debian **13.8**. The Docker IDs above identify the locally built manifest lists. The 48 and 46 counts are package/advisory occurrences; 12 and 11 are distinct high advisory IDs. All 11 OS high advisory IDs are shared across the images. They affect util-linux components, libacl, SQLite, systemd libraries, ncurses, and perl-base. **None of the 47 backend or 46 frontend OS high occurrences has a fixed Debian 13 version listed in the fresh scan.** Debian's tracker describes `CVE-2026-9538` in `perl` as vulnerable in trixie and fixed in newer releases, which is not a supported in-place trixie fix. Individual runtime exploitability remains under review; localhost binding is a boundary, not a waiver.

The twelfth backend high advisory is `CVE-2025-47273` for setuptools 70.3.0, fixed upstream in 78.1.1. The Phase A2 layer investigation in the [assessment](high-advisory-assessment.md) identified its pip vendor SBOM source; no executable setuptools distribution is present. The finding remains visible and unexcepted pending owner review.

The selected bases remain official `python:3.12-slim` and `node:22-trixie-slim` for runtime (with `node:22-bookworm-slim` for the frontend build). Their resolved baseline digests were `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`, `sha256:8aab0e10f343ab58893adc2250a47ec2bd1d3bf0d255e2d971a3045abbaea4e1`, and `sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070`, respectively. Both runtime images support the native ARM64 build and previously ran on hosted AMD64. A distroless or alternate distribution migration would require validating scientific wheels, native shared libraries, health checks, and DuckDB writes; no evidence-supported migration was made merely to lower scanner counts. The backend runtime inventory contains 30 Python distributions; the scan saw 87 backend and 79 frontend OS packages. Development test tools remain excluded from the backend runtime lock.

Compose now drops all Linux capabilities and sets `no-new-privileges` for both services. The isolated five-spec browser run passed with one Playwright worker, including both benchmarks, CSV upload, export, responsive and accessibility assertions. A separate task-owned run `run_ce1c210462fc` remained retrievable after backend restart and full container recreation with the same named volume; both services returned healthy. The existing non-root identities, persistent volume, localhost bindings, single writer, CORS and health checks remain. Read-only roots and resource/PID limits were not enabled without measured writable-path and workload evidence. The CI Trivy action now receives the explicit cache directory used by its metadata step and will attempt to upload scanner, DB, architecture and timestamp artifacts even if the strict findings gate fails. Hosted validation of that metadata repair is pending; no security clearance is claimed.

Previous locally reported sizes before Phase A1 were **869,797,243 backend** and **505,379,330 frontend** bytes. Phase A1 had unchanged severity counts and no package removal. Phase A2's package-removal results appear at the top of this document. Unresolved high findings continue to block stable release approval.

## Earlier Day 7 scan evidence

Trivy **0.77.0** scanned the final, locally built Docker images by exact image ID with `trivy image --image-src docker --scanners vuln --format json`. The vulnerability DB was updated **2026-12-14 19:30:08 UTC**, downloaded **2026-12-14 20:08:38 UTC**, and next due for update **2026-12-15 19:30:08 UTC**. It inspected Debian OS packages plus Python or Node packages. Trivy used some nonvendor severity ratings; the full evidence, CVE identifiers, installed versions, fixed versions, and affected package names are in the JSON reports below. Counts are package/CVE findings, so a single CVE can appear against multiple related packages.

| Image | Exact local image ID | Architecture | Size (bytes) | Critical | High | Medium | Low | Unknown |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Backend | `sha256:8fcc1ea14af7eeefab2167995373b5e1678368743e8972c0ae6625d78078deed` | arm64 | 869,797,243 | 0 | 48 | 62 | 69 | 14 |
| Frontend | `sha256:a6dc20e2b84cc2136e09c56284ec605fabc2ddfe4e8e6490b15f911ba9c03f69` | arm64 | 505,379,330 | 0 | 46 | 60 | 66 | 14 |

Machine-readable reports: [backend final](trivy-backend.json), [frontend final](trivy-frontend.json), [backend before remediation](trivy-backend-before.json), [frontend before remediation](trivy-frontend-before.json).

The [findings register](findings-register.csv) lists every finding with its advisory, package, severity, installed and fixed versions, component class, review status, and uncertainty. Regenerate it with `.venv/bin/python scripts/generate_security_register.py` after rescanning; entries are pending owner review, not risk acceptances.

The backend's first scanned image had 56 high, 94 medium, 90 low, and 14 unknown findings. The frontend's first scanned image had 2 critical, 58 high, 135 medium, 100 low, and 14 unknown findings. Applying available Debian security updates removed fixable libc, OpenSSL, zstd, PAM, util-linux, and other findings. The Node 22 Trixie runtime base removed the Bookworm zlib critical finding (`CVE-2023-45853`). Removing unused npm from the standalone frontend runtime removed its critical `cross-spawn` finding (`CVE-2026-137199`) and other npm toolchain findings. Updating pip to 26.3.1 removed its reported medium and low findings. No application lockfile was force-upgraded.

**Unresolved high findings:** Trivy reports 47 backend and 46 frontend OS package findings across 11 distinct CVE IDs: `CVE-2025-69720`, `CVE-2026-119373`, `CVE-2026-119374`, `CVE-2026-119379`, `CVE-2026-16742`, `CVE-2026-54369`, `CVE-2026-76642`, `CVE-2026-78408`, `CVE-2026-78409`, `CVE-2026-78410`, and `CVE-2026-9538`. Affected packages include util-linux components, libacl, SQLite, systemd libraries, ncurses, and perl-base. The scan lists **no fixed version** for these high findings. Monitor Debian advisories and rebuild/rescan when supported fixes land; project-owner review is required before release. Localhost-only port binding reduces network exposure but does not resolve these findings.

The backend scan also reports `CVE-2025-47273` in `setuptools 70.3.0`, with fixed version 78.1.1. Runtime `importlib.metadata` and `pip list` found **no installed setuptools distribution** after it was removed during image build. Trivy attributes the finding to an inherited base-image SBOM layer, so it remains in the machine-readable scan pending scanner/base-image reconciliation; it is **not silently suppressed**. The scan also reports medium, low, and unknown OS findings with no blanket risk acceptance. Docker Scout remains unavailable without Docker sign-in; Trivy completed both image scans without it.

The remaining high findings are release blockers unless the project owner explicitly reviews and accepts them. Rescan both final image IDs after base-image updates or package fixes. The reports are a point-in-time assessment, not a permanent clearance.
