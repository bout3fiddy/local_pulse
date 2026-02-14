#!/usr/bin/env bash
set -euo pipefail

run_staging_release() {
  local SCRIPT_DIR="${SCRIPT_DIR:-}"
  local ROOT_DIR="${ROOT_DIR:-}"
  if [ -z "${SCRIPT_DIR}" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  fi
  if [ -z "${ROOT_DIR}" ]; then
    ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
  fi

  local SUMMARY_DIR="${ROOT_DIR}/infra/generated/staging"
  local SUMMARY_FILE="${SUMMARY_DIR}/staging-release-latest.json"

  local IMAGE_TAG
  IMAGE_TAG="$(git -C "${ROOT_DIR}" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)"
  local SECRET_VERSION_DEFAULT="${SECRET_VERSION_DEFAULT:-prod}"
  local SERVICES_CSV=""
  local BASE_REF=""
  local NO_TRAFFIC=0
  local PROMOTE_LATEST=0
  local SKIP_TERRAFORM=0
  local KEEP_PREVIEW_OVERRIDES=0

  while [ $# -gt 0 ]; do
    case "$1" in
      --image-tag)
        IMAGE_TAG="$2"
        shift 2
        ;;
      --secret-version-default)
        SECRET_VERSION_DEFAULT="$2"
        shift 2
        ;;
      --services)
        SERVICES_CSV="$2"
        shift 2
        ;;
      --base-ref)
        BASE_REF="$2"
        shift 2
        ;;
      --no-traffic)
        NO_TRAFFIC=1
        shift
        ;;
      --promote-latest)
        PROMOTE_LATEST=1
        shift
        ;;
      --skip-terraform)
        SKIP_TERRAFORM=1
        shift
        ;;
      --keep-preview-overrides)
        KEEP_PREVIEW_OVERRIDES=1
        shift
        ;;
      -h|--help)
        echo "Usage: release.sh staging [options]"
        echo "  --image-tag <tag>             Image tag for staging deploy (default: git short SHA)"
        echo "  --secret-version-default <v>  Default secret version for deploy scripts (default: prod)"
        echo "  --services <csv>              Limit deploy to these services: base,frontend,astro,ingestion,enrichment,model,admin"
        echo "  --base-ref <ref>              Base ref for change detection (default: previous staging image tag, then origin/main)"
        echo "  --no-traffic                  Deploy with --no-traffic"
        echo "  --promote-latest              Promote latest revision traffic after deploy"
        echo "  --skip-terraform              Skip terraform apply"
        echo "  --keep-preview-overrides      Keep staging secret_versions auto tfvars file"
        return 0
        ;;
      *)
        echo "Unknown option: $1" >&2
        return 1
        ;;
    esac
  done

  require_command jq

  if [ "${KEEP_PREVIEW_OVERRIDES}" = "0" ]; then
    rm -f "${ROOT_DIR}/infra/environments/staging/secret_versions.auto.tfvars.json"
  fi

  if [ -z "${SERVICES_CSV}" ]; then
    if [ -z "${BASE_REF}" ] && [ -f "${SUMMARY_FILE}" ]; then
      local prev_tag
      prev_tag="$(jq -r '.release.image_tag // empty' "${SUMMARY_FILE}" 2>/dev/null || true)"
      if [ -n "${prev_tag}" ] && git -C "${ROOT_DIR}" rev-parse -q --verify "${prev_tag}^{commit}" >/dev/null 2>&1; then
        BASE_REF="${prev_tag}"
      fi
    fi
    if [ -n "${BASE_REF}" ]; then
      SERVICES_CSV="$("${ROOT_DIR}/infra/scripts/detect_changed_services.sh" --base-ref "${BASE_REF}")"
    else
      SERVICES_CSV="$("${ROOT_DIR}/infra/scripts/detect_changed_services.sh")"
    fi
  fi
  if [ -z "${SERVICES_CSV}" ]; then
    echo "No detected changes affecting deployable services; defaulting to ingestion only."
    SERVICES_CSV="ingestion"
  fi

  local release_args=(
    --environment staging
    --image-tag "${IMAGE_TAG}"
    --secret-version-default "${SECRET_VERSION_DEFAULT}"
    --services "${SERVICES_CSV}"
    --build-cloudbuild
  )
  if [ "${NO_TRAFFIC}" = "1" ]; then
    release_args+=(--no-traffic)
  fi
  if [ "${PROMOTE_LATEST}" = "1" ]; then
    release_args+=(--promote-latest)
  fi
  if [ "${SKIP_TERRAFORM}" = "1" ]; then
    release_args+=(--skip-terraform)
  fi

  run_release_core "${release_args[@]}"

  mkdir -p "${SUMMARY_DIR}"
  jq -n \
    --arg created_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    --arg environment "staging" \
    --arg image_tag "${IMAGE_TAG}" \
    --arg services "${SERVICES_CSV}" \
    '{created_at: $created_at, environment: $environment, release: {image_tag: $image_tag, services: $services, build: "cloudbuild"}}' \
    > "${SUMMARY_FILE}"
}
