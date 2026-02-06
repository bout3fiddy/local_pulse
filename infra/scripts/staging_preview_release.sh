#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./infra/scripts/staging_preview_release.sh [options]

Creates/uses a Supabase preview branch for staging, pushes DB migrations,
pins staging Cloud Run secret versions, applies Terraform, and deploys staging.

Options:
  --branch-name <name>            Supabase preview branch name (default: staging-<timestamp>)
  --supabase-project-ref <ref>    Supabase project ref (default: linked project)
  --image-tag <tag>               Image tag for staging deploy (default: current git short SHA)
  --with-data                     Create preview branch with production data clone
  --skip-db-push                  Skip `supabase db push` for preview branch
  --skip-terraform                Skip Terraform apply steps
  --skip-release                  Skip staging service deployment
  --smoke                         Run release smoke checks (default: disabled)
  -h, --help                      Show this help

Notes:
- This script never prints secret values.
- It writes secret version overrides to:
  infra/environments/staging/secret_versions.auto.tfvars.json
- It writes service image/bootstrap overrides to:
  infra/environments/staging/service_images.auto.tfvars.json
- It writes a safe summary artifact to:
  infra/generated/staging/preview-release-latest.json
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
ENVIRONMENT="staging"
TFVARS_FILE="${ROOT_DIR}/infra/environments/${ENVIRONMENT}/terraform.tfvars"
BACKEND_FILE="${ROOT_DIR}/infra/environments/${ENVIRONMENT}/backend.hcl"
BACKEND_EXAMPLE_FILE="${ROOT_DIR}/infra/environments/${ENVIRONMENT}/backend.hcl.example"
AUTO_TFVARS_FILE="${ROOT_DIR}/infra/environments/${ENVIRONMENT}/secret_versions.auto.tfvars.json"
SERVICE_IMAGES_AUTO_TFVARS_FILE="${ROOT_DIR}/infra/environments/${ENVIRONMENT}/service_images.auto.tfvars.json"
SUMMARY_DIR="${ROOT_DIR}/infra/generated/${ENVIRONMENT}"
SUMMARY_FILE="${SUMMARY_DIR}/preview-release-latest.json"

BRANCH_NAME=""
SUPABASE_PROJECT_REF=""
IMAGE_TAG="$(git -C "${ROOT_DIR}" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)"
WITH_DATA=0
RUN_DB_PUSH=1
RUN_TERRAFORM=1
RUN_RELEASE=1
RUN_SMOKE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --branch-name)
      BRANCH_NAME="$2"
      shift 2
      ;;
    --supabase-project-ref)
      SUPABASE_PROJECT_REF="$2"
      shift 2
      ;;
    --image-tag)
      IMAGE_TAG="$2"
      shift 2
      ;;
    --with-data)
      WITH_DATA=1
      shift
      ;;
    --skip-db-push)
      RUN_DB_PUSH=0
      shift
      ;;
    --skip-terraform)
      RUN_TERRAFORM=0
      shift
      ;;
    --skip-release)
      RUN_RELEASE=0
      shift
      ;;
    --smoke)
      RUN_SMOKE=1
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

read_tfvar_string() {
  local file="$1"
  local key="$2"
  if [ ! -f "$file" ]; then
    return 0
  fi
  sed -nE "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*\"([^\"]*)\"[[:space:]]*$/\\1/p" "$file" | tail -n 1
}

extract_json_object() {
  awk 'BEGIN{capture=0} /^\{/ {capture=1} capture {print}'
}

ensure_backend_file() {
  if [ -f "${BACKEND_FILE}" ]; then
    return
  fi
  if [ ! -f "${BACKEND_EXAMPLE_FILE}" ]; then
    fail "Missing backend example file: ${BACKEND_EXAMPLE_FILE}"
  fi
  cp "${BACKEND_EXAMPLE_FILE}" "${BACKEND_FILE}"
  echo "Created ${BACKEND_FILE} from example."
}

discover_supabase_project_ref() {
  supabase projects list --output json \
    | jq -r '.[] | select(.linked == true) | .ref' \
    | head -n 1
}

ensure_gcloud_auth() {
  gcloud auth list --filter="status:ACTIVE" --format="value(account)" | grep -q . \
    || fail "No active gcloud auth. Run: gcloud auth login"
}

ensure_branch_name() {
  if [ -n "${BRANCH_NAME}" ]; then
    return
  fi
  BRANCH_NAME="staging-$(date +%Y%m%d-%H%M%S)"
}

branch_list_json() {
  supabase branches list --project-ref "${SUPABASE_PROJECT_REF}" --output json
}

find_branch_id_by_name() {
  local name="$1"
  branch_list_json | jq -r --arg n "$name" '.[] | select(.name == $n) | .id' | head -n 1
}

branch_status_by_id() {
  local id="$1"
  branch_list_json | jq -r --arg id "$id" '.[] | select(.id == $id) | .status' | head -n 1
}

create_branch_if_missing() {
  BRANCH_ID="$(find_branch_id_by_name "${BRANCH_NAME}")"
  if [ -n "${BRANCH_ID:-}" ]; then
    echo "Using existing Supabase branch: ${BRANCH_NAME} (${BRANCH_ID})"
    return
  fi

  echo "Creating Supabase preview branch: ${BRANCH_NAME}"
  local create_output create_json
  if [ "${WITH_DATA}" = "1" ]; then
    create_output="$(supabase branches create "${BRANCH_NAME}" --project-ref "${SUPABASE_PROJECT_REF}" --with-data --output json 2>&1)"
  else
    create_output="$(supabase branches create "${BRANCH_NAME}" --project-ref "${SUPABASE_PROJECT_REF}" --output json 2>&1)"
  fi

  create_json="$(printf '%s\n' "${create_output}" | extract_json_object)"
  BRANCH_ID="$(printf '%s\n' "${create_json}" | jq -r '.id // empty')"
  [ -n "${BRANCH_ID}" ] || fail "Could not parse branch id from Supabase create output."
}

wait_for_branch_credentials() {
  local max_attempts=90
  local sleep_seconds=10
  local attempt=1
  local last_status=""

  while [ "${attempt}" -le "${max_attempts}" ]; do
    local status creds
    status="$(branch_status_by_id "${BRANCH_ID}")"
    last_status="${status}"

    creds="$(supabase branches get "${BRANCH_ID}" --project-ref "${SUPABASE_PROJECT_REF}" --output json 2>/dev/null || true)"
    if printf '%s\n' "${creds}" | jq -e '(.SUPABASE_URL // "") != "" and (.SUPABASE_ANON_KEY // "") != "" and (.SUPABASE_SERVICE_ROLE_KEY // "") != "" and (.POSTGRES_URL // "") != "" and (.POSTGRES_URL_NON_POOLING // "") != ""' >/dev/null 2>&1; then
      BRANCH_SUPABASE_URL="$(printf '%s\n' "${creds}" | jq -r '.SUPABASE_URL')"
      BRANCH_SUPABASE_ANON_KEY="$(printf '%s\n' "${creds}" | jq -r '.SUPABASE_ANON_KEY')"
      BRANCH_SUPABASE_SERVICE_ROLE_KEY="$(printf '%s\n' "${creds}" | jq -r '.SUPABASE_SERVICE_ROLE_KEY')"
      BRANCH_POSTGRES_URL="$(printf '%s\n' "${creds}" | jq -r '.POSTGRES_URL')"
      BRANCH_POSTGRES_URL_NON_POOLING="$(printf '%s\n' "${creds}" | jq -r '.POSTGRES_URL_NON_POOLING')"
      if [ -n "${status}" ] && [[ "${status}" == *"FAILED"* ]]; then
        echo "Warning: branch status is ${status}; proceeding because credentials are available."
      fi
      return
    fi

    if [ $((attempt % 6)) -eq 0 ]; then
      if [ -n "${status}" ] && [[ "${status}" == *"FAILED"* ]]; then
        echo "Waiting for branch credentials (status=${status}) (attempt ${attempt}/${max_attempts})..."
      else
        echo "Waiting for Supabase branch credentials (attempt ${attempt}/${max_attempts})..."
      fi
    fi
    attempt=$((attempt + 1))
    sleep "${sleep_seconds}"
  done

  fail "Timed out waiting for Supabase branch credentials for ${BRANCH_NAME} (last status=${last_status})"
}

run_db_push() {
  if [ "${RUN_DB_PUSH}" = "0" ]; then
    echo "Skipping supabase db push."
    return
  fi
  echo "Applying migrations to Supabase branch via db push..."
  supabase db push --db-url "${BRANCH_POSTGRES_URL_NON_POOLING}" --yes >/dev/null
}

add_secret_version() {
  local secret_name="$1"
  local secret_value="$2"
  local version_path

  version_path="$(printf '%s' "${secret_value}" | gcloud secrets versions add "${secret_name}" --project "${PROJECT_ID}" --data-file=- --format='value(name)')"
  printf '%s\n' "${version_path##*/}"
}

write_secret_overrides() {
  local model_service_url_version="${1:-}"
  jq -n \
    --arg v_supabase_url "${SECRET_VER_SUPABASE_URL}" \
    --arg v_supabase_db "${SECRET_VER_SUPABASE_DATABASE_URL}" \
    --arg v_supabase_publishable "${SECRET_VER_SUPABASE_PUBLISHABLE_KEY}" \
    --arg v_supabase_secret "${SECRET_VER_SUPABASE_SECRET_KEY}" \
    --arg v_model_service_url "${model_service_url_version}" \
    '{
      secret_versions: (
        {
          SUPABASE_URL: $v_supabase_url,
          SUPABASE_DATABASE_URL: $v_supabase_db,
          SUPABASE_PUBLISHABLE_KEY: $v_supabase_publishable,
          SUPABASE_SECRET_KEY: $v_supabase_secret
        } + (if $v_model_service_url != "" then {MODEL_SERVICE_URL: $v_model_service_url} else {} end)
      )
    }' > "${AUTO_TFVARS_FILE}"
}

apply_staging_infra() {
  if [ "${RUN_TERRAFORM}" = "0" ]; then
    echo "Skipping Terraform apply."
    return
  fi
  ensure_backend_file
  "${ROOT_DIR}/infra/scripts/tf.sh" "${ENVIRONMENT}" init
  untaint_staging_cloud_run_services
  "${ROOT_DIR}/infra/scripts/tf.sh" "${ENVIRONMENT}" apply -auto-approve
}

untaint_staging_cloud_run_services() {
  local addresses=(
    "module.local_pulse.module.frontend.google_cloud_run_v2_service.this"
    "module.local_pulse.module.ingestion_api.google_cloud_run_v2_service.this"
    "module.local_pulse.module.enrichment_worker.google_cloud_run_v2_service.this"
    "module.local_pulse.module.model_service.google_cloud_run_v2_service.this"
  )
  local state_list=""
  state_list="$("${ROOT_DIR}/infra/scripts/tf.sh" "${ENVIRONMENT}" state list 2>/dev/null || true)"

  if [ -z "${state_list}" ]; then
    return
  fi

  for address in "${addresses[@]}"; do
    if printf '%s\n' "${state_list}" | grep -qx "${address}"; then
      "${ROOT_DIR}/infra/scripts/tf.sh" "${ENVIRONMENT}" untaint "${address}" >/dev/null 2>&1 || true
    fi
  done
}

discover_service_image() {
  local service_name="$1"
  local ready_revision image
  ready_revision="$(
    gcloud run services describe "${service_name}" \
      --project "${PROJECT_ID}" \
      --region "${REGION}" \
      --format='value(status.latestReadyRevisionName)' 2>/dev/null
  )"

  if [ -n "${ready_revision}" ]; then
    image="$(
      gcloud run revisions describe "${ready_revision}" \
        --project "${PROJECT_ID}" \
        --region "${REGION}" \
        --format='value(spec.containers[0].image)' 2>/dev/null
    )"
    if [ -n "${image}" ]; then
      printf '%s\n' "${image}"
      return
    fi
  fi

  gcloud run services describe "${service_name}" \
    --project "${PROJECT_ID}" \
    --region "${REGION}" \
    --format='value(spec.template.spec.containers[0].image)' 2>/dev/null
}

write_service_image_overrides() {
  # Staging currently shares the same GCP project as prod; avoid managing shared Artifact Registry here.
  local frontend_image ingestion_image enrichment_image model_image admin_image
  frontend_image="$(discover_service_image "frontend")"
  ingestion_image="$(discover_service_image "ingestion-api")"
  enrichment_image="$(discover_service_image "enrichment-worker")"
  model_image="$(discover_service_image "model-service")"
  admin_image="$(discover_service_image "admin-analytics")"

  [ -n "${frontend_image}" ] || fail "Could not discover image for frontend"
  [ -n "${ingestion_image}" ] || fail "Could not discover image for ingestion-api"
  [ -n "${enrichment_image}" ] || fail "Could not discover image for enrichment-worker"
  [ -n "${model_image}" ] || fail "Could not discover image for model-service"
  [ -n "${admin_image}" ] || fail "Could not discover image for admin-analytics"

  jq -n \
    --arg frontend "${frontend_image}" \
    --arg ingestion "${ingestion_image}" \
    --arg enrichment "${enrichment_image}" \
    --arg model "${model_image}" \
    --arg admin "${admin_image}" \
    '{
      enable_artifact_registry: false,
      service_images: {
        frontend: $frontend,
        ingestion: $ingestion,
        enrichment: $enrichment,
        model: $model,
        admin: $admin
      }
    }' > "${SERVICE_IMAGES_AUTO_TFVARS_FILE}"
}

service_override_image() {
  local key="$1"
  jq -r --arg k "$key" '.service_images[$k] // ""' "${SERVICE_IMAGES_AUTO_TFVARS_FILE}"
}

prime_existing_staging_service_images() {
  local fallback_image="${BOOTSTRAP_IMAGE:-us-docker.pkg.dev/cloudrun/container/hello:latest}"
  local service_keys=(frontend ingestion enrichment model)
  local service_suffixes=(frontend ingestion-api enrichment-worker model-service)
  local index=0

  while [ "${index}" -lt "${#service_keys[@]}" ]; do
    local key service_suffix service_name image
    key="${service_keys[$index]}"
    service_suffix="${service_suffixes[$index]}"
    service_name="${SERVICE_PREFIX}${service_suffix}"
    image="$(service_override_image "${key}")"
    index=$((index + 1))

    if [ -z "${image}" ]; then
      continue
    fi

    if ! gcloud run services describe "${service_name}" --project "${PROJECT_ID}" --region "${REGION}" >/dev/null 2>&1; then
      continue
    fi

    echo "Priming ${service_name} with bootstrap image..."
    if gcloud run services update "${service_name}" \
      --project "${PROJECT_ID}" \
      --region "${REGION}" \
      --image "${image}" \
      >/dev/null 2>&1; then
      continue
    fi

    echo "Primary bootstrap image unavailable for ${service_name}; falling back to shared bootstrap image."
    gcloud run services update "${service_name}" \
      --project "${PROJECT_ID}" \
      --region "${REGION}" \
      --image "${fallback_image}" \
      >/dev/null
  done
}

resolve_model_service_url() {
  MODEL_SERVICE_NAME="${SERVICE_PREFIX}model-service"
  MODEL_SERVICE_URL_VALUE="$(
    gcloud run services describe "${MODEL_SERVICE_NAME}" \
      --project "${PROJECT_ID}" \
      --region "${REGION}" \
      --format='value(status.url)'
  )"
  [ -n "${MODEL_SERVICE_URL_VALUE}" ] || fail "Could not resolve URL for ${MODEL_SERVICE_NAME}"
}

run_staging_release() {
  if [ "${RUN_RELEASE}" = "0" ]; then
    echo "Skipping staging release."
    return
  fi

  export SECRET_VERSION_SUPABASE_URL="${SECRET_VER_SUPABASE_URL}"
  export SECRET_VERSION_SUPABASE_DATABASE_URL="${SECRET_VER_SUPABASE_DATABASE_URL}"
  export SECRET_VERSION_SUPABASE_PUBLISHABLE_KEY="${SECRET_VER_SUPABASE_PUBLISHABLE_KEY}"
  export SECRET_VERSION_SUPABASE_SECRET_KEY="${SECRET_VER_SUPABASE_SECRET_KEY}"
  export SECRET_VERSION_MODEL_SERVICE_URL="${SECRET_VER_MODEL_SERVICE_URL}"

  local smoke_flag="--no-smoke"
  if [ "${RUN_SMOKE}" = "1" ]; then
    smoke_flag="--smoke"
  fi

  "${ROOT_DIR}/infra/scripts/release.sh" \
    --environment "${ENVIRONMENT}" \
    --project "${PROJECT_ID}" \
    --region "${REGION}" \
    --skip-terraform \
    --skip-admin \
    --image-tag "${IMAGE_TAG}" \
    "${smoke_flag}"
}

write_summary() {
  mkdir -p "${SUMMARY_DIR}"
  local lb_ip
  lb_ip="$("${ROOT_DIR}/infra/scripts/tf.sh" "${ENVIRONMENT}" output -raw lb_ip_address 2>/dev/null || true)"

  jq -n \
    --arg created_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    --arg environment "${ENVIRONMENT}" \
    --arg project_id "${PROJECT_ID}" \
    --arg region "${REGION}" \
    --arg branch_name "${BRANCH_NAME}" \
    --arg branch_id "${BRANCH_ID}" \
    --arg supabase_project_ref "${SUPABASE_PROJECT_REF}" \
    --arg image_tag "${IMAGE_TAG}" \
    --arg service_prefix "${SERVICE_PREFIX}" \
    --arg lb_ip "${lb_ip}" \
    --arg model_service_url "${MODEL_SERVICE_URL_VALUE}" \
    --arg v_supabase_url "${SECRET_VER_SUPABASE_URL}" \
    --arg v_supabase_db "${SECRET_VER_SUPABASE_DATABASE_URL}" \
    --arg v_supabase_publishable "${SECRET_VER_SUPABASE_PUBLISHABLE_KEY}" \
    --arg v_supabase_secret "${SECRET_VER_SUPABASE_SECRET_KEY}" \
    --arg v_model_service_url "${SECRET_VER_MODEL_SERVICE_URL}" \
    '{
      created_at: $created_at,
      environment: $environment,
      project_id: $project_id,
      region: $region,
      branch: {
        name: $branch_name,
        id: $branch_id,
        supabase_project_ref: $supabase_project_ref
      },
      release: {
        image_tag: $image_tag,
        service_prefix: $service_prefix
      },
      runtime: {
        lb_ip_address: $lb_ip,
        model_service_url: $model_service_url
      },
      secret_versions: {
        SUPABASE_URL: $v_supabase_url,
        SUPABASE_DATABASE_URL: $v_supabase_db,
        SUPABASE_PUBLISHABLE_KEY: $v_supabase_publishable,
        SUPABASE_SECRET_KEY: $v_supabase_secret,
        MODEL_SERVICE_URL: $v_model_service_url
      }
    }' > "${SUMMARY_FILE}"
}

require_command jq
require_command gcloud
require_command supabase

[ -f "${TFVARS_FILE}" ] || fail "Missing ${TFVARS_FILE}"

PROJECT_ID="$(read_tfvar_string "${TFVARS_FILE}" "project_id")"
REGION="$(read_tfvar_string "${TFVARS_FILE}" "region")"
SERVICE_PREFIX="$(read_tfvar_string "${TFVARS_FILE}" "service_name_prefix")"
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || true)}"
REGION="${REGION:-$(gcloud config get-value run/region 2>/dev/null || true)}"
[ -n "${PROJECT_ID}" ] || fail "Missing project_id for staging."
[ -n "${REGION}" ] || fail "Missing region for staging."

ensure_gcloud_auth

SUPABASE_PROJECT_REF="${SUPABASE_PROJECT_REF:-$(discover_supabase_project_ref)}"
[ -n "${SUPABASE_PROJECT_REF}" ] || fail "Could not discover linked Supabase project ref. Pass --supabase-project-ref."

if [ "${ALLOW_SHARED_SECRET_CHURN:-0}" != "1" ]; then
  # This script adds new Secret Manager versions for SUPABASE_* and MODEL_SERVICE_URL.
  #
  # If prod services exist in the same GCP project and reference `secret:latest` for
  # any of the affected secrets, prod may pick up preview credentials on restart/scale.
  #
  # If prod services are pinned to a numeric version or an alias (e.g. `secret:prod`),
  # preview secret churn will not affect prod unless the alias is updated.
  prod_services=(frontend ingestion-api enrichment-worker model-service)
  touched_env_vars=(SUPABASE_URL SUPABASE_DATABASE_URL SUPABASE_PUBLISHABLE_KEY SUPABASE_SECRET_KEY MODEL_SERVICE_URL)
  unsafe_refs=()

  for svc in "${prod_services[@]}"; do
    if ! gcloud run services describe "${svc}" --project "${PROJECT_ID}" --region "${REGION}" >/dev/null 2>&1; then
      continue
    fi

    svc_json="$(gcloud run services describe "${svc}" --project "${PROJECT_ID}" --region "${REGION}" --format=json 2>/dev/null || true)"
    for env_name in "${touched_env_vars[@]}"; do
      key="$(printf '%s\n' "${svc_json}" | jq -r --arg n "${env_name}" '.spec.template.spec.containers[0].env[]? | select(.name == $n) | .valueFrom.secretKeyRef.key // empty' | head -n 1)"
      if [ "${key}" = "latest" ]; then
        unsafe_refs+=("${svc}:${env_name}=latest")
      fi
    done
  done

  if [ "${#unsafe_refs[@]}" -gt 0 ]; then
    msg="Refusing to run in a shared project with prod services.\n\n"
    msg="${msg}staging_preview_release.sh creates new versions for shared secrets (SUPABASE_* and MODEL_SERVICE_URL).\n"
    msg="${msg}The following prod service env vars reference secret:latest:\n\n"
    for ref in "${unsafe_refs[@]}"; do
      msg="${msg}  - ${ref}\n"
    done
    msg="${msg}\nFix: pin prod to a version alias like secret:prod (recommended), or re-run with:\n"
    msg="${msg}  ALLOW_SHARED_SECRET_CHURN=1 ./infra/scripts/staging_preview_release.sh ...\n"
    fail "${msg}"
  fi
fi

ensure_branch_name
create_branch_if_missing
wait_for_branch_credentials
run_db_push
write_service_image_overrides
prime_existing_staging_service_images

echo "Creating staging secret versions in GCP Secret Manager..."
SECRET_VER_SUPABASE_URL="$(add_secret_version "SUPABASE_URL" "${BRANCH_SUPABASE_URL}")"
SECRET_VER_SUPABASE_DATABASE_URL="$(add_secret_version "SUPABASE_DATABASE_URL" "${BRANCH_POSTGRES_URL}")"
SECRET_VER_SUPABASE_PUBLISHABLE_KEY="$(add_secret_version "SUPABASE_PUBLISHABLE_KEY" "${BRANCH_SUPABASE_ANON_KEY}")"
SECRET_VER_SUPABASE_SECRET_KEY="$(add_secret_version "SUPABASE_SECRET_KEY" "${BRANCH_SUPABASE_SERVICE_ROLE_KEY}")"
write_secret_overrides

apply_staging_infra

resolve_model_service_url
SECRET_VER_MODEL_SERVICE_URL="$(add_secret_version "MODEL_SERVICE_URL" "${MODEL_SERVICE_URL_VALUE}")"
write_secret_overrides "${SECRET_VER_MODEL_SERVICE_URL}"

apply_staging_infra
run_staging_release
write_summary

echo ""
echo "Staging preview deployment complete."
echo "  Branch: ${BRANCH_NAME} (${BRANCH_ID})"
echo "  Project: ${PROJECT_ID} (${REGION})"
echo "  Service prefix: ${SERVICE_PREFIX}"
echo "  Image tag: ${IMAGE_TAG}"
echo "  Secret overrides file: ${AUTO_TFVARS_FILE}"
echo "  Summary: ${SUMMARY_FILE}"
echo ""
echo "Next steps:"
echo "  1) Validate staging at staging.localpulse.nl (or Cloud Run URL if DNS is not updated yet)."
echo "  2) Promote + teardown staging with:"
echo "     ./infra/scripts/promote_preview_release.sh"
echo "  3) If required, point staging.localpulse.nl A record to the staging LB IP from summary."
