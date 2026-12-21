# Phase D2.1 hosted privacy regression

Review of PR #7 at `70be5991f971fc2cc9ae5c1d69dd26998a504c37`. The [hosted backend job](https://github.com/Saswata2006/DriftLens/actions/runs/50802730459/job/156780695074) failed with 325 passing tests and one failure in `test_dataset_paths_and_contents_are_not_logged`; coverage was 95.68%, above the unchanged 95% gate. The hosted frontend and container browser jobs passed. The separate strict image gate remains blocked by 47 backend and 46 frontend HIGH finding occurrences.

## Root cause and reproduction

`ml.drift_simulator.generate_all_scenarios` logged `str(target_path)` in the structured `ml.drift_simulator` INFO event for each generated dataset. Pytest's captured log included the private synthetic directory and CSV filename. No pandas, DuckDB, or Uvicorn exception caused the failing assertion. The local macOS worktree had already removed that `path` field, but the removal was uncommitted and therefore absent from the hosted checkout.

A clean archive of `70be599` was mounted into a Linux `python:3.12-slim` container. After installing `requirements.lock`, the failing test reproduced: one failure with the same private path in `ml.drift_simulator` log records. The corrected `ml/drift_simulator.py` and privacy test were copied into that same clean archive; the isolated test then passed.

## Remediation and verification

The structured success event retains scenario, row count, and seed, while omitting the destination path. Directory creation, CSV writing, and manifest writing now turn path-bearing `OSError`s into generic exceptions with suppressed original traceback context; structured error events retain the scenario where available and the exception type, without file paths or CSV contents. New controlled tests exercise both CSV and manifest write failures and inspect captured logs and rendered traceback text. Existing authentication logging tests remain in place.

The backend container disables only Uvicorn's raw access log, which otherwise logs URL paths containing run or record identifiers. DriftLens's structured request log remains active and records route templates, status, duration, and request ID. The built ARM64 backend image command contains `--no-access-log` and still runs as `driftlens` with one worker. Local documented Uvicorn startup commands use the same flag.

In clean Linux Python 3.12.16 with locked dependencies: the formerly failing test passed; 23 privacy, recovery, authentication, and Host-validation tests passed; the full suite passed **328 tests at 95.69% coverage**. Ruff lint and format, pip check, and 32-package runtime-lock verification passed. Git whitespace checks passed locally. No analytical thresholds, synthetic seeds, CI gates, or frontend files changed.

The corrected worktree has not been committed or pushed, so there is no hosted CI pass for this fix. The image security gate remains blocked and stable release readiness remains blocked. Third-party loggers and operator-run Uvicorn commands without the documented flag require separate review; this remediation covers the confirmed application logger and the packaged runtime command.
