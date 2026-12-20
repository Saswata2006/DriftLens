# Phase B4 hosted backend CI verification

## Root cause

[GitHub Actions run 49567716592](https://github.com/Saswata2006/DriftLens/actions/runs/49567716592), `Backend functional checks` → `Pytest and coverage`, failed at `tests/test_deprecated_slice_f1.py::test_old_persisted_alerts_are_not_reinterpreted`. The test called `load_csv("data/reference/loan_reference.csv")`, which raised `DatasetNotFoundError` at `backend/app/services/ingestion.py:138`. The CSV is generated locally and excluded by `.gitignore`; checkout on the hosted runner contains only `.gitkeep`. The hosted summary was 1 failed, 289 passed, and 95.22% coverage, so coverage was not the failing gate.

The original test was reproduced in a clean `python:3.12-slim` Linux container with `requirements.lock` installed and empty `data/reference` and `data/current` directories. It failed with the same exception and path.

## Change

The legacy persisted alert compatibility test now generates deterministic scenario CSVs in pytest's temporary directory and loads the `reference` and `current_stable` paths from the generated manifest. It retains the assertions that a legacy payload restores `legacy_v1` and leaves persisted alerts unchanged. No production, policy, benchmark, report export, dependency, workflow, or security gate files changed.

## Verification

- Local Python 3.12.16: 290 passed; coverage 95.22%, above the required 95%.
- Ruff check and format check: passed. `pip check`: passed. Runtime lock check: current, 27 pinned packages.
- Frontend: typecheck, lint, 36 Vitest tests, and production build passed. Vitest printed non-fatal jsdom canvas messages.
- Docker browser integration: 5 Chromium tests passed, including benchmark and export privacy checks.
- Clean Linux Python 3.12.16 (`linux/arm64`) with empty generated-data directories: 290 passed, 95.22% coverage. Ruff check and format check, `pip check`, and runtime lock check also passed.

## Limitations

Local Docker ran on Apple Silicon. The original failure reproduced in an emulated `linux/amd64` container. An attempted fixed-suite run under x86 emulation segfaulted in QEMU after `pip check` and runtime lock verification; the complete fixed-suite verification therefore used native `linux/arm64`. A new hosted GitHub Actions run requires a reviewed commit and was not performed. The separate image security gate and security-hardening branch were not changed.
