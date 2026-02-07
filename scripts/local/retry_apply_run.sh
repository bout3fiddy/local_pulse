#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN_ID="${1:-}"

if [[ -z "${RUN_ID}" ]]; then
  echo "Usage: scripts/local/retry_apply_run.sh <run_id>"
  exit 2
fi

RUN_DIR="${ROOT_DIR}/.agentic_runs/${RUN_ID}"
PREPARED_BUNDLE_PATH="${RUN_DIR}/prepared_bundle.json"
RUN_META_PATH="${RUN_DIR}/run.json"

if [[ ! -f "${PREPARED_BUNDLE_PATH}" ]]; then
  echo "❌ Missing prepared bundle: ${PREPARED_BUNDLE_PATH}"
  exit 1
fi
if [[ ! -f "${RUN_META_PATH}" ]]; then
  echo "❌ Missing run metadata: ${RUN_META_PATH}"
  exit 1
fi

# This script relies on the same env that runs the agent service (DB + Supabase keys, etc).
export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-.venv}"

uv run python - "$RUN_ID" <<'PY'
import sys
import asyncio
import json
from pathlib import Path

from apps.agent.pipeline.prepared_bundle import apply_prepared_bundle
from apps.shared.database import DatabasePool, register_pgvector


async def run() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Missing run_id argument")
    run_id = sys.argv[1]

    root = Path.cwd()
    # Called from repo root via the bash wrapper.
    run_dir = root / ".agentic_runs" / run_id
    prepared_bundle_path = run_dir / "prepared_bundle.json"
    run_meta_path = run_dir / "run.json"

    prepared_bundle = json.loads(prepared_bundle_path.read_text(encoding="utf-8"))
    run_meta = json.loads(run_meta_path.read_text(encoding="utf-8"))
    owner_email = str(run_meta.get("owner_email") or "").strip().lower()
    if not owner_email:
        raise RuntimeError("run.json missing owner_email")

    db = DatabasePool(application_name="local_pulse_retry_apply")
    pool = await db.initialize()
    async with pool.acquire() as conn:
        await register_pgvector(conn)

    result = await apply_prepared_bundle(
        prepared_bundle=prepared_bundle,
        run_id=str(run_meta.get("run_id") or run_id),
        user_email=owner_email,
        publish=False,
        force_create=False,
        final_pulse_script=None,
        final_overrides=None,
        db_pool=pool,
    )
    print(json.dumps({
        "status": result.status,
        "poster_id": result.poster_id,
        "event_url": result.event_url,
        "existing_poster_id": result.existing_poster_id,
        "applied_at": result.applied_at,
        "errors": result.errors,
    }, indent=2, sort_keys=True))


asyncio.run(run())
PY
