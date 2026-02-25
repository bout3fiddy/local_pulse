#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID_FROM_ENV="${PROJECT_ID:-}"
REGION_FROM_ENV="${REGION:-}"
source "${SCRIPT_DIR}/config.sh"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
BLUE='\033[0;34m'
NC='\033[0m'

require_command() {
    local cmd="$1"
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo -e "${RED}❌ Missing required command: $cmd${NC}"
        exit 1
    fi
}

get_gcloud_config_value() {
    local key="$1"
    local value
    value="$(gcloud config get-value "$key" 2>/dev/null | tr -d '\r')"
    if [ "$value" = "(unset)" ] || [ "$value" = "unset" ]; then
        value=""
    fi
    echo "$value"
}

check_gcloud_auth() {
    if ! gcloud auth list --filter="status:ACTIVE" --format="value(account)" | grep -q .; then
        echo -e "${RED}❌ No active gcloud auth detected. Run: gcloud auth login${NC}"
        exit 1
    fi
}

ensure_beta_logging_tail() {
    if ! gcloud beta logging tail --help >/dev/null 2>&1; then
        echo -e "${RED}❌ gcloud beta logging tail not available.${NC}"
        echo "   Try: gcloud components install beta"
        exit 1
    fi
}

normalize_payload() {
    local raw="$1"
    if [[ "$raw" != *$'\t'* ]]; then
        echo "$raw"
        return
    fi
    local IFS=$'\t'
    read -r -a parts <<< "$raw"
    for part in "${parts[@]}"; do
        if [ -n "$part" ]; then
            echo "$part"
            return
        fi
    done
    echo ""
}

prefix_logs() {
    local prefix="$1"
    local color="$2"
    local raw
    while IFS= read -r raw; do
        local line
        line="$(normalize_payload "$raw")"
        if [ -z "$line" ]; then
            continue
        fi
        printf "%b[%s]%b %s\n" "$color" "$prefix" "$NC" "$line"
    done
}

service_exists() {
    local service="$1"
    gcloud run services describe "$service" \
        --project "$PROJECT_ID" \
        --region "$REGION" >/dev/null 2>&1
}

stream_service_logs() {
    local service="$1"
    local prefix="$2"
    local color="$3"
    local filter

    if ! service_exists "$service"; then
        echo -e "${YELLOW}⚠️  Cloud Run service not found: ${service}${NC}"
        return
    fi

    filter="resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${service}\" AND resource.labels.location=\"${REGION}\""
    (gcloud beta logging tail "$filter" \
        --project "$PROJECT_ID" \
        --format="value(textPayload,jsonPayload.message)" \
        2>&1 | prefix_logs "$prefix" "$color") &
    SERVICE_PIDS+=("$!")
}

resolve_project_and_region() {
    if [ -z "$PROJECT_ID_FROM_ENV" ]; then
        local cfg_project
        cfg_project="$(get_gcloud_config_value project)"
        if [ -n "$cfg_project" ]; then
            PROJECT_ID="$cfg_project"
        fi
    fi

    if [ -z "$REGION_FROM_ENV" ]; then
        local cfg_region
        cfg_region="$(get_gcloud_config_value run/region)"
        if [ -z "$cfg_region" ]; then
            cfg_region="$(get_gcloud_config_value compute/region)"
        fi
        if [ -n "$cfg_region" ]; then
            REGION="$cfg_region"
        fi
    fi
}

cleanup() {
    if [ ${#SERVICE_PIDS[@]} -gt 0 ]; then
        for pid in "${SERVICE_PIDS[@]}"; do
            kill "$pid" 2>/dev/null || true
        done
    fi
    wait >/dev/null 2>&1 || true
    echo -e "${GREEN}✅ Log streaming stopped${NC}"
}

require_command gcloud
check_gcloud_auth
ensure_beta_logging_tail
resolve_project_and_region

if [ -z "$PROJECT_ID" ]; then
    echo -e "${RED}❌ PROJECT_ID not set. Set PROJECT_ID or run: gcloud config set project <id>${NC}"
    exit 1
fi

if [ -z "$REGION" ]; then
    echo -e "${RED}❌ REGION not set. Set REGION or run: gcloud config set run/region <region>${NC}"
    exit 1
fi

SERVICE_PIDS=()
trap cleanup EXIT INT TERM

echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  LOCAL PULSE - Cloud Run Log Stream${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
echo -e "${BLUE}Project:${NC} ${PROJECT_ID}"
echo -e "${BLUE}Region:${NC}  ${REGION}"
echo ""
echo -e "${CYAN}📋 Streaming Cloud Run logs...${NC}"

SERVICES=(
    "${FRONTEND_SERVICE}|FRONT|${MAGENTA}"
    "${INGESTION_SERVICE}|INGEST|${GREEN}"
    "${ENRICHMENT_SERVICE}|ENRICH|${YELLOW}"
    "${MCP_SERVICE}|MCP|${CYAN}"
)

declare -A streamed_services=()
for entry in "${SERVICES[@]}"; do
    IFS='|' read -r service prefix color <<< "$entry"
    if [ -n "${streamed_services[$service]:-}" ]; then
        continue
    fi
    streamed_services["$service"]=1
    stream_service_logs "$service" "$prefix" "$color"
done

if [ ${#SERVICE_PIDS[@]} -eq 0 ]; then
    echo -e "${RED}❌ No Cloud Run services found to stream.${NC}"
    exit 1
fi

echo ""
echo "  Press Ctrl+C to stop streaming"
echo ""

wait
