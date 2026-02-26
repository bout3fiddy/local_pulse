#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./platform/infra/scripts/detect_changed_services.sh [--base-ref <ref>]

Outputs a comma-separated list of services to build/deploy:
  base,frontend,enrichment,admin

Heuristics are conservative: shared/pipeline changes typically trigger multiple services.
EOF
}

BASE_REF=""
while [ $# -gt 0 ]; do
  case "$1" in
    --base-ref)
      BASE_REF="$2"
      shift 2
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
  elif git show-ref --verify --quiet refs/remotes/origin/master; then
    BASE_REF="origin/master"
  else
    BASE_REF="HEAD~1"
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
do_admin=0

while IFS= read -r f; do
  [ -n "${f}" ] || continue

  case "${f}" in
    platform/infra/deploy/dockerfiles/Dockerfile.base|platform/infra/deploy/scripts/base.sh)
      do_base=1
      ;;
  esac

  case "${f}" in
    platform/infra/deploy/dockerfiles/Dockerfile.frontend|platform/infra/deploy/dockerfiles/Dockerfile.ingestion|platform/infra/deploy/dockerfiles/Dockerfile.mcp|platform/infra/deploy/scripts/frontend.sh|platform/infra/deploy/scripts/ingestion.sh|platform/infra/deploy/scripts/mcp.sh|services/public-runtime/*|services/public-runtime/**|apps/frontend/*|apps/frontend/**|src/local_pulse/ingestion/*|src/local_pulse/ingestion/**|src/local_pulse/mcp/*|src/local_pulse/mcp/**)
      do_frontend=1
      ;;
  esac

  case "${f}" in
    libs/web/design-system/*|libs/web/design-system/**)
      do_frontend=1
      do_admin=1
      ;;
  esac

  case "${f}" in
    platform/infra/deploy/dockerfiles/Dockerfile.enrichment|platform/infra/deploy/scripts/enrichment.sh|services/enrichment-worker/*|services/enrichment-worker/**|apps/enrichment/*|apps/enrichment/**)
      do_enrichment=1
      ;;
  esac

  case "${f}" in
    src/local_pulse/shared/*|src/local_pulse/shared/**|src/local_pulse/pipeline/*|src/local_pulse/pipeline/**|src/local_pulse/integrations/*|src/local_pulse/integrations/**)
      do_frontend=1
      do_enrichment=1
      do_admin=1
      ;;
  esac

  case "${f}" in
    platform/infra/deploy/dockerfiles/Dockerfile.admin_analytics|platform/infra/deploy/scripts/admin_analytics.sh|services/admin-platform/*|services/admin-platform/**|apps/admin_platform/*|apps/admin_platform/**)
      do_admin=1
      ;;
  esac
done <<<"${changed_files}"

out=()
if [ "${do_base}" = "1" ]; then out+=(base); fi
if [ "${do_frontend}" = "1" ]; then out+=(frontend); fi
if [ "${do_enrichment}" = "1" ]; then out+=(enrichment); fi
if [ "${do_admin}" = "1" ]; then out+=(admin); fi

if [ ${#out[@]} -eq 0 ]; then
  echo ""
  exit 0
fi

(IFS=,; echo "${out[*]}")
