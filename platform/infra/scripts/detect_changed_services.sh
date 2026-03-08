#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./platform/infra/scripts/detect_changed_services.sh [--base-ref <ref>] [--railway-services]

Outputs a comma-separated list of release buckets by default:
  base,frontend,enrichment

With --railway-services, outputs the actual Railway services to deploy in canonical
rollout order:
  queue-worker,enrichment-worker,frontend

Heuristics are conservative: shared, migration, and pipeline changes typically
trigger multiple services.
EOF
}

BASE_REF=""
OUTPUT_MODE="buckets"
while [ $# -gt 0 ]; do
  case "$1" in
    --base-ref)
      BASE_REF="$2"
      shift 2
      ;;
    --railway-services)
      OUTPUT_MODE="railway-services"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage
      exit 1
      ;;
  esac
done

ROOT_DIR="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
cd "${ROOT_DIR}"

if [ -z "${BASE_REF}" ]; then
  if git show-ref --verify --quiet refs/remotes/origin/main; then
    BASE_REF="origin/main"
  else
    echo "Unable to resolve default base ref (origin/main not found)." >&2
    echo "Pass --base-ref <ref> explicitly." >&2
    exit 1
  fi
fi

MERGE_BASE="$(git merge-base "${BASE_REF}" HEAD 2>/dev/null || true)"
if [ -z "${MERGE_BASE}" ]; then
  MERGE_BASE="${BASE_REF}"
fi

changed_files="$(git diff --name-only "${MERGE_BASE}...HEAD" || true)"
if [ -z "${changed_files}" ]; then
  echo ""
  exit 0
fi

do_base=0
do_frontend=0
do_enrichment=0

while IFS= read -r f; do
  [ -n "${f}" ] || continue

  case "${f}" in
    platform/infra/deploy/dockerfiles/Dockerfile.base)
      do_base=1
      do_frontend=1
      do_enrichment=1
      ;;
  esac

  case "${f}" in
    railway.toml)
      do_frontend=1
      do_enrichment=1
      ;;
  esac

  case "${f}" in
    platform/database/postgres/migrations/*)
      do_frontend=1
      do_enrichment=1
      ;;
  esac

  case "${f}" in
    platform/infra/deploy/dockerfiles/Dockerfile.frontend|services/public-runtime/*|src/local_pulse/public_runtime/*|src/local_pulse/ingestion/*|src/local_pulse/mcp/*)
      do_frontend=1
      ;;
  esac

  case "${f}" in
    libs/web/design-system/*)
      do_frontend=1
      ;;
  esac

  case "${f}" in
    platform/infra/deploy/dockerfiles/Dockerfile.enrichment|services/enrichment-worker/*|src/local_pulse/enrichment_worker/*)
      do_enrichment=1
      ;;
  esac

  case "${f}" in
    src/local_pulse/shared/*|src/local_pulse/pipeline/*|src/local_pulse/integrations/*)
      do_frontend=1
      do_enrichment=1
      ;;
  esac
done <<<"${changed_files}"

out=()
if [ "${OUTPUT_MODE}" = "railway-services" ]; then
  if [ "${do_enrichment}" = "1" ]; then out+=(queue-worker); fi
  if [ "${do_enrichment}" = "1" ]; then out+=(enrichment-worker); fi
  if [ "${do_frontend}" = "1" ]; then out+=(frontend); fi
else
  if [ "${do_base}" = "1" ]; then out+=(base); fi
  if [ "${do_frontend}" = "1" ]; then out+=(frontend); fi
  if [ "${do_enrichment}" = "1" ]; then out+=(enrichment); fi
fi

if [ ${#out[@]} -eq 0 ]; then
  echo ""
  exit 0
fi

(IFS=,; echo "${out[*]}")
