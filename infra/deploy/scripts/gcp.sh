#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

usage() {
    cat <<'EOM'
Usage: ./infra/deploy/scripts/gcp.sh [options]

Options:
  --frontend        Deploy frontend service
  --admin-analytics Deploy admin analytics service
  --ingestion       Deploy ingestion service
  --enrichment      Deploy enrichment service
  --model-service   Deploy model service
  --base            Build and push shared base image
  --all             Deploy all services (frontend, admin-analytics, ingestion, enrichment, model)
  -h, --help        Show this help message
EOM
}

DO_FRONTEND=false
DO_ADMIN_ANALYTICS=false
DO_INGESTION=false
DO_ENRICHMENT=false
DO_MODEL=false
DO_BASE=false

while [ $# -gt 0 ]; do
    case "$1" in
        --frontend)
            DO_FRONTEND=true
            ;;
        --admin-analytics)
            DO_ADMIN_ANALYTICS=true
            ;;
        --ingestion)
            DO_INGESTION=true
            ;;
        --enrichment)
            DO_ENRICHMENT=true
            ;;
        --model-service)
            DO_MODEL=true
            ;;
        --base)
            DO_BASE=true
            ;;
        --all)
            DO_FRONTEND=true
            DO_ADMIN_ANALYTICS=true
            DO_INGESTION=true
            DO_ENRICHMENT=true
            DO_MODEL=true
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            usage
            exit 1
            ;;
    esac
    shift
done

if ! $DO_FRONTEND && ! $DO_ADMIN_ANALYTICS && ! $DO_INGESTION && ! $DO_ENRICHMENT && ! $DO_MODEL && ! $DO_BASE; then
    usage
    exit 1
fi

preflight_args=()
if $DO_FRONTEND; then
    preflight_args+=("--frontend")
fi
if $DO_ADMIN_ANALYTICS; then
    preflight_args+=("--admin-analytics")
fi
if $DO_INGESTION; then
    preflight_args+=("--ingestion")
fi
if $DO_ENRICHMENT; then
    preflight_args+=("--enrichment")
fi
if $DO_MODEL; then
    preflight_args+=("--model-service")
fi

if [ ${#preflight_args[@]} -gt 0 ]; then
    "${SCRIPT_DIR}/preflight.sh" "${preflight_args[@]}"
    export SKIP_PREFLIGHT=1
fi

if $DO_BASE; then
    "${SCRIPT_DIR}/base.sh"
fi

if $DO_MODEL; then
    "${SCRIPT_DIR}/model_service.sh"
fi

if $DO_ENRICHMENT; then
    "${SCRIPT_DIR}/enrichment.sh"
fi

if $DO_INGESTION; then
    "${SCRIPT_DIR}/ingestion.sh"
fi

if $DO_FRONTEND; then
    "${SCRIPT_DIR}/frontend.sh"
fi

if $DO_ADMIN_ANALYTICS; then
    "${SCRIPT_DIR}/admin_analytics.sh"
fi
