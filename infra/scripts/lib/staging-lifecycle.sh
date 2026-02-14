#!/usr/bin/env bash
set -euo pipefail

suspend_staging_services() {
  local SCRIPT_DIR="${SCRIPT_DIR:-}"
  local ROOT_DIR="${ROOT_DIR:-}"
  if [ -z "${SCRIPT_DIR}" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  fi
  if [ -z "${ROOT_DIR}" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
  fi

  local PROJECT_ID="${PROJECT_ID:-}"
  local REGION="${REGION:-}"
  local SERVICE_PREFIX="${SERVICE_PREFIX:-}"
  local SERVICES_CSV="${SERVICES_CSV:-}"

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
      --help)
        echo "Usage: suspend_staging_services [--project id] [--region region] [--service-prefix prefix] [--services csv]"
        return 0
        ;;
      *)
        echo "Unknown option: $1" >&2
        return 1
        ;;
    esac
  done

  local TFVARS_FILE="${ROOT_DIR}/infra/environments/staging/terraform.tfvars"
  if [ -z "${PROJECT_ID}" ]; then
    PROJECT_ID="$(read_tfvar_string "${TFVARS_FILE}" "project_id")"
  fi
  if [ -z "${REGION}" ]; then
    REGION="$(read_tfvar_string "${TFVARS_FILE}" "region")"
  fi
  if [ -z "${SERVICE_PREFIX}" ]; then
    SERVICE_PREFIX="$(read_tfvar_string "${TFVARS_FILE}" "service_name_prefix")"
  fi

  if [ -z "${PROJECT_ID}" ]; then
    PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
  fi
  if [ -z "${REGION}" ]; then
    REGION="$(gcloud config get-value run/region 2>/dev/null || true)"
  fi

  if [ -z "${PROJECT_ID}" ] || [ "${PROJECT_ID}" = "(unset)" ]; then
    echo "Missing project id (pass --project or set gcloud project)." >&2
    return 1
  fi
  if [ -z "${REGION}" ] || [ "${REGION}" = "(unset)" ]; then
    echo "Missing region (pass --region or set gcloud run/region)." >&2
    return 1
  fi

  local want_service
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

  local service_exists
  service_exists() {
    local name="$1"
    gcloud run services describe "$name" --project "$PROJECT_ID" --region "$REGION" >/dev/null 2>&1
  }

  local remove_public_invoker
  remove_public_invoker() {
    local name="$1"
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
  if want_service astro; then targets+=("${SERVICE_PREFIX}astro-seo"); fi
  if want_service admin; then targets+=("${SERVICE_PREFIX}admin-analytics"); fi

  if [ ${#targets[@]} -eq 0 ]; then
    echo "No services selected; nothing to do."
    return 0
  fi

  local svc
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

    case "$svc" in
      "${SERVICE_PREFIX}frontend"|"${SERVICE_PREFIX}ingestion-api"|"${SERVICE_PREFIX}astro-seo")
        echo "    ${svc}: removing public invoker (allUsers)"
        remove_public_invoker "$svc"
        ;;
    esac
  done

  echo "Staging services suspended."
}
