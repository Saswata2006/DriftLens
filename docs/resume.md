# DriftLens resume bullets

Use the variant that matches the role. These statements describe the unmerged `feat/production-hardening` branch at `c3ba290`. All experiments below are synthetic; the application is locally containerized and its strict image security gate remains blocked.

## Data Science internship

- Built a batch model-monitoring workflow that detected a **20.61 percentage-point** accuracy decline despite **0 of 8** flagged input features in a controlled synthetic experiment.
- Developed slice diagnostics that exposed a **58.09-point** small-business accuracy decline, with support counts, confusion matrix and Wilson interval to qualify the finding.
- Implemented drift, classification, high-confidence error and calibration analysis with **95.69%** hosted-measured backend and ML coverage.

## Machine Learning and MLOps internship

- Containerized a FastAPI, Next.js and DuckDB observability stack with pinned Python/npm dependencies, persistent storage, non-root runtimes and a single-writer backend.
- Added isolated Docker browser CI and a strict Trivy image gate; the [latest PR #7 run](https://github.com/Saswata2006/DriftLens/actions/runs/50808295645) passed functional jobs while unresolved high findings kept security approval blocked.
- Verified **328 Python**, **36 Vitest** and **7 Playwright tests across six specifications** in hosted CI, including synthetic degradation and slice-failure regressions.

## Software Engineering internship

- Built a typed Next.js and FastAPI diagnostic application with six analytical dashboards, historical monitoring, sanitized report export, and single-owner authentication.
- Automated locked installs, linting, type checks, coverage, Docker integration and sequential Playwright checks; achieved **95.69%** hosted-measured backend/ML coverage and **88** responsive checks.
- Implemented verified DuckDB backup/recovery and local-only, non-root read-only Compose services; maintained a strict image security gate.

