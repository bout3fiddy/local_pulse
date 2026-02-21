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

  local PROJECT_ID=""
  local REGION=""
  local SERVICE_PREFIX=""
  local LB_NAME_PREFIX=""
  local SERVICES_CSV=""
  local SUSPEND_LB_FORWARDING_RULES=1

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
        echo "  --project <id>: target project override (defaults to staging terraform.tfvars)"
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
      return 3
    fi

    echo "  - ${name}: deleting global forwarding rule"
    if ! gcloud compute forwarding-rules delete "$name" \
      --project "$PROJECT_ID" \
      --global \
      --quiet >/dev/null; then
      echo "    ${name}: failed to delete forwarding rule (continuing)" >&2
      return 1
    fi
    return 0
  }

  echo "Suspending staging services (project=${PROJECT_ID} region=${REGION} prefix=${SERVICE_PREFIX})"
  if [ "${SUSPEND_LB_FORWARDING_RULES}" = "1" ]; then
    echo "  suspend_mode: full-suspend (scale down services + remove LB forwarding rules)"
  else
    echo "  suspend_mode: scale-down-only (keep LB forwarding rules)"
  fi

  declare -a targets=()
  declare -a updated_services=()
  declare -a skipped_services=()
  declare -a failed_services=()
  declare -a lb_deleted=()
  declare -a lb_missing=()
  declare -a lb_failed=()
  if want_service model; then targets+=("${SERVICE_PREFIX}model-service"); fi
  if want_service enrichment; then targets+=("${SERVICE_PREFIX}enrichment-worker"); fi
  if want_service ingestion; then targets+=("${SERVICE_PREFIX}ingestion-api"); fi
  if want_service mcp; then targets+=("${SERVICE_PREFIX}mcp-service"); fi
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
      skipped_services+=("${svc}")
      continue
    fi

    echo "  - ${svc}: setting min instances to 0"
    if ! gcloud run services update "$svc" \
      --project "$PROJECT_ID" \
      --region "$REGION" \
      --min-instances 0 \
      --quiet >/dev/null; then
      echo "    ${svc}: failed to update min instances (continuing)" >&2
      failed_services+=("${svc}")
      continue
    fi
    updated_services+=("${svc}")

    case "$svc" in
      "${SERVICE_PREFIX}frontend"|"${SERVICE_PREFIX}ingestion-api"|"${SERVICE_PREFIX}mcp-service")
        echo "    ${svc}: removing public invoker (allUsers)"
        remove_public_invoker "$svc"
        ;;
    esac
  done

  if [ "${SUSPEND_LB_FORWARDING_RULES}" = "1" ]; then
    echo "Suspending staging load balancer forwarding rules (lb-prefix=${LB_NAME_PREFIX})"
    if delete_forwarding_rule_if_exists "${LB_NAME_PREFIX}-http-fr"; then
      lb_deleted+=("${LB_NAME_PREFIX}-http-fr")
    else
      case "$?" in
        3) lb_missing+=("${LB_NAME_PREFIX}-http-fr") ;;
        *) lb_failed+=("${LB_NAME_PREFIX}-http-fr") ;;
      esac
    fi

    if delete_forwarding_rule_if_exists "${LB_NAME_PREFIX}-https-fr"; then
      lb_deleted+=("${LB_NAME_PREFIX}-https-fr")
    else
      case "$?" in
        3) lb_missing+=("${LB_NAME_PREFIX}-https-fr") ;;
        *) lb_failed+=("${LB_NAME_PREFIX}-https-fr") ;;
      esac
    fi
  else
    echo "Keeping staging load balancer forwarding rules."
  fi

  echo ""
  echo "Staging suspend summary:"
  echo "  services updated (min=0): ${#updated_services[@]}"
  echo "  services skipped (missing): ${#skipped_services[@]}"
  echo "  services failed update: ${#failed_services[@]}"
  if [ "${SUSPEND_LB_FORWARDING_RULES}" = "1" ]; then
    echo "  forwarding rules deleted: ${#lb_deleted[@]}"
    echo "  forwarding rules missing: ${#lb_missing[@]}"
    echo "  forwarding rules failed delete: ${#lb_failed[@]}"
  else
    echo "  forwarding rules: kept"
  fi

  if [ "${#failed_services[@]}" -gt 0 ]; then
    echo "Staging suspend completed with service update failures." >&2
    return 1
  fi
  if [ "${#lb_failed[@]}" -gt 0 ]; then
    echo "Staging suspend completed with forwarding-rule delete warnings." >&2
  fi
  echo "Staging services suspended."
}
