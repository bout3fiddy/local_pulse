#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./infra/scripts/staging_suspend.sh [options]

Suspends staging by "stopping" Cloud Run services (scale to 0 instances and
remove public invoker bindings) WITHOUT destroying the staging load balancer or
static IP. This keeps staging DNS stable.

Options:
  --project <id>         GCP project id override (default: staging tfvars or gcloud config)
  --region <region>      Cloud Run region override (default: staging tfvars or gcloud config)
  --service-prefix <p>   Cloud Run service name prefix (default: from staging tfvars)
  --services <csv>       Limit to services: frontend,ingestion,enrichment,model,admin
  -h, --help             Show help

Notes:
- This script does not touch Terraform state.
- Next staging deploy/release will restore traffic and IAM bindings.
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"

PROJECT_ID="${PROJECT_ID:-}"
REGION="${REGION:-}"
SERVICE_PREFIX="${SERVICE_PREFIX:-}"
SERVICES_CSV=""

while [ $# -gt 0 ]; do
  case "$1" in
    --project)
      PROJECT_ID="$2"
      shift 2
      ;;
    --region)
      REGION="$2"
      shift 2
      ;;
    --service-prefix)
      SERVICE_PREFIX="$2"
      shift 2
      ;;
    --services)
      SERVICES_CSV="$2"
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

read_tfvar_string() {
  local file="$1"
  local key="$2"
  if [ ! -f "$file" ]; then
    return 0
  fi
  sed -nE "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*\"([^\"]*)\"[[:space:]]*$/\\1/p" "$file" | tail -n 1
}

TFVARS_FILE="${ROOT_DIR}/infra/environments/staging/terraform.tfvars"

if [ -z "${PROJECT_ID}" ]; then
  PROJECT_ID="$(read_tfvar_string "$TFVARS_FILE" "project_id")"
fi
if [ -z "${REGION}" ]; then
  REGION="$(read_tfvar_string "$TFVARS_FILE" "region")"
fi
if [ -z "${SERVICE_PREFIX}" ]; then
  SERVICE_PREFIX="$(read_tfvar_string "$TFVARS_FILE" "service_name_prefix")"
fi

if [ -z "${PROJECT_ID}" ]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [ -z "${REGION}" ]; then
  REGION="$(gcloud config get-value run/region 2>/dev/null || true)"
fi

if [ -z "${PROJECT_ID}" ] || [ "${PROJECT_ID}" = "(unset)" ]; then
  echo "Missing project id (pass --project or set gcloud project)." >&2
  exit 1
fi
if [ -z "${REGION}" ] || [ "${REGION}" = "(unset)" ]; then
  echo "Missing region (pass --region or set gcloud run/region)." >&2
  exit 1
fi

want_service() {
  local name="$1"
  if [ -z "${SERVICES_CSV}" ]; then
    return 0
  fi
  case ",${SERVICES_CSV}," in
    *",${name},"*) return 0 ;;
    *) return 1 ;;
  esac
}

service_exists() {
  local name="$1"
  gcloud run services describe "$name" --project "$PROJECT_ID" --region "$REGION" >/dev/null 2>&1
}

remove_public_invoker() {
  local name="$1"
  # Not all services are public; ignore failures.
  gcloud run services remove-iam-policy-binding "$name" \
    --project "$PROJECT_ID" \
    --region "$REGION" \
    --member "allUsers" \
    --role "roles/run.invoker" \
    --quiet >/dev/null 2>&1 || true
}

echo "Suspending staging services (project=${PROJECT_ID} region=${REGION} prefix=${SERVICE_PREFIX})"

declare -a targets=()
if want_service model; then targets+=("${SERVICE_PREFIX}model-service"); fi
if want_service enrichment; then targets+=("${SERVICE_PREFIX}enrichment-worker"); fi
if want_service ingestion; then targets+=("${SERVICE_PREFIX}ingestion-api"); fi
if want_service frontend; then targets+=("${SERVICE_PREFIX}frontend"); fi
if want_service admin; then targets+=("${SERVICE_PREFIX}admin-analytics"); fi

if [ ${#targets[@]} -eq 0 ]; then
  echo "No services selected; nothing to do."
  exit 0
fi

for svc in "${targets[@]}"; do
  if ! service_exists "$svc"; then
    echo "  - ${svc}: not found (skipping)"
    continue
  fi

  echo "  - ${svc}: setting min instances to 0"
  gcloud run services update "$svc" \
    --project "$PROJECT_ID" \
    --region "$REGION" \
    --min-instances 0 \
    --quiet >/dev/null

  # Remove public invoker for the public-facing services so they don't spin up.
  case "$svc" in
    "${SERVICE_PREFIX}frontend"|"${SERVICE_PREFIX}ingestion-api")
      echo "    ${svc}: removing public invoker (allUsers)"
      remove_public_invoker "$svc"
      ;;
  esac
done

echo "Staging services suspended."
