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
  --image-tag <tag>         Docker tag used by deploy scripts (default: latest)
  --secret-version-default <version>  Default secret version for deploy scripts (default: latest)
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

SKIP_TERRAFORM=0
SKIP_DEPLOY=0
SKIP_PREFLIGHT=0
SKIP_ADMIN=0
CLOUD_RUN_NO_TRAFFIC=0
PROMOTE_LATEST=0
RUN_SMOKE=1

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
    --image-tag)
      IMAGE_TAG="$2"
      shift 2
      ;;
    --secret-version-default)
      SECRET_VERSION_DEFAULT="$2"
      shift 2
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

if [ "$SKIP_DEPLOY" = "0" ]; then
  echo ""
  if [ "$SKIP_PREFLIGHT" = "0" ]; then
    preflight_args=(
      --frontend
      --ingestion
      --enrichment
      --model-service
    )
    if [ "$SKIP_ADMIN" = "0" ]; then
      preflight_args+=(--admin-analytics)
    fi
    echo "Running preflight..."
    "${ROOT_DIR}/infra/deploy/scripts/preflight.sh" "${preflight_args[@]}"
    export SKIP_PREFLIGHT=1
  fi

  echo "Deploying services..."
  if [ "$SKIP_ADMIN" = "0" ]; then
    "${ROOT_DIR}/infra/deploy/scripts/gcp.sh" --model-service --enrichment --ingestion --frontend --admin-analytics
  else
    "${ROOT_DIR}/infra/deploy/scripts/gcp.sh" --model-service --enrichment --ingestion --frontend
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
  promote_service_to_latest "$MODEL_SERVICE"
  promote_service_to_latest "$ENRICHMENT_SERVICE"
  promote_service_to_latest "$INGESTION_SERVICE"
  promote_service_to_latest "$FRONTEND_SERVICE"
  if [ "$SKIP_ADMIN" = "0" ]; then
    promote_service_to_latest "$ADMIN_ANALYTICS_SERVICE"
  fi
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
  assert_latest_created_revision_ready "$MODEL_SERVICE"
  assert_latest_created_revision_ready "$ENRICHMENT_SERVICE"
  assert_latest_created_revision_ready "$INGESTION_SERVICE"
  assert_latest_created_revision_ready "$FRONTEND_SERVICE"
  if [ "$SKIP_ADMIN" = "0" ]; then
    assert_latest_created_revision_ready "$ADMIN_ANALYTICS_SERVICE"
  fi

  if [ "${CLOUD_RUN_NO_TRAFFIC}" = "1" ] && [ "${PROMOTE_LATEST}" = "0" ]; then
    echo "No-traffic deploy detected; validating currently routed endpoints plus revision readiness."
  fi

  assert_http_ok "${SITE_URL}/"
  assert_http_ok "${SITE_URL}/ingestion/api/v1/health"
  if [ "$SKIP_ADMIN" = "0" ] && [ -n "$ADMIN_URL" ]; then
    assert_http_ok "${ADMIN_URL}/health"
  fi

  model_url="$(gcloud run services describe "$MODEL_SERVICE" --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')"
  enrichment_url="$(gcloud run services describe "$ENRICHMENT_SERVICE" --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')"
  assert_http_denied "${model_url}/health"
  assert_http_denied "${enrichment_url}/health"

  echo "Smoke checks passed."
fi

echo ""
echo "Release flow completed."
