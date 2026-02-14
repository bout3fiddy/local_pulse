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
  local RUN_PROD_RELEASE=1
  local SKIP_PROD_TERRAFORM=0
  local SUSPEND_STAGING=1
  local KEEP_ARTIFACTS=0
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
      --skip-prod-terraform)
        SKIP_PROD_TERRAFORM=1
        shift
        ;;
      --skip-prod-release)
        RUN_PROD_RELEASE=0
        shift
        ;;
      --keep-staging-running)
        SUSPEND_STAGING=0
        shift
        ;;
      --keep-artifacts)
        KEEP_ARTIFACTS=1
        shift
        ;;
      -h|--help)
        echo "Usage: release.sh promote [options]"
        echo "  --summary-file <path>         Staging summary file (default: infra/generated/staging/staging-release-latest.json)"
        echo "  --image-tag <tag>             Production image tag override"
        echo "  --prod-project <id>           Production GCP project override"
        echo "  --prod-region <region>        Production GCP region override"
        echo "  --skip-prod-terraform         Skip production terraform apply"
        echo "  --skip-prod-release           Skip production release"
        echo "  --keep-staging-running        Keep staging running after promotion"
        echo "  --keep-artifacts              Keep staging summary artifacts"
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

  if [ "${RUN_PROD_RELEASE}" = "1" ]; then
    if [ "${SKIP_PROD_TERRAFORM}" != "1" ] && [ ! -f "${ROOT_DIR}/infra/environments/prod/terraform.tfvars" ]; then
      echo "Note: infra/environments/prod/terraform.tfvars not found; skipping prod terraform apply."
      SKIP_PROD_TERRAFORM=1
    fi

    if [ -z "${PROD_PROJECT_ID}" ]; then
      PROD_PROJECT_ID="$(read_tfvar_string "${ROOT_DIR}/infra/environments/staging/terraform.tfvars" "project_id")"
    fi
    if [ -z "${PROD_REGION}" ]; then
      PROD_REGION="$(read_tfvar_string "${ROOT_DIR}/infra/environments/staging/terraform.tfvars" "region")"
    fi
    if [ -z "${PROD_PROJECT_ID}" ]; then
      PROD_PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
    fi
    if [ -z "${PROD_REGION}" ]; then
      PROD_REGION="$(gcloud config get-value run/region 2>/dev/null || true)"
    fi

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
    if [ -n "${PROD_PROJECT_ID}" ] && [ "${PROD_PROJECT_ID}" != "(unset)" ]; then
      release_args+=(--project "${PROD_PROJECT_ID}")
    fi
    if [ -n "${PROD_REGION}" ] && [ "${PROD_REGION}" != "(unset)" ]; then
      release_args+=(--region "${PROD_REGION}")
    fi
    if [ "${SKIP_PROD_TERRAFORM}" = "1" ]; then
      release_args+=(--skip-terraform)
    fi

    run_release_core "${release_args[@]}"
  fi

  if [ "${SUSPEND_STAGING}" = "1" ]; then
    suspend_staging_services
  else
    echo "Keeping staging services running."
  fi

  if [ "${KEEP_ARTIFACTS}" = "0" ]; then
    rm -f "${ROOT_DIR}/infra/environments/staging/secret_versions.auto.tfvars.json"
    rm -f "${ROOT_DIR}/infra/environments/staging/service_images.auto.tfvars.json"
    rm -f "${SUMMARY_FILE}"
    rm -f "${FALLBACK_SUMMARY_FILE}"
  fi

  echo ""
  echo "Promotion flow completed."
  echo "  Production image tag: ${IMAGE_TAG}"
  if [ "${SUSPEND_STAGING}" = "1" ]; then
    echo "  Staging services: suspended (LB/static IP kept)"
  else
    echo "  Staging services: kept running"
  fi
}
