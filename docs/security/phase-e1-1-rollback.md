# Phase E1.1 rollback and container security closeout

Review date: 2026-12-21. Branch `feat/production-hardening`, HEAD `c3ba29004bf1f479ae75b29161333dff08fb69f8`. No commit, push, merge, deployment, permission change, vulnerability suppression, or CI-gate change was made during this review.

## Rollback integrity

The complete tracked working-tree diff contains only 35 existing modified PNG screenshots. The three pre-existing untracked evidence files (`phase-d2-1-privacy-ci.md` and two Phase D ARM64 Trivy JSON reports) were preserved. There are no tracked edits to Python constraints, locks, Dockerfiles, Compose, application settings, or CI. `pyproject.toml` still requires `>=3.12,<3.13`; the backend build/runtime both use `python:3.12-slim`; the frontend uses Node 22 Bookworm for build and Node 22 Trixie for its standalone runtime. No distroless or Python 3.13 configuration remains in those files. Runtime-lock synchronization, Compose configuration, and Git whitespace checks passed. The existing four-job workflow and strict image gate are unchanged.

## Latest hosted PR #7 run

[Run 50808295645](https://github.com/Saswata2006/DriftLens/actions/runs/50808295645) at `c3ba290`: backend functional checks **PASS** (328 Python tests, 95.69% coverage, including the corrected D2.1 privacy regression); frontend functional checks **PASS**; container browser integration **PASS**; image security gate **FAIL**. PR #7 remains open.

The exact [image security artifact](https://github.com/Saswata2006/DriftLens/actions/runs/50808295645/artifacts/17441380427) contains Trivy 0.70.0 reports for Linux amd64 Debian 13.8 runtime images. The vulnerability DB was updated at `2026-12-21T11:02:03.660774006Z`; scan metadata was recorded at `2026-12-21T13:13:58Z`.

| Image | Image ID | Critical | High occurrences | Distinct high advisory IDs | Medium | Low | Unknown | High findings with a listed fixed version |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Backend | `sha256:471a2f0e4d67f1a37ebd860e8f2350778fefb0c56752544123fcac914495a46f` | 0 | 47 | 15 | 71 | 67 | 20 | 0 |
| Frontend | `sha256:66e10bfbb1bc3ba2d3befab80e63678cb6f746590a978ab8439e6ef5338d669f` | 0 | 46 | 15 | 70 | 65 | 20 | 0 |

The 15 distinct high IDs are `CVE-2025-69720`, `CVE-2026-119373`, `CVE-2026-119374`, `CVE-2026-119379`, `CVE-2026-119586`, `CVE-2026-154739`, `CVE-2026-154740`, `CVE-2026-16742`, `CVE-2026-54369`, `CVE-2026-76642`, `CVE-2026-78408`, `CVE-2026-78409`, `CVE-2026-78410`, `CVE-2026-91094`, and `CVE-2026-9538`. The four util-linux advisories account for 32 package occurrences in each image. The backend has one additional ncurses package occurrence (`libncursesw6`). The Perl finding is `fix_deferred`; the remaining HIGH occurrences are marked `affected`.

Compared with the [preceding PR #7 scan](https://github.com/Saswata2006/DriftLens/actions/runs/50802730459/artifacts), both high counts and every high advisory/package/installed-version/fix tuple are unchanged. Both scans used Trivy 0.70.0 and the same DB update timestamp; only image IDs and artifact scan times differ. The untracked Phase D ARM64 reports use Trivy 0.77.0 and are historical evidence, not substitutes for these hosted amd64 images.

Trivy lists no fixed version for any current HIGH finding. Debian's tracker still lists Trixie as vulnerable for representative affected sources: [util-linux CVE-2026-76642](https://security-tracker.debian.org/tracker/CVE-2026-76642), [sqlite3](https://security-tracker.debian.org/tracker/source-package/sqlite3), [ncurses CVE-2025-69720](https://security-tracker.debian.org/tracker/CVE-2025-69720), [dpkg CVE-2026-91094](https://security-tracker.debian.org/tracker/CVE-2026-91094), and [Perl CVE-2026-9538](https://security-tracker.debian.org/tracker/CVE-2026-9538). Some fixes exist in Debian forky/sid, but those are different suites and are not supported point updates for the present Trixie runtime. No package or base-image upgrade meets the evidence threshold for this bounded phase.

Functional readiness for the local research workflow is **PASS** on the hosted functional checks. Security readiness and stable release readiness remain **BLOCKED**. Keep the strict gate, stop experimental runtime migration, and complete DriftLens as a documented local research prototype until supported runtime-base fixes and a passing exact-image scan are available.
