#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./infra/scripts/staging_release.sh [options]

Deploy staging against shared production Supabase credentials.

This command intentionally removes staging preview-secret pin files so staging
tracks prod DB secrets (version alias `prod`) while still deploying staging app revisions.

Options:
  --image-tag <tag>             Image tag for staging deploy (default: git short SHA)
  --secret-version-default <v>  Default secret version for deploy scripts (default: prod)
  --services <csv>              Limit deploy to these services: base,frontend,ingestion,enrichment,model,admin
  --base-ref <ref>              Base ref for change detection (default: origin/main or origin/master)
  --no-traffic                  Deploy with --no-traffic
  --promote-latest              Promote latest revision traffic after deploy
  --skip-terraform              Skip terraform apply
  --keep-preview-overrides      Keep staging secret_versions auto tfvars file
  -h, --help                    Show this help

Examples:
  ./infra/scripts/staging_release.sh
  ./infra/scripts/staging_release.sh --image-tag "$(git rev-parse --short HEAD)"
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
SUMMARY_DIR="${ROOT_DIR}/infra/generated/staging"
SUMMARY_FILE="${SUMMARY_DIR}/staging-release-latest.json"

IMAGE_TAG="$(git -C "${ROOT_DIR}" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)"
SECRET_VERSION_DEFAULT="${SECRET_VERSION_DEFAULT:-prod}"
SERVICES_CSV=""
BASE_REF=""
NO_TRAFFIC=0
PROMOTE_LATEST=0
SKIP_TERRAFORM=0
KEEP_PREVIEW_OVERRIDES=0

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
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1"
      usage
      exit 1
      ;;
  esac
done

if [ "${KEEP_PREVIEW_OVERRIDES}" = "0" ]; then
  rm -f "${ROOT_DIR}/infra/environments/staging/secret_versions.auto.tfvars.json"
fi

if [ -z "${SERVICES_CSV}" ]; then
  if [ -z "${BASE_REF}" ] && [ -f "${SUMMARY_FILE}" ]; then
    prev_tag="$(jq -r '.release.image_tag // empty' "${SUMMARY_FILE}" 2>/dev/null || true)"
    if [ -n "${prev_tag}" ] && git -C "${ROOT_DIR}" rev-parse -q --verify "${prev_tag}^{commit}" >/dev/null 2>&1; then
      BASE_REF="${prev_tag}"
    fi
  fi
  SERVICES_CSV="$("${ROOT_DIR}/infra/scripts/detect_changed_services.sh" ${BASE_REF:+--base-ref "${BASE_REF}"})"
fi
if [ -z "${SERVICES_CSV}" ]; then
  echo "No detected changes affecting deployable services; defaulting to ingestion only."
  SERVICES_CSV="ingestion"
fi

release_args=(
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

"${ROOT_DIR}/infra/scripts/release.sh" "${release_args[@]}"

mkdir -p "${SUMMARY_DIR}"
jq -n \
  --arg created_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --arg environment "staging" \
  --arg image_tag "${IMAGE_TAG}" \
  --arg services "${SERVICES_CSV}" \
  '{created_at: $created_at, environment: $environment, release: {image_tag: $image_tag, services: $services, build: "cloudbuild"}}' \
  > "${SUMMARY_FILE}"
