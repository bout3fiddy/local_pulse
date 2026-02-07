#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./infra/scripts/promote_preview_release.sh [options]

Promote a staged release to production, then tear down staging.

Defaults:
- runs production release using image tag from staging summary file,
- runs prod smoke checks,
- skips production Terraform apply when prod tfvars are not configured,
- skips admin analytics deploy by default,
- destroys Terraform-managed staging infra,
- deletes the Supabase preview branch used by staging (when branch metadata exists),
- removes generated staging artifacts.

Options:
  --summary-file <path>         Staging summary file (default: infra/generated/staging/preview-release-latest.json)
  --image-tag <tag>             Production image tag override
  --prod-project <id>           Production GCP project id override (defaults to staging tfvars or gcloud config)
  --prod-region <region>        Production GCP region override (defaults to staging tfvars or gcloud config)
  --skip-prod-terraform         Skip terraform apply for production release
  --include-admin               Deploy admin analytics in production release
  --supabase-project-ref <ref>  Supabase project ref override
  --branch-id <id>              Supabase preview branch id override
  --branch-name <name>          Supabase preview branch name override
  --skip-prod-release           Skip production release
  --skip-staging-destroy        Keep staging infra running
  --keep-supabase-branch        Do not delete Supabase preview branch
  --keep-artifacts              Keep staging auto tfvars/summary files
  --no-smoke                    Disable smoke checks for production release
  -h, --help                    Show this help

Notes:
- Production release uses:
  ./infra/scripts/release.sh --environment prod --no-traffic --promote-latest
- Staging destroy uses:
  ./infra/scripts/tf.sh staging destroy -auto-approve -var=cloud_run_deletion_protection=false
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"

SUMMARY_FILE="${ROOT_DIR}/infra/generated/staging/preview-release-latest.json"
FALLBACK_SUMMARY_FILE="${ROOT_DIR}/infra/generated/staging/staging-release-latest.json"
IMAGE_TAG="${IMAGE_TAG:-}"
PROD_PROJECT_ID="${PROD_PROJECT_ID:-}"
PROD_REGION="${PROD_REGION:-}"
SUPABASE_PROJECT_REF="${SUPABASE_PROJECT_REF:-}"
BRANCH_ID="${BRANCH_ID:-}"
BRANCH_NAME="${BRANCH_NAME:-}"

RUN_PROD_RELEASE=1
SKIP_PROD_TERRAFORM=0
SKIP_ADMIN=1
DESTROY_STAGING=1
DELETE_SUPABASE_BRANCH=1
RUN_SMOKE=1
KEEP_ARTIFACTS=0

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
    --include-admin)
      SKIP_ADMIN=0
      shift
      ;;
    --supabase-project-ref)
      SUPABASE_PROJECT_REF="$2"
      shift 2
      ;;
    --branch-id)
      BRANCH_ID="$2"
      shift 2
      ;;
    --branch-name)
      BRANCH_NAME="$2"
      shift 2
      ;;
    --skip-prod-release)
      RUN_PROD_RELEASE=0
      shift
      ;;
    --skip-staging-destroy)
      DESTROY_STAGING=0
      shift
      ;;
    --keep-supabase-branch)
      DELETE_SUPABASE_BRANCH=0
      shift
      ;;
    --keep-artifacts)
      KEEP_ARTIFACTS=1
      shift
      ;;
    --no-smoke)
      RUN_SMOKE=0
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

fail() {
  echo "Error: $*" >&2
  exit 1
}

require_command() {
  local cmd="$1"
  command -v "$cmd" >/dev/null 2>&1 || fail "Missing required command: ${cmd}"
}

summary_value() {
  local jq_expr="$1"
  if [ -f "${SUMMARY_FILE}" ]; then
    jq -r "${jq_expr} // empty" "${SUMMARY_FILE}"
    return 0
  fi
  if [ -f "${FALLBACK_SUMMARY_FILE}" ]; then
    jq -r "${jq_expr} // empty" "${FALLBACK_SUMMARY_FILE}"
    return 0
  fi
  return 0
}

require_command jq

if [ -z "${IMAGE_TAG}" ]; then
  IMAGE_TAG="$(summary_value '.release.image_tag')"
fi
if [ -z "${IMAGE_TAG}" ]; then
  fail "Unable to resolve image tag. Pass --image-tag (no staging summary file found)."
fi
[ -n "${IMAGE_TAG}" ] || fail "Unable to resolve image tag. Pass --image-tag."

SERVICES_CSV="$(summary_value '.release.services')"

if [ -z "${SUPABASE_PROJECT_REF}" ]; then
  SUPABASE_PROJECT_REF="$(summary_value '.branch.supabase_project_ref')"
fi
if [ -z "${BRANCH_ID}" ]; then
  BRANCH_ID="$(summary_value '.branch.id')"
fi
if [ -z "${BRANCH_NAME}" ]; then
  BRANCH_NAME="$(summary_value '.branch.name')"
fi

if [ "${RUN_PROD_RELEASE}" = "1" ]; then
  echo "Promoting image tag ${IMAGE_TAG} to production..."

  # Promote scripts should work even when prod Terraform backend/tfvars are not configured.
  # If prod tfvars are missing, default to skipping Terraform apply for production.
  if [ "${SKIP_PROD_TERRAFORM}" != "1" ] && [ ! -f "${ROOT_DIR}/infra/environments/prod/terraform.tfvars" ]; then
    echo "Note: infra/environments/prod/terraform.tfvars not found; skipping prod terraform apply."
    SKIP_PROD_TERRAFORM=1
  fi

  # Default project/region from staging tfvars (same-project staging), then gcloud config.
  read_tfvar_string() {
    local file="$1"
    local key="$2"
    if [ ! -f "$file" ]; then
      return 0
    fi
    sed -nE "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*\"([^\"]*)\"[[:space:]]*$/\\1/p" "$file" | tail -n 1
  }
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

  release_args=(
    --environment prod
    --image-tag "${IMAGE_TAG}"
    --no-traffic
    --promote-latest
    --skip-build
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
  if [ "${SKIP_ADMIN}" = "1" ]; then
    release_args+=(--skip-admin)
  fi
  if [ "${RUN_SMOKE}" = "1" ]; then
    release_args+=(--smoke)
  else
    release_args+=(--no-smoke)
  fi
  "${ROOT_DIR}/infra/scripts/release.sh" "${release_args[@]}"
else
  echo "Skipping production release."
fi

if [ "${DESTROY_STAGING}" = "1" ]; then
  if [ ! -f "${ROOT_DIR}/infra/environments/staging/backend.hcl" ]; then
    fail "Missing infra/environments/staging/backend.hcl. Cannot destroy staging Terraform state."
  fi
  echo "Destroying staging Terraform resources..."
  "${ROOT_DIR}/infra/scripts/tf.sh" staging init
  "${ROOT_DIR}/infra/scripts/tf.sh" staging destroy -auto-approve -var="cloud_run_deletion_protection=false"
else
  echo "Skipping staging destroy."
fi

if [ "${DELETE_SUPABASE_BRANCH}" = "1" ]; then
  if [ -z "${SUPABASE_PROJECT_REF}" ]; then
    echo "Skipping Supabase branch delete (missing project ref)."
  elif [ -n "${BRANCH_ID}" ]; then
    require_command supabase
    echo "Deleting Supabase preview branch by id ${BRANCH_ID}..."
    supabase branches delete "${BRANCH_ID}" --project-ref "${SUPABASE_PROJECT_REF}" --yes >/dev/null
  elif [ -n "${BRANCH_NAME}" ]; then
    require_command supabase
    echo "Deleting Supabase preview branch by name ${BRANCH_NAME}..."
    supabase branches delete "${BRANCH_NAME}" --project-ref "${SUPABASE_PROJECT_REF}" --yes >/dev/null
  else
    echo "Skipping Supabase branch delete (missing branch id/name)."
  fi
else
  echo "Keeping Supabase preview branch."
fi

if [ "${KEEP_ARTIFACTS}" = "0" ]; then
  rm -f "${ROOT_DIR}/infra/environments/staging/secret_versions.auto.tfvars.json"
  rm -f "${ROOT_DIR}/infra/environments/staging/service_images.auto.tfvars.json"
  rm -f "${SUMMARY_FILE}"
fi

echo ""
echo "Promotion flow completed."
echo "  Production image tag: ${IMAGE_TAG}"
if [ "${DESTROY_STAGING}" = "1" ]; then
  echo "  Staging infra: destroyed"
else
  echo "  Staging infra: kept"
fi
if [ "${DELETE_SUPABASE_BRANCH}" = "1" ]; then
  echo "  Supabase preview branch: deleted (if branch info was available)"
else
  echo "  Supabase preview branch: kept"
fi
