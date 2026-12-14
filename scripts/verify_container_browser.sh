#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
docker_cli="${DOCKER_CLI:-docker}"
project="${DRIFTLENS_VERIFY_PROJECT:-driftlens_verify_$(date +%s)_$$}"
volume="${project}_duckdb_data"

if lsof -nP -iTCP:3000 -iTCP:8000 -sTCP:LISTEN >/dev/null; then
  echo "Ports 3000 or 8000 are in use; stop only your own test stack or choose another time." >&2
  exit 1
fi
if "$docker_cli" volume inspect "$volume" >/dev/null 2>&1; then
  echo "Refusing to reuse existing volume: $volume" >&2
  exit 1
fi

cleanup() {
  status=$?
  if [ "$status" -ne 0 ]; then
    "$docker_cli" compose -p "$project" ps || true
    "$docker_cli" compose -p "$project" logs --tail=200 backend frontend || true
  fi
  "$docker_cli" compose -p "$project" down --remove-orphans || true
  "$docker_cli" volume rm "$volume" >/dev/null 2>&1 || true
  exit "$status"
}
trap cleanup EXIT

"$docker_cli" compose -p "$project" up --build -d --wait --wait-timeout 180
"$docker_cli" compose -p "$project" ps
(
  cd frontend
  npx playwright test \
    phase_a.spec.ts phase_b.spec.ts phase_c.spec.ts phase_d.spec.ts phase_e.spec.ts \
    --workers=1
)
