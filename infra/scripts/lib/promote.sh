#!/usr/bin/env bash
set -euo pipefail

run_promote() {
  local SCRIPT_DIR="${SCRIPT_DIR:-}"
  local ROOT_DIR="${ROOT_DIR:-}"
  if [ -z "${SCRIPT_DIR}" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  fi
  if [ -z "${ROOT_DIR}" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
  fi

  local SUMMARY_FILE="${ROOT_DIR}/infra/generated/staging/staging-release-latest.json"
  local FALLBACK_SUMMARY_FILE="${ROOT_DIR}/infra/generated/staging/preview-release-latest.json"
  local IMAGE_TAG="${IMAGE_TAG:-}"
  local PROD_PROJECT_ID="${PROD_PROJECT_ID:-}"
  local PROD_REGION="${PROD_REGION:-}"
  local STAGING_PROJECT_ID=""
  local STAGING_REGION=""
  local STAGING_SERVICE_PREFIX=""
  local STAGING_LB_NAME_PREFIX=""
  local KEEP_ARTIFACTS=0
  local SKIP_ARTIFACT_PRUNE=0
  local SERVICES_CSV=""

  while [ $# -gt 0 ]; do
    case "$1" in
      --summary-file)
        SUMMARY_FILE="$2"
        shift 2
        ;;
      --image-tag)
        IMAGE_TAG="$2"
        shift 2
        ;;
      --prod-project)
        PROD_PROJECT_ID="$2"
        shift 2
        ;;
      --prod-region)
        PROD_REGION="$2"
        shift 2
        ;;
      --keep-artifacts)
        KEEP_ARTIFACTS=1
        shift
        ;;
      --skip-artifact-prune)
        SKIP_ARTIFACT_PRUNE=1
        shift
        ;;
      -h|--help)
        echo "Usage: release.sh promote [options]"
        echo "  --summary-file <path>         Staging summary file (default: infra/generated/staging/staging-release-latest.json)"
        echo "  --image-tag <tag>             Production image tag override"
        echo "  --prod-project <id>           Production GCP project override"
        echo "  --prod-region <region>        Production GCP region override"
        echo "  --keep-artifacts              Keep staging summary artifacts"
        echo "  --skip-artifact-prune         Skip post-release Artifact Registry version pruning"
        return 0
        ;;
      *)
        echo "Unknown option: $1" >&2
        return 1
        ;;
    esac
  done

  local fallback_summary="${FALLBACK_SUMMARY_FILE}"
  local resolved_summary_file="${SUMMARY_FILE}"
  local summary_target_file="${SUMMARY_FILE}"

  if [ ! -f "${resolved_summary_file}" ] && [ -f "${fallback_summary}" ]; then
    summary_target_file="${fallback_summary}"
  fi

  require_command jq

  if [ ! -f "${summary_target_file}" ]; then
    summary_target_file=""
  fi

  if [ -z "${IMAGE_TAG}" ]; then
    if [ -n "${summary_target_file}" ]; then
      IMAGE_TAG="$(read_summary_value "${summary_target_file}" '.release.image_tag')"
    fi
  fi
  if [ -z "${IMAGE_TAG}" ]; then
    echo "Unable to resolve image tag. Pass --image-tag or a valid summary file."
    return 1
  fi

  if [ -n "${summary_target_file}" ]; then
    SERVICES_CSV="$(read_summary_value "${summary_target_file}" '.release.services')"
  else
    SERVICES_CSV=""
  fi

  if [ ! -f "${ROOT_DIR}/infra/environments/prod/terraform.tfvars" ]; then
    echo "Missing infra/environments/prod/terraform.tfvars. Promotion requires production Terraform apply."
    return 1
  fi

  if [ -z "${PROD_PROJECT_ID}" ]; then
    PROD_PROJECT_ID="$(read_tfvar_string "${ROOT_DIR}/infra/environments/prod/terraform.tfvars" "project_id")"
  fi
  if [ -z "${PROD_REGION}" ]; then
    PROD_REGION="$(read_tfvar_string "${ROOT_DIR}/infra/environments/prod/terraform.tfvars" "region")"
  fi
  if [ -z "${PROD_PROJECT_ID}" ]; then
    PROD_PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
  fi
  if [ -z "${PROD_REGION}" ]; then
    PROD_REGION="$(gcloud config get-value run/region 2>/dev/null || true)"
  fi

  STAGING_PROJECT_ID="$(read_tfvar_string "${ROOT_DIR}/infra/environments/staging/terraform.tfvars" "project_id")"
  STAGING_REGION="$(read_tfvar_string "${ROOT_DIR}/infra/environments/staging/terraform.tfvars" "region")"
  STAGING_SERVICE_PREFIX="$(read_tfvar_string "${ROOT_DIR}/infra/environments/staging/terraform.tfvars" "service_name_prefix")"
  STAGING_LB_NAME_PREFIX="$(read_tfvar_string "${ROOT_DIR}/infra/environments/staging/terraform.tfvars" "lb_name_prefix")"

  local release_args=(
    --environment prod
    --image-tag "${IMAGE_TAG}"
    --no-traffic
    --promote-latest
    --skip-build
    --skip-admin
  )
  if [ -n "${SERVICES_CSV}" ]; then
    release_args+=(--services "${SERVICES_CSV}")
  fi
  if [ "${SKIP_ARTIFACT_PRUNE}" = "1" ]; then
    release_args+=(--skip-artifact-prune)
  fi
  if [ -n "${PROD_PROJECT_ID}" ] && [ "${PROD_PROJECT_ID}" != "(unset)" ]; then
    release_args+=(--project "${PROD_PROJECT_ID}")
  fi
  if [ -n "${PROD_REGION}" ] && [ "${PROD_REGION}" != "(unset)" ]; then
    release_args+=(--region "${PROD_REGION}")
  fi

  run_release_core "${release_args[@]}"
  # release-core exports production env vars; clear ambient values and pass
  # explicit staging targets to prevent cross-environment suspension.
  local suspend_args=()
  if [ -n "${STAGING_PROJECT_ID}" ]; then suspend_args+=(--project "${STAGING_PROJECT_ID}"); fi
  if [ -n "${STAGING_REGION}" ]; then suspend_args+=(--region "${STAGING_REGION}"); fi
  if [ -n "${STAGING_SERVICE_PREFIX}" ]; then suspend_args+=(--service-prefix "${STAGING_SERVICE_PREFIX}"); fi
  if [ -n "${STAGING_LB_NAME_PREFIX}" ]; then suspend_args+=(--lb-name-prefix "${STAGING_LB_NAME_PREFIX}"); fi

  PROJECT_ID="" REGION="" SERVICE_PREFIX="" LB_NAME_PREFIX="" SERVICES_CSV="" \
    suspend_staging_services "${suspend_args[@]}"

  if [ "${KEEP_ARTIFACTS}" = "0" ]; then
    rm -f "${ROOT_DIR}/infra/environments/staging/secret_versions.auto.tfvars.json"
    rm -f "${ROOT_DIR}/infra/environments/staging/service_images.auto.tfvars.json"
    rm -f "${SUMMARY_FILE}"
    rm -f "${FALLBACK_SUMMARY_FILE}"
  fi

  echo ""
  echo "Promotion flow completed."
  echo "  Production image tag: ${IMAGE_TAG}"
  echo "  Staging services: suspended (LB forwarding rules removed, static IP kept)"
}
