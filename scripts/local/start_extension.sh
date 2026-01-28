#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN_DIR="${ROOT_DIR}/.agentic_runs"
LOG_STREAMER="${ROOT_DIR}/scripts/local/stream_pi_logs.py"
PYTHON_BIN="${PYTHON_BIN:-python3}"

export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-.venv}"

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

echo "▶ Starting agentic gateway API on http://127.0.0.1:8003"

cd "$ROOT_DIR"
if [[ -d "${ROOT_DIR}/.venv" ]]; then
  if [[ -L "${ROOT_DIR}/.venv/bin/python3" && ! -e "${ROOT_DIR}/.venv/bin/python3" ]]; then
    echo "⚠️  Removing stale .venv (broken python symlink)"
    rm -rf "${ROOT_DIR}/.venv"
  elif [[ ! -x "${ROOT_DIR}/.venv/bin/python" ]]; then
    echo "⚠️  Removing stale .venv (missing python binary)"
    rm -rf "${ROOT_DIR}/.venv"
  fi
fi
uv run uvicorn apps.agentic_gateway.main:app --reload --port 8003
