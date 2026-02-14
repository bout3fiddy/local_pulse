#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./infra/scripts/detect_changed_services.sh [--base-ref <ref>]

Outputs a comma-separated list of services to build/deploy:
  base,frontend,seo,ingestion,enrichment,model,admin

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

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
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
do_seo=0
do_ingestion=0
do_enrichment=0
do_model=0
do_admin=0

while IFS= read -r f; do
  [ -n "${f}" ] || continue

  case "${f}" in
    infra/deploy/dockerfiles/Dockerfile.base|infra/deploy/scripts/base.sh)
      do_base=1
      ;;
  esac

  case "${f}" in
    infra/deploy/dockerfiles/Dockerfile.model_service|infra/deploy/scripts/model_service.sh|apps/model_service/*|apps/model_service/**|apps/shared/*|apps/shared/**)
      do_model=1
      ;;
  esac

  case "${f}" in
    infra/deploy/dockerfiles/Dockerfile.ingestion|infra/deploy/scripts/ingestion.sh|apps/ingestion/*|apps/ingestion/**|apps/shared/*|apps/shared/**|apps/pipeline/*|apps/pipeline/**|apps/integrations/*|apps/integrations/**)
      do_ingestion=1
      ;;
  esac

  case "${f}" in
    infra/deploy/dockerfiles/Dockerfile.enrichment|infra/deploy/scripts/enrichment.sh|apps/enrichment/*|apps/enrichment/**|apps/shared/*|apps/shared/**|apps/pipeline/*|apps/pipeline/**|apps/integrations/*|apps/integrations/**)
      do_enrichment=1
      ;;
  esac

  case "${f}" in
    infra/deploy/dockerfiles/Dockerfile.frontend|infra/deploy/scripts/frontend.sh|apps/frontend/*|apps/frontend/**|apps/shared/*|apps/shared/**|apps/pipeline/*|apps/pipeline/**|apps/integrations/*|apps/integrations/**)
      do_frontend=1
      ;;
  esac

  case "${f}" in
    infra/deploy/dockerfiles/Dockerfile.seo_site|infra/deploy/scripts/seo_site.sh|apps/seo_site/*|apps/seo_site/**|apps/frontend/src/lib/pulse-script/*|apps/frontend/src/lib/pulse-script/**|apps/frontend/src/types/*|apps/frontend/src/types/**|apps/frontend/src/utils/pricing.ts)
      do_seo=1
      ;;
  esac

  case "${f}" in
    infra/deploy/dockerfiles/Dockerfile.admin_analytics|infra/deploy/scripts/admin_analytics.sh|apps/admin_platform/*|apps/admin_platform/**)
      do_admin=1
      ;;
  esac
done <<<"${changed_files}"

out=()
if [ "${do_base}" = "1" ]; then out+=(base); fi
if [ "${do_frontend}" = "1" ]; then out+=(frontend); fi
if [ "${do_seo}" = "1" ]; then out+=(seo); fi
if [ "${do_ingestion}" = "1" ]; then out+=(ingestion); fi
if [ "${do_enrichment}" = "1" ]; then out+=(enrichment); fi
if [ "${do_model}" = "1" ]; then out+=(model); fi
if [ "${do_admin}" = "1" ]; then out+=(admin); fi

if [ ${#out[@]} -eq 0 ]; then
  echo ""
  exit 0
fi

(IFS=,; echo "${out[*]}")
