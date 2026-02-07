#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN_DIR="${ROOT_DIR}/.agentic_runs"
LOG_STREAMER="${ROOT_DIR}/scripts/local/stream_pi_logs.py"
PYTHON_BIN="${PYTHON_BIN:-python3}"
MODEL_PORT="${MODEL_PORT:-8082}"
AGENT_PORT="${AGENT_PORT:-8003}"
MODEL_SERVICE_URL_LOCAL="${MODEL_SERVICE_URL_LOCAL:-http://127.0.0.1:${MODEL_PORT}}"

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
map_prod_var "SITE_URL"

# Prod bridge mode should be deterministic, even if the developer's `.env` is set up for local dev.
# Always point the agent at the production frontend API unless explicitly overridden via SITE_URL_PROD.
if [[ -n "${SITE_URL_PROD:-}" ]]; then
  export SITE_URL="${SITE_URL_PROD}"
else
  export SITE_URL="https://www.localpulse.nl"
fi

if [[ -n "${SUPABASE_DATABASE_URL:-}" ]]; then
  export DATABASE_URL="${SUPABASE_DATABASE_URL}"
fi

# Extension-prod bridge should never rely on local bypass shortcuts.
export AUTH_BYPASS="false"
export LOCAL_MODE="false"
export ALLOW_LOCAL_URLS="false"

# Keep model service local and private even while writing to prod DB.
export MODEL_SERVICE_URL="${MODEL_SERVICE_URL_LOCAL}"

require_env() {
  local key="$1"
  if [[ -z "${!key:-}" ]]; then
    echo "❌ Missing required env var: ${key}"
    exit 1
  fi
}

require_env "SUPABASE_URL"
require_env "SUPABASE_DATABASE_URL"
require_env "SUPABASE_PUBLISHABLE_KEY"
require_env "SUPABASE_STORAGE_BUCKET"
require_env "SUPABASE_SECRET_KEY"
require_env "SITE_URL"

mkdir -p "$RUN_DIR"

STREAM_PID=""
MODEL_PID=""

cleanup() {
  if [[ -n "${STREAM_PID:-}" ]] && kill -0 "$STREAM_PID" 2>/dev/null; then
    kill "$STREAM_PID" 2>/dev/null || true
  fi
  if [[ -n "${MODEL_PID:-}" ]] && kill -0 "$MODEL_PID" 2>/dev/null; then
    kill "$MODEL_PID" 2>/dev/null || true
  fi
}

trap cleanup EXIT INT TERM

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

echo "▶ Prod bridge mode"
echo "   SITE_URL=${SITE_URL}"
echo "   SUPABASE_URL=${SUPABASE_URL}"
echo "   MODEL_SERVICE_URL=${MODEL_SERVICE_URL}"
echo "   Agent API=http://127.0.0.1:${AGENT_PORT}"

echo "▶ Streaming pi agent logs from ${RUN_DIR}"
"$PYTHON_BIN" "$LOG_STREAMER" --run-dir "$RUN_DIR" &
STREAM_PID="$!"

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

echo "▶ Starting local model service on http://127.0.0.1:${MODEL_PORT}"
DYLD_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_LIBRARY_PATH:-}" \
  uv run python -m uvicorn apps.model_service.main:app \
  --reload --host 127.0.0.1 --port "${MODEL_PORT}" &
MODEL_PID="$!"

sleep 3
if ! kill -0 "$MODEL_PID" 2>/dev/null; then
  echo "❌ Model service failed to start"
  exit 1
fi

echo "▶ Starting agent service API on http://127.0.0.1:${AGENT_PORT}"
uv run uvicorn apps.agent.main:app --reload --host 127.0.0.1 --port "${AGENT_PORT}"
