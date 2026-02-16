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
  local LB_NAME_PREFIX="${LB_NAME_PREFIX:-}"
  local SERVICES_CSV="${SERVICES_CSV:-}"
  local SUSPEND_LB_FORWARDING_RULES="${SUSPEND_LB_FORWARDING_RULES:-1}"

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
      --lb-name-prefix)
        LB_NAME_PREFIX="$2"
        shift 2
        ;;
      --services)
        SERVICES_CSV="$2"
        shift 2
        ;;
      --keep-lb-forwarding-rules)
        SUSPEND_LB_FORWARDING_RULES=0
        shift
        ;;
      --help)
        echo "Usage: suspend_staging_services [--project id] [--region region] [--service-prefix prefix] [--lb-name-prefix prefix] [--services csv] [--keep-lb-forwarding-rules]"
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
  if [ -z "${LB_NAME_PREFIX}" ]; then
    LB_NAME_PREFIX="$(read_tfvar_string "${TFVARS_FILE}" "lb_name_prefix")"
  fi
  if [ -z "${LB_NAME_PREFIX}" ]; then
    LB_NAME_PREFIX="lp-staging"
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

  local delete_forwarding_rule_if_exists
  delete_forwarding_rule_if_exists() {
    local name="$1"
    if ! gcloud compute forwarding-rules describe "$name" \
      --project "$PROJECT_ID" \
      --global >/dev/null 2>&1; then
      echo "  - ${name}: forwarding rule not found (skipping)"
      return 0
    fi

    echo "  - ${name}: deleting global forwarding rule"
    gcloud compute forwarding-rules delete "$name" \
      --project "$PROJECT_ID" \
      --global \
      --quiet >/dev/null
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
      "${SERVICE_PREFIX}frontend"|"${SERVICE_PREFIX}ingestion-api")
        echo "    ${svc}: removing public invoker (allUsers)"
        remove_public_invoker "$svc"
        ;;
    esac
  done

  if [ "${SUSPEND_LB_FORWARDING_RULES}" = "1" ]; then
    echo "Suspending staging load balancer forwarding rules (lb-prefix=${LB_NAME_PREFIX})"
    delete_forwarding_rule_if_exists "${LB_NAME_PREFIX}-http-fr"
    delete_forwarding_rule_if_exists "${LB_NAME_PREFIX}-https-fr"
  else
    echo "Keeping staging load balancer forwarding rules."
  fi

  echo "Staging services suspended."
}
