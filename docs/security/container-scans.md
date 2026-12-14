# Day 7 container image scans (15 December 2026)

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
