#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./infra/scripts/release.sh [options]

Options:
  --environment <name>      Environment to release (default: prod)
  --project <project_id>    GCP project override
  --region <region>         GCP region override
  --service-prefix <value>  Cloud Run service name prefix (for staging)
  --service-account-prefix <value>  Service account account_id prefix override
  --services <csv>          Limit deploy to these services: base,frontend,ingestion,enrichment,model,admin
  --image-tag <tag>         Docker tag used by deploy scripts (default: latest)
  --secret-version-default <version>  Default secret version for deploy scripts (default: latest)
  --build-cloudbuild        Build selected images via Cloud Build (amd64, parallel) before deploy
  --skip-build              Skip docker builds in deploy scripts (deploy existing images only)
  --skip-terraform          Skip terraform apply
  --skip-deploy             Skip deploy scripts
  --skip-preflight          Skip preflight checks
  --skip-admin              Skip admin analytics deploy (auto-skipped when enable_admin_analytics=false in tfvars)
  --no-traffic              Deploy with Cloud Run --no-traffic
  --promote-latest          Shift all deployed services to latest revision after deploy
  --smoke                   Run smoke checks after deploy/promotion
  --no-smoke                Skip smoke checks
  -h, --help                Show this help

Notes:
- This script orchestrates Terraform + infra/deploy scripts from one entrypoint.
- It does not run DB migrations.
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"

ENVIRONMENT="prod"
PROJECT_ID="${PROJECT_ID:-}"
REGION="${REGION:-}"
SERVICE_PREFIX="${SERVICE_PREFIX:-}"
SERVICE_ACCOUNT_PREFIX="${SERVICE_ACCOUNT_PREFIX:-}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
SECRET_VERSION_DEFAULT="${SECRET_VERSION_DEFAULT:-}"
SERVICES_CSV="${SERVICES_CSV:-}"

SKIP_TERRAFORM=0
SKIP_DEPLOY=0
SKIP_PREFLIGHT=0
SKIP_ADMIN=0
CLOUD_RUN_NO_TRAFFIC=0
PROMOTE_LATEST=0
RUN_SMOKE=1
BUILD_CLOUDBUILD=0
SKIP_BUILD=0

read_tfvar_string() {
  local file="$1"
  local key="$2"
  if [ ! -f "$file" ]; then
    return 0
  fi
  sed -nE "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*\"([^\"]*)\"[[:space:]]*$/\\1/p" "$file" | tail -n 1
}

read_tfvar_bool() {
  local file="$1"
  local key="$2"
  if [ ! -f "$file" ]; then
    return 0
  fi
  sed -nE "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*(true|false)[[:space:]]*$/\\1/p" "$file" | tail -n 1
}

while [ $# -gt 0 ]; do
  case "$1" in
    --environment)
      ENVIRONMENT="$2"
      shift 2
      ;;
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
    --service-account-prefix)
      SERVICE_ACCOUNT_PREFIX="$2"
      shift 2
      ;;
    --services)
      SERVICES_CSV="$2"
      shift 2
      ;;
    --image-tag)
      IMAGE_TAG="$2"
      shift 2
      ;;
    --secret-version-default)
      SECRET_VERSION_DEFAULT="$2"
      shift 2
      ;;
    --build-cloudbuild)
      BUILD_CLOUDBUILD=1
      shift
      ;;
    --skip-build)
      SKIP_BUILD=1
      shift
      ;;
    --skip-terraform)
      SKIP_TERRAFORM=1
      shift
      ;;
    --skip-deploy)
      SKIP_DEPLOY=1
      shift
      ;;
    --skip-preflight)
      SKIP_PREFLIGHT=1
      shift
      ;;
    --skip-admin)
      SKIP_ADMIN=1
      shift
      ;;
    --no-traffic)
      CLOUD_RUN_NO_TRAFFIC=1
      shift
      ;;
    --promote-latest)
      PROMOTE_LATEST=1
      shift
      ;;
    --smoke)
      RUN_SMOKE=1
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

TFVARS_FILE="${ROOT_DIR}/infra/environments/${ENVIRONMENT}/terraform.tfvars"
PROJECT_ID="${PROJECT_ID:-$(read_tfvar_string "$TFVARS_FILE" "project_id")}"
REGION="${REGION:-$(read_tfvar_string "$TFVARS_FILE" "region")}"
SERVICE_PREFIX="${SERVICE_PREFIX:-$(read_tfvar_string "$TFVARS_FILE" "service_name_prefix")}"
SERVICE_ACCOUNT_PREFIX="${SERVICE_ACCOUNT_PREFIX:-$(read_tfvar_string "$TFVARS_FILE" "service_account_prefix")}"
SITE_URL="$(read_tfvar_string "$TFVARS_FILE" "site_url")"
ADMIN_DOMAIN="$(read_tfvar_string "$TFVARS_FILE" "admin_domain")"
ENABLE_ADMIN_ANALYTICS="$(read_tfvar_bool "$TFVARS_FILE" "enable_admin_analytics")"
ENRICHMENT_TOPIC_NAME="$(read_tfvar_string "$TFVARS_FILE" "enrichment_topic_name")"
PUBSUB_AUDIENCE_VALUE="$(read_tfvar_string "$TFVARS_FILE" "pubsub_audience")"
PUBSUB_PUSH_SERVICE_ACCOUNT_ID="$(read_tfvar_string "$TFVARS_FILE" "pubsub_push_service_account_id")"

if [ -z "$SERVICE_ACCOUNT_PREFIX" ]; then
  SERVICE_ACCOUNT_PREFIX="$SERVICE_PREFIX"
fi
if [ -z "$ENRICHMENT_TOPIC_NAME" ]; then
  ENRICHMENT_TOPIC_NAME="poster-enrichment"
fi
if [ -z "$PUBSUB_PUSH_SERVICE_ACCOUNT_ID" ]; then
  PUBSUB_PUSH_SERVICE_ACCOUNT_ID="pubsub-push-sa"
fi
if [ -z "$PUBSUB_AUDIENCE_VALUE" ]; then
  PUBSUB_AUDIENCE_VALUE="https://${ENVIRONMENT}.localpulse.pubsub"
fi
if [ -z "$ENABLE_ADMIN_ANALYTICS" ]; then
  ENABLE_ADMIN_ANALYTICS="true"
fi
if [ "$ENABLE_ADMIN_ANALYTICS" = "false" ]; then
  SKIP_ADMIN=1
fi

if [ -z "${SECRET_VERSION_DEFAULT}" ]; then
  if [ "${ENVIRONMENT}" = "prod" ]; then
    SECRET_VERSION_DEFAULT="prod"
  else
    SECRET_VERSION_DEFAULT="latest"
  fi
fi

if [ -z "${PROJECT_ID}" ]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [ -z "${REGION}" ]; then
  REGION="$(gcloud config get-value run/region 2>/dev/null || true)"
fi

if [ -z "${PROJECT_ID}" ] || [ "${PROJECT_ID}" = "(unset)" ]; then
  echo "Missing project_id. Set --project or infra/environments/${ENVIRONMENT}/terraform.tfvars."
  exit 1
fi
if [ -z "${REGION}" ] || [ "${REGION}" = "(unset)" ]; then
  echo "Missing region. Set --region or infra/environments/${ENVIRONMENT}/terraform.tfvars."
  exit 1
fi

if [ -z "$SITE_URL" ] && [ "$RUN_SMOKE" = "1" ]; then
  echo "Warning: site_url not found in ${TFVARS_FILE}; smoke checks will use https://localpulse.nl."
  SITE_URL="https://localpulse.nl"
fi

if [ -n "$ADMIN_DOMAIN" ]; then
  ADMIN_URL="https://${ADMIN_DOMAIN}"
else
  ADMIN_URL=""
fi

export PROJECT_ID
export REGION
export IMAGE_TAG
export SECRET_VERSION_DEFAULT
export CLOUD_RUN_NO_TRAFFIC
export DEPLOY_ENVIRONMENT="${ENVIRONMENT}"
export FRONTEND_SERVICE="${SERVICE_PREFIX}frontend"
export INGESTION_SERVICE="${SERVICE_PREFIX}ingestion-api"
export ENRICHMENT_SERVICE="${SERVICE_PREFIX}enrichment-worker"
export MODEL_SERVICE="${SERVICE_PREFIX}model-service"
export ADMIN_ANALYTICS_SERVICE="${SERVICE_PREFIX}admin-analytics"

# Image repositories are intentionally unprefixed so staging/prod can reuse the
# exact same image artifacts.
export FRONTEND_IMAGE_REPO="frontend"
export INGESTION_IMAGE_REPO="ingestion-api"
export ENRICHMENT_IMAGE_REPO="enrichment-worker"
export MODEL_IMAGE_REPO="model-service"
export ADMIN_ANALYTICS_IMAGE_REPO="admin-analytics"

export FRONTEND_SA="${SERVICE_ACCOUNT_PREFIX}frontend-sa@${PROJECT_ID}.iam.gserviceaccount.com"
export ADMIN_ANALYTICS_SA="${SERVICE_ACCOUNT_PREFIX}admin-analytics-sa@${PROJECT_ID}.iam.gserviceaccount.com"
export INGESTION_SA="${SERVICE_ACCOUNT_PREFIX}ingestion-sa@${PROJECT_ID}.iam.gserviceaccount.com"
export ENRICHMENT_SA="${SERVICE_ACCOUNT_PREFIX}enrichment-sa@${PROJECT_ID}.iam.gserviceaccount.com"
export MODEL_SA="${SERVICE_ACCOUNT_PREFIX}model-service-sa@${PROJECT_ID}.iam.gserviceaccount.com"
export PUBSUB_PUSH_SA_NAME="${SERVICE_ACCOUNT_PREFIX}${PUBSUB_PUSH_SERVICE_ACCOUNT_ID}"
export PUBSUB_PUSH_SA_EMAIL="${PUBSUB_PUSH_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
export ENRICHMENT_TOPIC="${ENRICHMENT_TOPIC_NAME}"
export PUBSUB_AUDIENCE="${PUBSUB_AUDIENCE_VALUE}"
export STRICT_SERVICE_ACCOUNTS="${STRICT_SERVICE_ACCOUNTS:-1}"

# For staging-style prefixed environments, point ingestion to the environment's
# model service URL directly so secret version churn does not affect prod.
if [ "${ENVIRONMENT}" != "prod" ] && [ "${MODEL_SERVICE_URL_OVERRIDE:-}" = "" ]; then
  staging_model_url="$(gcloud run services describe "${MODEL_SERVICE}" --project "${PROJECT_ID}" --region "${REGION}" --format='value(status.url)' 2>/dev/null || true)"
  if [ -n "${staging_model_url}" ]; then
    export MODEL_SERVICE_URL_OVERRIDE="${staging_model_url}"
  fi
fi

echo "Release configuration:"
echo "  environment: ${ENVIRONMENT}"
echo "  project: ${PROJECT_ID}"
echo "  region: ${REGION}"
echo "  service_prefix: ${SERVICE_PREFIX}"
echo "  service_account_prefix: ${SERVICE_ACCOUNT_PREFIX}"
echo "  image_tag: ${IMAGE_TAG}"
echo "  secret_version_default: ${SECRET_VERSION_DEFAULT}"
echo "  no_traffic: ${CLOUD_RUN_NO_TRAFFIC}"
echo "  services: ${SERVICES_CSV:-all}"
echo "  build_cloudbuild: ${BUILD_CLOUDBUILD}"
echo "  skip_build: ${SKIP_BUILD}"
if [ -n "${MODEL_SERVICE_URL_OVERRIDE:-}" ]; then
  echo "  model_service_url_override: ${MODEL_SERVICE_URL_OVERRIDE}"
fi
echo "  admin_enabled: ${ENABLE_ADMIN_ANALYTICS}"
echo "  skip_admin: ${SKIP_ADMIN}"

if [ "$SKIP_TERRAFORM" = "0" ]; then
  echo ""
  echo "Applying Terraform for ${ENVIRONMENT}..."
  "${ROOT_DIR}/infra/scripts/tf.sh" "${ENVIRONMENT}" apply -auto-approve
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

do_model=0
do_enrichment=0
do_ingestion=0
do_frontend=0
do_admin=0

if want_service model; then do_model=1; fi
if want_service enrichment; then do_enrichment=1; fi
if want_service ingestion; then do_ingestion=1; fi
if want_service frontend; then do_frontend=1; fi
if want_service admin; then do_admin=1; fi

# Base is build-only; never deployed directly.
if want_service base; then
  :
fi

if [ "$SKIP_ADMIN" = "1" ]; then
  do_admin=0
fi

if [ "${BUILD_CLOUDBUILD}" = "1" ]; then
  echo ""
  echo "Building images via Cloud Build..."
  export SKIP_BUILD=1

  build_services=()
  if want_service base; then build_services+=(base); fi
  if [ "${do_frontend}" = "1" ]; then build_services+=(frontend); fi
  if [ "${do_ingestion}" = "1" ]; then build_services+=(ingestion); fi
  if [ "${do_enrichment}" = "1" ]; then build_services+=(enrichment); fi
  if [ "${do_model}" = "1" ]; then build_services+=(model); fi
  if [ "${do_admin}" = "1" ]; then build_services+=(admin); fi

  if [ ${#build_services[@]} -eq 0 ]; then
    echo "No services selected for Cloud Build; skipping image build."
  else
    build_services_csv="$(IFS=,; echo "${build_services[*]}")"
    "${ROOT_DIR}/infra/scripts/cloudbuild_build.sh" \
      --image-tag "${IMAGE_TAG}" \
      --services "${build_services_csv}" \
      --project "${PROJECT_ID}" \
      --region "${REGION}"
  fi
elif [ "${SKIP_BUILD}" = "1" ]; then
  export SKIP_BUILD=1
fi

if [ "$SKIP_DEPLOY" = "0" ]; then
  echo ""
  if [ "$SKIP_PREFLIGHT" = "0" ]; then
    preflight_args=()
    if [ "${do_frontend}" = "1" ]; then preflight_args+=(--frontend); fi
    if [ "${do_ingestion}" = "1" ]; then preflight_args+=(--ingestion); fi
    if [ "${do_enrichment}" = "1" ]; then preflight_args+=(--enrichment); fi
    if [ "${do_model}" = "1" ]; then preflight_args+=(--model-service); fi
    if [ "${do_admin}" = "1" ]; then preflight_args+=(--admin-analytics); fi
    echo "Running preflight..."
    if [ ${#preflight_args[@]} -gt 0 ]; then
      "${ROOT_DIR}/infra/deploy/scripts/preflight.sh" "${preflight_args[@]}"
    else
      echo "No services selected; skipping preflight."
    fi
    export SKIP_PREFLIGHT=1
  fi

  echo "Deploying services..."
  deploy_args=()
  if [ "${do_model}" = "1" ]; then deploy_args+=(--model-service); fi
  if [ "${do_enrichment}" = "1" ]; then deploy_args+=(--enrichment); fi
  if [ "${do_ingestion}" = "1" ]; then deploy_args+=(--ingestion); fi
  if [ "${do_frontend}" = "1" ]; then deploy_args+=(--frontend); fi
  if [ "${do_admin}" = "1" ]; then deploy_args+=(--admin-analytics); fi
  if [ ${#deploy_args[@]} -gt 0 ]; then
    "${ROOT_DIR}/infra/deploy/scripts/gcp.sh" "${deploy_args[@]}"
  else
    echo "No services selected; skipping deploy."
  fi
fi

promote_service_to_latest() {
  local service_name="$1"
  gcloud run services update-traffic "$service_name" \
    --to-latest \
    --project "$PROJECT_ID" \
    --region "$REGION" >/dev/null
}

if [ "$PROMOTE_LATEST" = "1" ]; then
  echo ""
  echo "Promoting latest revisions to 100% traffic..."
  if [ "${do_model}" = "1" ]; then promote_service_to_latest "$MODEL_SERVICE"; fi
  if [ "${do_enrichment}" = "1" ]; then promote_service_to_latest "$ENRICHMENT_SERVICE"; fi
  if [ "${do_ingestion}" = "1" ]; then promote_service_to_latest "$INGESTION_SERVICE"; fi
  if [ "${do_frontend}" = "1" ]; then promote_service_to_latest "$FRONTEND_SERVICE"; fi
  if [ "${do_admin}" = "1" ]; then promote_service_to_latest "$ADMIN_ANALYTICS_SERVICE"; fi
fi

http_code() {
  curl -sS -o /dev/null -w "%{http_code}" "$1"
}

assert_http_ok() {
  local url="$1"
  local code
  code="$(http_code "$url")"
  if [ "$code" != "200" ]; then
    echo "Smoke check failed: ${url} returned ${code}"
    exit 1
  fi
}

assert_http_denied() {
  local url="$1"
  local code
  code="$(http_code "$url")"
  if [ "$code" != "401" ] && [ "$code" != "403" ]; then
    echo "Smoke check failed: ${url} expected 401/403, got ${code}"
    exit 1
  fi
}

assert_latest_created_revision_ready() {
  local service_name="$1"
  local created_revision ready_status
  created_revision="$(gcloud run services describe "$service_name" --project "$PROJECT_ID" --region "$REGION" --format='value(status.latestCreatedRevisionName)')"
  if [ -z "$created_revision" ]; then
    echo "Smoke check failed: unable to resolve latestCreatedRevisionName for ${service_name}"
    exit 1
  fi

  if command -v jq >/dev/null 2>&1; then
    ready_status="$(gcloud run revisions describe "$created_revision" --project "$PROJECT_ID" --region "$REGION" --format=json | jq -r '.status.conditions[] | select(.type=="Ready") | .status' | head -n 1)"
  else
    ready_status="$(gcloud run revisions describe "$created_revision" --project "$PROJECT_ID" --region "$REGION" --format='value(status.conditions[0].status)')"
  fi

  if [ "${ready_status}" != "True" ]; then
    echo "Smoke check failed: latest created revision ${created_revision} for ${service_name} is not Ready"
    exit 1
  fi
}

if [ "$RUN_SMOKE" = "1" ]; then
  echo ""
  echo "Running smoke checks..."
  if [ "${do_model}" = "1" ]; then assert_latest_created_revision_ready "$MODEL_SERVICE"; fi
  if [ "${do_enrichment}" = "1" ]; then assert_latest_created_revision_ready "$ENRICHMENT_SERVICE"; fi
  if [ "${do_ingestion}" = "1" ]; then assert_latest_created_revision_ready "$INGESTION_SERVICE"; fi
  if [ "${do_frontend}" = "1" ]; then assert_latest_created_revision_ready "$FRONTEND_SERVICE"; fi
  if [ "${do_admin}" = "1" ]; then assert_latest_created_revision_ready "$ADMIN_ANALYTICS_SERVICE"; fi

  if [ "${CLOUD_RUN_NO_TRAFFIC}" = "1" ] && [ "${PROMOTE_LATEST}" = "0" ]; then
    echo "No-traffic deploy detected; validating currently routed endpoints plus revision readiness."
  fi

  if [ "${do_frontend}" = "1" ]; then
    assert_http_ok "${SITE_URL}/"
  fi
  if [ "${do_ingestion}" = "1" ]; then
    assert_http_ok "${SITE_URL}/ingestion/api/v1/health"
  fi
  if [ "${do_admin}" = "1" ] && [ -n "$ADMIN_URL" ]; then
    assert_http_ok "${ADMIN_URL}/health"
  fi

  if [ "${do_model}" = "1" ]; then
    model_url="$(gcloud run services describe "$MODEL_SERVICE" --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')"
    assert_http_denied "${model_url}/health"
  fi
  if [ "${do_enrichment}" = "1" ]; then
    enrichment_url="$(gcloud run services describe "$ENRICHMENT_SERVICE" --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')"
    assert_http_denied "${enrichment_url}/health"
  fi

  echo "Smoke checks passed."
fi

echo ""
echo "Release flow completed."
