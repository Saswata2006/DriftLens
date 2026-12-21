# Phase D2 operational and disaster recovery gate

Local verification on `feat/production-hardening`, based on `ba27584`. The pre-existing modified screenshots and untracked Trivy reports were preserved. No commit, push, merge, permission change, publication, or deployment occurred.

## Hosted baseline

PR #7 remains open at `ba27584`. Its backend, frontend, and container browser jobs passed. The [image security job](https://github.com/Saswata2006/DriftLens/actions/runs/50743902550/job/156591010790) failed with exit code 1 because Trivy 0.70.0 found 47 HIGH backend occurrences and 46 HIGH frontend occurrences (both 0 CRITICAL). Backend counts were 71 MEDIUM, 67 LOW, 20 UNKNOWN; frontend counts were 70 MEDIUM, 65 LOW, 20 UNKNOWN. The uploaded reports are historical for the hosted commit, not scans of the D2 worktree. The strict gate and all four jobs are unchanged.

## Confirmed operational gaps and fixes

- Backup export left partial directories on failure. It now stages under a private pending directory, verifies SHA-256 hashes, enforces a configurable 1 GiB default export cap, publishes a complete artifact, and removes its pending directory on failure.
- Restore used a final rename that could replace a destination created concurrently. It now publishes with an atomic no-replace hard link after import, row-count comparison, and checkpoint. Existing destinations are refused.
- Backup manifest paths and export symlinks were insufficiently validated. Verification now rejects traversal entries and symbolic links. Artifact directories and files use restricted permissions.
- Live CSV ingestion used fixed column, field, cell, and estimated DataFrame limits even though other limits were configurable. All four are now configurable and passed into upload ingestion.
- Per-address rate-limit maps could retain unbounded expired address entries. New addresses trigger pruning at a 4096-address cap and are denied if all entries remain active.
- Operational metrics lacked explicit authentication and backup outcome counters and monitoring failure counts. These are now process-local counters available only from the authenticated metrics endpoint. Synthetic failure tests verify capacity release.
- CSV temporary paths and generated synthetic dataset paths were logged. They are now omitted, with a privacy regression test checking paths and CSV contents.
- Compose lacked PID limits. Backend and frontend now use 256 and 128 PID caps respectively, alongside their existing read-only, non-root, memory, CPU, dropped-capability, no-new-privileges, and loopback controls.

DuckDB's documented `EXPORT DATABASE` and `IMPORT DATABASE` commands are used under the single-process `DatabaseManager` lock. A completed backup is consistent with application writes at export time. The manifest is an integrity check, not an authenticity signature against modification of both artifact and manifest.

## Recovery evidence

An isolated synthetic database registered the demo model and version, executed `monitoring_performance_degradation` and `slice_hidden_failure`, and saved two runs. An authenticated, CSRF-protected API backup was verified and restored into a separate database. A fresh application instance started against that restored file; model and run lists, model version detail, historical metrics, full report JSON, alerts, and slice responses matched before and after exactly. The local restore took **0.04 seconds** and restore-to-verified-readiness took **0.19 seconds** for this small synthetic artifact. These are controlled measurements, not production RTO guarantees. The potential data-loss boundary is the last verified completed backup; later writes are absent from it.

Tests also rejected corrupted and missing files, traversal entries, an existing restore destination, interrupted publication, an over-size export, and an interrupted checksum. A concurrent-write test confirmed that backup waits for an active database transaction and includes its committed row. Failed backup operations left no published or pending artifact. Retention remains manual and disabled by default; it neither deletes the monitoring database nor runs automatically.

## Regression and limits

The complete Python suite passed: **326 tests, 95.68% coverage** (minimum 95%). Ruff lint/format, pip check, 32-package runtime-lock synchronization, TypeScript, ESLint, 36 Vitest tests, Next production build, both npm audits (zero advisories), Compose validation, actionlint, and Git whitespace checks passed. The seven existing Playwright tests passed with one worker, including 88 responsive checks, accessibility assertions, sanitized exports, and both frozen flagship benchmarks. A separate live restart drill rejected the old session and retained model metadata. In the final disposable Compose stack, the restored database held **29 runs**; in-container restore took **0.46 seconds**, and backend start-to-readiness after interruption took **2.20 seconds**. Protected frontend navigation redirected to login while the backend was stopped and reached the dashboard after restart and reauthentication. Old sessions were rejected after restart; model and run lists were unchanged after reauthentication. An oversized declared request returned 413, and an unauthenticated backup request returned 401.

Pandas materialization can exceed its estimate. Upload streaming has a timeout, but the analytical thread cannot be safely killed after it starts; cancellation does not guarantee immediate CPU or memory release. Container memory caps can terminate the process under larger workloads. The backup size cap is checked after export, so transient disk use can exceed it; the Docker volume has no per-backup quota. Session, rate, and metric state are process-local and reset on restart. A backup pauses database operations while it exports. No production RTO or RPO is claimed. The strict image security gate remains blocked; stable release readiness is **BLOCKED**.
