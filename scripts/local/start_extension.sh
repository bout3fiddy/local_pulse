#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN_DIR="${ROOT_DIR}/.agentic_runs"
LOG_STREAMER="${ROOT_DIR}/scripts/local/stream_pi_logs.py"
PYTHON_BIN="${PYTHON_BIN:-python3}"

export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-.venv}"

if [[ -f "${ROOT_DIR}/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

map_prod_var() {
  local base_key="$1"
  local prod_key="${base_key}_PROD"
  local prod_value="${!prod_key:-}"
  if [[ -n "$prod_value" ]]; then
    export "${base_key}=${prod_value}"
  fi
}

map_prod_var "SUPABASE_URL"
map_prod_var "SUPABASE_DATABASE_URL"
map_prod_var "SUPABASE_PUBLISHABLE_KEY"
map_prod_var "SUPABASE_STORAGE_BUCKET"
map_prod_var "SUPABASE_SECRET_KEY"

# Keep aliases/settings aligned for code paths that still read DATABASE_URL.
if [[ -n "${SUPABASE_DATABASE_URL:-}" ]]; then
  export DATABASE_URL="${SUPABASE_DATABASE_URL}"
fi

# Explicitly keep extension bridge mode production-safe.
export AUTH_BYPASS="${AUTH_BYPASS:-false}"
export LOCAL_MODE="${LOCAL_MODE:-false}"
export ALLOW_LOCAL_URLS="${ALLOW_LOCAL_URLS:-false}"

mkdir -p "$RUN_DIR"

STREAM_PID=""

cleanup() {
  if [[ -n "${STREAM_PID:-}" ]] && kill -0 "$STREAM_PID" 2>/dev/null; then
    kill "$STREAM_PID" 2>/dev/null || true
  fi
}

trap cleanup EXIT INT TERM

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

echo "▶ Streaming pi agent logs from ${RUN_DIR}"
"$PYTHON_BIN" "$LOG_STREAMER" --run-dir "$RUN_DIR" &
STREAM_PID="$!"

echo "▶ Starting agent service API on http://127.0.0.1:8003"

cd "$ROOT_DIR"
if [[ "${LP_AGENT_RUNTIME_BUILD:-1}" != "0" ]]; then
  if command -v bun >/dev/null 2>&1; then
    if [[ -f "${ROOT_DIR}/apps/agent/runtime/package.json" ]]; then
      echo "▶ Building agent runtime"
      (cd "${ROOT_DIR}/apps/agent/runtime" && bun run build)
    fi
  else
    echo "⚠️  Bun not found; skipping runtime build (ensure dist is up to date)."
  fi
fi

if [[ -d "${ROOT_DIR}/.venv" ]]; then
  if [[ -L "${ROOT_DIR}/.venv/bin/python3" && ! -e "${ROOT_DIR}/.venv/bin/python3" ]]; then
    echo "⚠️  Removing stale .venv (broken python symlink)"
    rm -rf "${ROOT_DIR}/.venv"
  elif [[ ! -x "${ROOT_DIR}/.venv/bin/python" ]]; then
    echo "⚠️  Removing stale .venv (missing python binary)"
    rm -rf "${ROOT_DIR}/.venv"
  fi
fi
uv run uvicorn apps.agent.main:app --reload --port 8003
