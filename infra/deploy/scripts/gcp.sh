#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

usage() {
    cat <<'EOM'
Usage: ./infra/deploy/scripts/gcp.sh [options]

Options:
  --frontend        Deploy frontend service
  --seo-site        Deploy seo-site service
  --admin-analytics Deploy admin analytics service
  --ingestion       Deploy ingestion service
  --enrichment      Deploy enrichment service
  --model-service   Deploy model service
  --base            Build and push shared base image
  --all             Deploy all services (frontend, seo-site, admin-analytics, ingestion, enrichment, model)
  -h, --help        Show this help message
EOM
}

DO_FRONTEND=false
DO_SEO_SITE=false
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
        --seo-site)
            DO_SEO_SITE=true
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
            DO_SEO_SITE=true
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

if ! $DO_FRONTEND && ! $DO_SEO_SITE && ! $DO_ADMIN_ANALYTICS && ! $DO_INGESTION && ! $DO_ENRICHMENT && ! $DO_MODEL && ! $DO_BASE; then
    usage
    exit 1
fi

preflight_args=()
if $DO_FRONTEND; then
    preflight_args+=("--frontend")
fi
if $DO_SEO_SITE; then
    preflight_args+=("--seo-site")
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
    if [ "${SKIP_PREFLIGHT:-0}" != "1" ]; then
        "${SCRIPT_DIR}/preflight.sh" "${preflight_args[@]}"
        export SKIP_PREFLIGHT=1
    fi
fi

DEPLOY_PARALLEL="${DEPLOY_PARALLEL:-}"
if [ -z "${DEPLOY_PARALLEL}" ]; then
    # Default to parallel deploys when we're not building locally (e.g., promote).
    if [ "${SKIP_BUILD:-0}" = "1" ]; then
        DEPLOY_PARALLEL="1"
    else
        DEPLOY_PARALLEL="0"
    fi
fi

run_parallel() {
    local pids=()
    local names=()
    local script name

    while [ $# -gt 0 ]; do
        name="$1"
        script="$2"
        shift 2
        echo "Starting ${name}..."
        # Run the deploy script directly so paths with spaces are handled safely.
        bash "${script}" &
        pids+=("$!")
        names+=("${name}")
    done

    local failed=0
    for i in "${!pids[@]}"; do
        local pid="${pids[$i]}"
        local n="${names[$i]}"
        if ! wait "${pid}"; then
            echo "Deploy failed: ${n}" >&2
            failed=1
        fi
    done
    return "${failed}"
}

if [ "${DEPLOY_PARALLEL}" = "1" ]; then
    args=()
    if $DO_BASE; then args+=("base" "${SCRIPT_DIR}/base.sh"); fi
    if $DO_MODEL; then args+=("model" "${SCRIPT_DIR}/model_service.sh"); fi
    if $DO_ENRICHMENT; then args+=("enrichment" "${SCRIPT_DIR}/enrichment.sh"); fi
    if $DO_INGESTION; then args+=("ingestion" "${SCRIPT_DIR}/ingestion.sh"); fi
    if $DO_FRONTEND; then args+=("frontend" "${SCRIPT_DIR}/frontend.sh"); fi
    if $DO_SEO_SITE; then args+=("seo-site" "${SCRIPT_DIR}/seo_site.sh"); fi
    if $DO_ADMIN_ANALYTICS; then args+=("admin" "${SCRIPT_DIR}/admin_analytics.sh"); fi

    run_parallel "${args[@]}"
else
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
    if $DO_SEO_SITE; then
        "${SCRIPT_DIR}/seo_site.sh"
    fi
    if $DO_ADMIN_ANALYTICS; then
        "${SCRIPT_DIR}/admin_analytics.sh"
    fi
fi
