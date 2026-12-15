# Latest inspected main-branch image security audit

Source: [GitHub Actions run 49392841400](https://github.com/Saswata2006/DriftLens/actions/runs/49392841400), commit `f4398c3bbd5965dc2db16849358cd9e5e2d4a68a`, started 2026-12-14 21:06:37 UTC. The `image-security-reports` artifact contains the exact final-image Trivy JSON reports. This is an **AMD64 hosted** assessment; the separate [local ARM64 assessment](container-scans.md) is not interchangeable with it.

| Runtime image | Image ID | Architecture | Scanner | Critical | High | Medium | Low | Unknown |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Backend | `sha256:1a5bf63b3650db86a394d6323ca63b13526705f97775e32cb8419147268634ad` | linux/amd64 | Trivy 0.70.0 | 0 | 48 | 62 | 69 | 14 |
| Frontend | `sha256:bf42c48d3c40d9dbd9dc3a00d1dfd3540f9d5a1da41cf38c698cb7d62f1f9f2a` | linux/amd64 | Trivy 0.70.0 | 0 | 46 | 60 | 66 | 14 |

The backend report was created at 21:07:57 UTC and the frontend report at 21:08:03 UTC on 14 December 2026. The artifact did **not** include vulnerability-database metadata, and the job's metadata-copy step failed; the exact hosted DB update/download timestamp therefore remains unverified. The image scans themselves completed and the strict gate failed on findings, not on a scan error. Record DB freshness in a successful metadata artifact on a future run before treating it as verified.

Of the **48 backend high findings**, **47** are OS package findings with no fixed version listed in the report. All **46 frontend high findings** likewise list no fix. These are unresolved, not accepted. The remaining backend high is `CVE-2025-47273`, attributed by Trivy to `setuptools 70.3.0` with fixed version `78.1.1`. Prior runtime inspection found no installed setuptools distribution after image-build removal; Trivy still reports inherited image metadata. That discrepancy needs image-layer/SBOM reconciliation and is not classified as a false positive. Medium, low and unknown findings remain in the machine-readable reports and are not blanket-waived.

The [main CI run](https://github.com/Saswata2006/DriftLens/actions/runs/49392841400) passed backend, frontend and container browser integration jobs but failed the image security job. Stable release security approval and public deployment remain blocked. Rebuild and rescan when supported OS fixes appear; any risk acceptance must be explicit, scoped and owner-reviewed.
