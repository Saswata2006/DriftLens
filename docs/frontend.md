# DriftLens Frontend Developer & Release Guide (Day 6)

## 1. Environment & Resolved Versions

- **Node.js**: Verified on `v22.23.5` (compatible with Next.js `16.x` `>=20.9.0` and Vitest `5.1.2` `^22.12.0`).
- **Package Manager**: `npm` `10.9.9` with reproducible lockfile [`frontend/package-lock.json`](../frontend/package-lock.json).
- **Production Dependencies**:
  - `next`: `16.5.1` (`postcss@8.5.23`)
  - `react` / `react-dom`: `19.3.1`
  - `zod`: `4.6.7`
  - `@tanstack/react-query`: `5.108.7`
  - `plotly.js-dist-min`: `3.7.0` (browser-only dynamic client import)
  - `lucide-react`: `0.475.0`
  - `class-variance-authority`: `0.7.1`, `clsx`: `2.1.1`, `tailwind-merge`: `3.7.3`
- **Development & QA Dependencies**:
  - `typescript`: `5.9.3`, `eslint`: `9.39.5`, `eslint-config-next`: `16.5.1` (ESLint 9 flat config)
  - `tailwindcss` / `@tailwindcss/postcss`: `4.3.5`
  - `vitest`: `5.1.2`, `jsdom`: `26.1.0`, `@testing-library/react`: `16.3.3`, `@testing-library/jest-dom`: `6.9.1`
  - `@playwright/test`: `1.66.0`, `@axe-core/playwright`: `4.14.1`

No remote font downloads or secret environment files are required for local execution. Typography uses local/system stacks defined in [`frontend/src/app/globals.css`](../frontend/src/app/globals.css).

## 2. Clean Installation & Environment Configuration

```bash
cd frontend
cp .env.example .env.local   # optional; defaults to http://127.0.0.1:8000
npm ci
```

`frontend/.env.example`:

```dotenv
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

## 3. Running Locally (Backend + Frontend)

Start the single-worker FastAPI + DuckDB backend first from the repository root:

```bash
.venv/bin/python scripts/generate_demo_data.py
DRIFTLENS_DB_PATH=data/driftlens.duckdb .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

Then start the Next.js frontend on localhost:

```bash
# Development server
cd frontend
npm run dev

# Or production server
cd frontend
npm run build
npm run start
```

Note: [`frontend/next.config.ts`](../frontend/next.config.ts) sets `experimental.turbopackPluginRuntimeStrategy: "workerThreads"` so Next.js 16 Turbopack builds work cleanly in restricted or sandboxed environments as well as standard hosts.

## 4. Testing, Linting & Production Build

```bash
cd frontend
npm run typecheck
npm run lint
npm test
npm run build
```

For live end-to-end verification against running localhost backend and production frontend servers:

```bash
cd frontend
npx playwright install chromium   # once if Chromium binary is not yet installed
npx playwright test --workers=1
```

## 5. Security Audit Status (Phase F)

- `npm audit --omit=dev --json`: **0 vulnerabilities** (`prod: 30`)
- `npm audit --json`: **0 vulnerabilities** (`total: 602`)

Note: A zero-vulnerability `npm audit` report removes known tracked npm advisories in the lockfile, but does not by itself guarantee complete application security.

## 6. Accessibility Scope & Limitations

- Verified with `@axe-core/playwright` (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`, `wcag22aa`) across all 11 primary desktop routes (dark and light themes) and the `390x844` mobile navigation drawer with `0` detected violations, alongside unit/manual keyboard focus-trap, skip-link, landmark, and reduced-motion checks. This engineering verification is not formal WCAG certification.
- DriftLens Days 1–6 is intended strictly for **local single-user deployment** (`127.0.0.1` binding, single Uvicorn worker for DuckDB writes, no authentication or multi-tenant isolation). Docker full-stack runtime verification belongs to Day 7.
