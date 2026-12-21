#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
docker_cli="${DOCKER_CLI:-docker}"
project="${DRIFTLENS_VERIFY_PROJECT:-driftlens_verify_$(date +%s)_$$}"
volume="${project}_duckdb_data"
fixture_stage=""
storage_state=""
created_fixtures=()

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
  if [ "${#created_fixtures[@]}" -gt 0 ]; then
    rm -f -- "${created_fixtures[@]}"
  fi
  if [ -n "$fixture_stage" ]; then
    rm -rf -- "$fixture_stage"
  fi
  if [ -n "$storage_state" ]; then
    rm -f -- "$storage_state"
  fi
  exit "$status"
}
trap cleanup EXIT

"$docker_cli" compose -p "$project" build
export DRIFTLENS_OWNER_USERNAME="phase_d_browser_owner"
export PLAYWRIGHT_OWNER_PASSWORD="$(openssl rand -hex 24)"
mkdir -p frontend/test-results
storage_state="$(mktemp "$PWD/frontend/test-results/owner-session.XXXXXXXX")"
export PLAYWRIGHT_STORAGE_STATE="$storage_state"
export DRIFTLENS_OWNER_PASSWORD_HASH="$(
  "$docker_cli" run --rm --entrypoint python "${project}-backend:latest" \
    -c 'import sys; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(sys.argv[1]))' \
    "$PLAYWRIGHT_OWNER_PASSWORD"
)"
"$docker_cli" compose -p "$project" up --no-build -d --wait --wait-timeout 180
"$docker_cli" compose -p "$project" ps
for service in backend frontend; do
  container_id="$("$docker_cli" compose -p "$project" ps -q "$service")"
  hardening="$("$docker_cli" inspect --format '{{.HostConfig.ReadonlyRootfs}} {{.HostConfig.Memory}} {{.HostConfig.NanoCpus}} {{.HostConfig.PidsLimit}} {{.HostConfig.Privileged}}' "$container_id")"
  echo "$service runtime: $hardening"
  case "$service:$hardening" in
    backend:"true 1610612736 2000000000 256 false"|frontend:"true 536870912 1000000000 128 false") ;;
    *) echo "Unexpected $service runtime limits" >&2; exit 1 ;;
  esac
  test "$("$docker_cli" compose -p "$project" exec -T "$service" id -u)" != "0"
done
# The image generates synthetic CSVs during its build. Playwright also reads
# those CSVs from the host checkout, where ignored data/ files do not exist in CI.
fixture_stage="$(mktemp -d)"
"$docker_cli" compose -p "$project" cp backend:/app/demo-data/. "$fixture_stage/"
for source in "$fixture_stage"/reference/*.csv "$fixture_stage"/current/*.csv; do
  [ -f "$source" ] || continue
  destination="data/${source#"$fixture_stage"/}"
  if [ ! -e "$destination" ]; then
    mkdir -p "$(dirname "$destination")"
    cp -- "$source" "$destination"
    created_fixtures+=("$destination")
  fi
done
(
  cd frontend
  npx playwright test \
    phase_a.spec.ts phase_b.spec.ts phase_c.spec.ts phase_d.spec.ts phase_e.spec.ts auth.spec.ts \
    --workers=1
)
python3 scripts/verify_d2_stack.py "$project"
