#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR_RELEASE_CORE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=platform/infra/scripts/lib/runtime-drift.sh
source "${SCRIPT_DIR_RELEASE_CORE}/runtime-drift.sh"

run_release_core() {
  local SCRIPT_DIR="${SCRIPT_DIR:-}"
  local ROOT_DIR="${ROOT_DIR:-}"

  if [ -z "${SCRIPT_DIR}" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  fi
  if [ -z "${ROOT_DIR}" ]; then
    ROOT_DIR="$(git -C "${SCRIPT_DIR}" rev-parse --show-toplevel)"
  fi

  local ENVIRONMENT="prod"
  local PROJECT_ID="${PROJECT_ID:-}"
  local REGION="${REGION:-}"
  local SERVICE_PREFIX="${SERVICE_PREFIX:-}"
  local SERVICE_ACCOUNT_PREFIX="${SERVICE_ACCOUNT_PREFIX:-}"
  local IMAGE_TAG="${IMAGE_TAG:-latest}"
  local SECRET_VERSION_DEFAULT="${SECRET_VERSION_DEFAULT:-}"
  local SERVICES_CSV="${SERVICES_CSV:-}"

  local SKIP_TOFU=0
  local SKIP_DEPLOY=0
  local SKIP_PREFLIGHT=0
  local SKIP_ADMIN=0
  local FORCE_DEPLOY=0
  local NOOP_DEPLOY_CHECK="${NOOP_DEPLOY_CHECK:-1}"
  local CLOUD_RUN_NO_TRAFFIC=0
  local PROMOTE_LATEST=0
  local BUILD_CLOUDBUILD=0
  local SKIP_BUILD=0
  local PRUNE_ARTIFACT_REGISTRY="${PRUNE_ARTIFACT_REGISTRY:-1}"
  local BASE_REBUILT=0
  local BASE_REBUILD_REASON="cloudbuild-disabled"
  local BASE_INPUT_HASH=""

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
      --skip-artifact-prune)
        PRUNE_ARTIFACT_REGISTRY=0
        shift
        ;;
      --skip-tofu)
        SKIP_TOFU=1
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
      --force-deploy)
        FORCE_DEPLOY=1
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
      -h|--help)
        echo "Usage: release core options:"
        echo "  --environment <name>      Environment to release (default: prod)"
        echo "  --project <project_id>    GCP project override"
        echo "  --region <region>         GCP region override"
        echo "  --service-prefix <value>  Cloud Run service name prefix (for staging)"
        echo "  --service-account-prefix <value>  Service account account_id prefix override"
        echo "  --services <csv>          Limit deploy to these services: base,frontend,enrichment,admin"
        echo "  --image-tag <tag>         Docker tag used by deploy scripts (default: latest)"
        echo "  --secret-version-default <version>  Default secret version for deploy scripts (default: latest)"
        echo "  --build-cloudbuild        Build selected images via Cloud Build (amd64, parallel) before deploy"
        echo "  --skip-build              Skip docker builds in deploy scripts (deploy existing images only)"
        echo "  --skip-artifact-prune     Skip post-release Artifact Registry version pruning"
        echo "  --skip-tofu               Skip OpenTofu apply"
        echo "  --skip-deploy             Skip deploy scripts"
        echo "  --skip-preflight          Skip release preflight checks"
        echo "  --skip-admin              Skip admin analytics deploy (auto-skipped when enable_admin_analytics=false in tfvars)"
        echo "  --force-deploy            Force deploy even when current service image/runtime already match"
        echo "  --no-traffic              Deploy with Cloud Run --no-traffic"
        echo "  --promote-latest          Shift all deployed services to latest revision after deploy"
        return 0
        ;;
      *)
        echo "Unknown option: $1" >&2
        return 1
        ;;
    esac
  done

  local TFVARS_FILE="${ROOT_DIR}/platform/infra/environments/${ENVIRONMENT}/terraform.tfvars"
  PROJECT_ID="${PROJECT_ID:-$(read_tfvar_string "$TFVARS_FILE" "project_id")}"
  REGION="${REGION:-$(read_tfvar_string "$TFVARS_FILE" "region")}"
  SERVICE_PREFIX="${SERVICE_PREFIX:-$(read_tfvar_string "$TFVARS_FILE" "service_name_prefix")}"
  SERVICE_ACCOUNT_PREFIX="${SERVICE_ACCOUNT_PREFIX:-$(read_tfvar_string "$TFVARS_FILE" "service_account_prefix")}"
  local ENABLE_ADMIN_ANALYTICS
  ENABLE_ADMIN_ANALYTICS="$(read_tfvar_bool "$TFVARS_FILE" "enable_admin_analytics")"
  local ENRICHMENT_TOPIC_NAME
  ENRICHMENT_TOPIC_NAME="$(read_tfvar_string "$TFVARS_FILE" "enrichment_topic_name")"
  local PUBSUB_AUDIENCE_VALUE
  PUBSUB_AUDIENCE_VALUE="$(read_tfvar_string "$TFVARS_FILE" "pubsub_audience")"
  local PUBSUB_PUSH_SERVICE_ACCOUNT_ID
  PUBSUB_PUSH_SERVICE_ACCOUNT_ID="$(read_tfvar_string "$TFVARS_FILE" "pubsub_push_service_account_id")"
  local ARTIFACT_REPOSITORY_ID
  ARTIFACT_REPOSITORY_ID="${ARTIFACT_REPOSITORY_ID:-$(read_tfvar_string "$TFVARS_FILE" "artifact_repository_id")}"
  local FRONTEND_MIN_INSTANCE_COUNT
  FRONTEND_MIN_INSTANCE_COUNT="$(read_tfvar_number "$TFVARS_FILE" "frontend_min_instance_count")"
  if [ -z "${SERVICE_ACCOUNT_PREFIX}" ]; then
    SERVICE_ACCOUNT_PREFIX="$SERVICE_PREFIX"
  fi
  if [ -z "${ENRICHMENT_TOPIC_NAME}" ]; then
    ENRICHMENT_TOPIC_NAME="poster-enrichment"
  fi
  if [ -z "${PUBSUB_PUSH_SERVICE_ACCOUNT_ID}" ]; then
    PUBSUB_PUSH_SERVICE_ACCOUNT_ID="pubsub-push-sa"
  fi
  if [ -z "${ARTIFACT_REPOSITORY_ID}" ]; then
    ARTIFACT_REPOSITORY_ID="localpulse"
  fi
  if [ -z "${PUBSUB_AUDIENCE_VALUE}" ]; then
    PUBSUB_AUDIENCE_VALUE="https://${ENVIRONMENT}.localpulse.pubsub"
  fi
  if [ -z "${ENABLE_ADMIN_ANALYTICS}" ]; then
    ENABLE_ADMIN_ANALYTICS="true"
  fi
  if [ "${ENABLE_ADMIN_ANALYTICS}" = "false" ]; then
    SKIP_ADMIN=1
  fi

  if [ -z "${SECRET_VERSION_DEFAULT}" ]; then
    if [ "${ENVIRONMENT}" = "prod" ]; then
      SECRET_VERSION_DEFAULT="prod"
    else
      SECRET_VERSION_DEFAULT="latest"
    fi
  fi

  if [ -z "${PROJECT_ID}" ] || [ "${PROJECT_ID}" = "(unset)" ]; then
    echo "Missing project_id. Set --project or platform/infra/environments/${ENVIRONMENT}/terraform.tfvars."
    exit 1
  fi
  if [ -z "${REGION}" ] || [ "${REGION}" = "(unset)" ]; then
    echo "Missing region. Set --region or platform/infra/environments/${ENVIRONMENT}/terraform.tfvars."
    exit 1
  fi

  export PROJECT_ID
  export REGION
  export IMAGE_TAG
  export SECRET_VERSION_DEFAULT
  export CLOUD_RUN_NO_TRAFFIC
  export DEPLOY_ENVIRONMENT="${ENVIRONMENT}"
  export FRONTEND_SERVICE="${SERVICE_PREFIX}frontend"
  export ENRICHMENT_SERVICE="${SERVICE_PREFIX}enrichment-worker"
  export ADMIN_ANALYTICS_SERVICE="${SERVICE_PREFIX}admin-analytics"

  # Image repositories are intentionally unprefixed so staging/prod can reuse the
  # exact same image artifacts.
  export FRONTEND_IMAGE_REPO="frontend"
  export ENRICHMENT_IMAGE_REPO="enrichment-worker"
  export ADMIN_ANALYTICS_IMAGE_REPO="admin-analytics"

  export FRONTEND_SA="${SERVICE_ACCOUNT_PREFIX}frontend-sa@${PROJECT_ID}.iam.gserviceaccount.com"
  export ADMIN_ANALYTICS_SA="${SERVICE_ACCOUNT_PREFIX}admin-analytics-sa@${PROJECT_ID}.iam.gserviceaccount.com"
  export ENRICHMENT_SA="${SERVICE_ACCOUNT_PREFIX}enrichment-sa@${PROJECT_ID}.iam.gserviceaccount.com"
  export PUBSUB_PUSH_SA_NAME="${SERVICE_ACCOUNT_PREFIX}${PUBSUB_PUSH_SERVICE_ACCOUNT_ID}"
  export PUBSUB_PUSH_SA_EMAIL="${PUBSUB_PUSH_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
  export AR_REPO="${ARTIFACT_REPOSITORY_ID}"
  export ENRICHMENT_TOPIC="${ENRICHMENT_TOPIC_NAME}"
  export PUBSUB_AUDIENCE="${PUBSUB_AUDIENCE_VALUE}"
  export STRICT_SERVICE_ACCOUNTS="1"
  if [ -z "${FRONTEND_MIN_INSTANCE_COUNT}" ]; then
    if [ "${ENVIRONMENT}" = "staging" ]; then
      FRONTEND_MIN_INSTANCE_COUNT="0"
    else
      FRONTEND_MIN_INSTANCE_COUNT="1"
    fi
  fi
  export FRONTEND_MIN_INSTANCES="${FRONTEND_MIN_INSTANCES:-${FRONTEND_MIN_INSTANCE_COUNT}}"
  export FRONTEND_MAX_INSTANCES="${FRONTEND_MAX_INSTANCES:-10}"
  export FRONTEND_CONCURRENCY="${FRONTEND_CONCURRENCY:-80}"
  export FRONTEND_CPU_THROTTLING="${FRONTEND_CPU_THROTTLING:-1}"
  export ENRICHMENT_MIN_INSTANCES="${ENRICHMENT_MIN_INSTANCES:-0}"
  export ENRICHMENT_MAX_INSTANCES="${ENRICHMENT_MAX_INSTANCES:-1}"
  export ENRICHMENT_CONCURRENCY="${ENRICHMENT_CONCURRENCY:-1}"
  export ENRICHMENT_CPU_THROTTLING="${ENRICHMENT_CPU_THROTTLING:-1}"
  export ADMIN_MIN_INSTANCES="${ADMIN_MIN_INSTANCES:-0}"
  export ADMIN_MAX_INSTANCES="${ADMIN_MAX_INSTANCES:-5}"
  export ADMIN_CONCURRENCY="${ADMIN_CONCURRENCY:-50}"
  export ADMIN_CPU_THROTTLING="${ADMIN_CPU_THROTTLING:-1}"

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

  local do_enrichment=0
  local do_frontend=0
  local do_admin=0

  if want_service enrichment; then do_enrichment=1; fi
  if want_service frontend; then do_frontend=1; fi
  if want_service admin; then do_admin=1; fi

  if [ "$SKIP_ADMIN" = "1" ]; then
    do_admin=0
  fi

  if [ "${FORCE_DEPLOY}" = "1" ]; then
    NOOP_DEPLOY_CHECK=0
  fi

  local IMAGE_REGISTRY="${REGION}-docker.pkg.dev/${PROJECT_ID}/${ARTIFACT_REPOSITORY_ID}"
  local FRONTEND_IMAGE_NAME="${IMAGE_REGISTRY}/${FRONTEND_IMAGE_REPO}:${IMAGE_TAG}"
  local ENRICHMENT_IMAGE_NAME="${IMAGE_REGISTRY}/${ENRICHMENT_IMAGE_REPO}:${IMAGE_TAG}"
  local ADMIN_ANALYTICS_IMAGE_NAME="${IMAGE_REGISTRY}/${ADMIN_ANALYTICS_IMAGE_REPO}:${IMAGE_TAG}"

  local FRONTEND_DRIFT_SPEC="1:${FRONTEND_SERVICE}:1:512Mi:${FRONTEND_CONCURRENCY}:${FRONTEND_MIN_INSTANCES}:${FRONTEND_MAX_INSTANCES}:${FRONTEND_CPU_THROTTLING}:false:300"
  local ENRICHMENT_DRIFT_SPEC="1:${ENRICHMENT_SERVICE}:2:4Gi:${ENRICHMENT_CONCURRENCY}:${ENRICHMENT_MIN_INSTANCES}:${ENRICHMENT_MAX_INSTANCES}:${ENRICHMENT_CPU_THROTTLING}:false:3600"
  local ADMIN_DRIFT_SPEC="1:${ADMIN_ANALYTICS_SERVICE}:1:512Mi:${ADMIN_CONCURRENCY}:${ADMIN_MIN_INSTANCES}:${ADMIN_MAX_INSTANCES}:${ADMIN_CPU_THROTTLING}:false:300"

  service_matches_release_state() {
    local service_name="$1"
    local expected_image="$2"
    local expected_sa="$3"
    local drift_spec="$4"

    local actual_image
    actual_image="$(
      gcloud run services describe "${service_name}" \
        --project "${PROJECT_ID}" \
        --region "${REGION}" \
        --format='value(spec.template.spec.containers[0].image)' 2>/dev/null || true
    )"
    if [ -z "${actual_image}" ] || [ "${actual_image}" != "${expected_image}" ]; then
      return 1
    fi

    local actual_sa
    actual_sa="$(
      gcloud run services describe "${service_name}" \
        --project "${PROJECT_ID}" \
        --region "${REGION}" \
        --format='value(spec.template.spec.serviceAccountName)' 2>/dev/null || true
    )"
    if [ -z "${actual_sa}" ] || [ "${actual_sa}" != "${expected_sa}" ]; then
      return 1
    fi

    run_runtime_drift_check \
      --project "${PROJECT_ID}" \
      --region "${REGION}" \
      --check "${drift_spec}" >/dev/null 2>&1
  }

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
  echo "  prune_artifact_registry: ${PRUNE_ARTIFACT_REGISTRY}"
  echo "  noop_deploy_check: ${NOOP_DEPLOY_CHECK}"
  echo "  admin_enabled: ${ENABLE_ADMIN_ANALYTICS}"
  echo "  skip_admin: ${SKIP_ADMIN}"
  echo "  frontend_min_instances: ${FRONTEND_MIN_INSTANCES}"
  echo "  frontend_cpu_throttling: ${FRONTEND_CPU_THROTTLING}"

  local service_image_overrides_written=0

  write_service_image_overrides() {
    local tfvars_dir="${ROOT_DIR}/platform/infra/environments/${ENVIRONMENT}"
    local auto_file="${tfvars_dir}/service_images.auto.tfvars.json"
    local registry="${REGION}-docker.pkg.dev/${PROJECT_ID}/${ARTIFACT_REPOSITORY_ID}"
    local include_all=0
    if [ -z "${SERVICES_CSV}" ]; then
      include_all=1
    fi
    local service_images_json
    service_images_json="$(
      jq -n \
        --arg frontend "${registry}/${FRONTEND_IMAGE_REPO}:${IMAGE_TAG}" \
        --arg enrichment "${registry}/${ENRICHMENT_IMAGE_REPO}:${IMAGE_TAG}" \
        --arg admin "${registry}/${ADMIN_ANALYTICS_IMAGE_REPO}:${IMAGE_TAG}" \
        --argjson include_all "${include_all}" \
        --argjson do_frontend "${do_frontend}" \
        --argjson do_enrichment "${do_enrichment}" \
        --argjson do_admin "${do_admin}" '
          {}
          + (if ($include_all == 1 or $do_frontend == 1) then {frontend: $frontend} else {} end)
          + (if ($include_all == 1 or $do_enrichment == 1) then {enrichment: $enrichment} else {} end)
          + (if ($include_all == 1 or $do_admin == 1) then {admin: $admin} else {} end)
        '
    )"

    if [ "${ENVIRONMENT}" = "staging" ]; then
      # Staging shares the Artifact Registry repo with prod; avoid managing it in staging Terraform.
      jq -n \
        --argjson service_images "${service_images_json}" \
        '{
          enable_artifact_registry: false,
          service_images: $service_images
        }' > "${auto_file}"
    else
      jq -n \
        --argjson service_images "${service_images_json}" \
        '{
          service_images: $service_images
        }' > "${auto_file}"
    fi
  }

  if [ "${BUILD_CLOUDBUILD}" = "1" ]; then
    echo ""
    echo "Building images via Cloud Build..."
    export SKIP_BUILD=1

    local build_services=()
    local build_services_csv=""
    if [ "${SKIP_TOFU}" = "0" ]; then
      write_service_image_overrides
      service_image_overrides_written=1
    fi

    local include_base=0
    local explicit_base_requested=0
    local base_required_by_services=0
    local base_hash_tag=""
    local base_hash_ref=""
    if want_service base; then
      explicit_base_requested=1
    fi
    if [ "${do_frontend}" = "1" ] || [ "${do_enrichment}" = "1" ] || [ "${do_admin}" = "1" ]; then
      base_required_by_services=1
    fi

    if [ "${explicit_base_requested}" = "1" ]; then
      include_base=1
      BASE_REBUILT=1
      BASE_REBUILD_REASON="explicit-base-request"
    elif [ "${base_required_by_services}" = "1" ]; then
      BASE_INPUT_HASH="$(bash "${ROOT_DIR}/platform/infra/scripts/compute_base_input_hash.sh" 2>/dev/null || true)"
      if [ -z "${BASE_INPUT_HASH}" ]; then
        include_base=1
        BASE_REBUILT=1
        BASE_REBUILD_REASON="base-input-hash-unavailable"
      else
        base_hash_tag="python-3.14-${BASE_INPUT_HASH}"
        base_hash_ref="${REGION}-docker.pkg.dev/${PROJECT_ID}/${ARTIFACT_REPOSITORY_ID}/base:${base_hash_tag}"
        local base_repo_ref
        local matching_tag
        base_repo_ref="${REGION}-docker.pkg.dev/${PROJECT_ID}/${ARTIFACT_REPOSITORY_ID}/base"
        matching_tag="$(
          gcloud artifacts docker tags list "${base_repo_ref}" \
            --project "${PROJECT_ID}" \
            --format 'value(tag)' 2>/dev/null \
            | sed -E 's#.*/##' \
            | grep -Fx "${base_hash_tag}" \
            | head -n 1 || true
        )"
        if [ "${matching_tag}" = "${base_hash_tag}" ]; then
          include_base=0
          BASE_REBUILT=0
          BASE_REBUILD_REASON="base-input-hash-hit:${BASE_INPUT_HASH}"
        else
          include_base=1
          BASE_REBUILT=1
          BASE_REBUILD_REASON="base-input-hash-miss:${BASE_INPUT_HASH}"
        fi
      fi
    else
      include_base=0
      BASE_REBUILT=0
      BASE_REBUILD_REASON="base-not-required"
    fi

    if [ "${include_base}" = "1" ]; then build_services+=(base); fi
    if [ "${do_frontend}" = "1" ]; then build_services+=(frontend); fi
    if [ "${do_enrichment}" = "1" ]; then build_services+=(enrichment); fi
    if [ "${do_admin}" = "1" ]; then build_services+=(admin); fi

    if [ ${#build_services[@]} -eq 0 ]; then
      BASE_REBUILT=0
      BASE_REBUILD_REASON="no-selected-services"
      echo "No services selected for Cloud Build; skipping image build."
    else
      build_services_csv="$(IFS=,; echo "${build_services[*]}")"
      if [ -z "${BASE_INPUT_HASH}" ]; then
        BASE_INPUT_HASH="manual"
      fi
      echo "  base_rebuilt: ${BASE_REBUILT}"
      echo "  base_reason: ${BASE_REBUILD_REASON}"
      echo "  base_input_hash: ${BASE_INPUT_HASH}"
      "${ROOT_DIR}/platform/infra/scripts/cloudbuild_build.sh" \
        --image-tag "${IMAGE_TAG}" \
        --services "${build_services_csv}" \
        --project "${PROJECT_ID}" \
        --region "${REGION}" \
        --base-input-hash "${BASE_INPUT_HASH}"
    fi
  elif [ "${SKIP_BUILD}" = "1" ]; then
    export SKIP_BUILD=1
    BASE_REBUILT=0
    BASE_REBUILD_REASON="build-skipped"
  fi

  if [ "${SKIP_TOFU}" = "0" ] && [ "${service_image_overrides_written}" = "0" ]; then
    write_service_image_overrides
    service_image_overrides_written=1
  fi

  if [ "$SKIP_TOFU" = "0" ]; then
    echo ""
    echo "Applying OpenTofu for ${ENVIRONMENT}..."
    "${ROOT_DIR}/platform/infra/scripts/tf.sh" "${ENVIRONMENT}" apply -auto-approve
  fi

  if [ "$SKIP_DEPLOY" = "0" ]; then
    if [ "${NOOP_DEPLOY_CHECK}" = "1" ]; then
      if [ "${do_frontend}" = "1" ] && service_matches_release_state "${FRONTEND_SERVICE}" "${FRONTEND_IMAGE_NAME}" "${FRONTEND_SA}" "${FRONTEND_DRIFT_SPEC}"; then
        do_frontend=0
        echo "Skipping frontend deploy: image and runtime config already match."
      fi
      if [ "${do_enrichment}" = "1" ] && service_matches_release_state "${ENRICHMENT_SERVICE}" "${ENRICHMENT_IMAGE_NAME}" "${ENRICHMENT_SA}" "${ENRICHMENT_DRIFT_SPEC}"; then
        do_enrichment=0
        echo "Skipping enrichment deploy: image and runtime config already match."
      fi
      if [ "${do_admin}" = "1" ] && service_matches_release_state "${ADMIN_ANALYTICS_SERVICE}" "${ADMIN_ANALYTICS_IMAGE_NAME}" "${ADMIN_ANALYTICS_SA}" "${ADMIN_DRIFT_SPEC}"; then
        do_admin=0
        echo "Skipping admin deploy: image and runtime config already match."
      fi
    fi

    echo ""
    if [ "$SKIP_PREFLIGHT" = "0" ]; then
      local preflight_args=()
      if [ "${do_frontend}" = "1" ]; then preflight_args+=(--frontend); fi
      if [ "${do_enrichment}" = "1" ]; then preflight_args+=(--enrichment); fi
      if [ "${do_admin}" = "1" ]; then preflight_args+=(--admin-analytics); fi
      echo "Running preflight..."
      if [ ${#preflight_args[@]} -gt 0 ]; then
        "${ROOT_DIR}/platform/infra/deploy/scripts/preflight.sh" "${preflight_args[@]}"
      else
        echo "No services selected; skipping preflight."
      fi
      export SKIP_PREFLIGHT=1
    fi

    echo "Deploying services..."
    local deploy_args=()
    if [ "${do_enrichment}" = "1" ]; then deploy_args+=(--enrichment); fi
    if [ "${do_frontend}" = "1" ]; then deploy_args+=(--frontend); fi
    if [ "${do_admin}" = "1" ]; then deploy_args+=(--admin-analytics); fi
    if [ ${#deploy_args[@]} -gt 0 ]; then
      "${ROOT_DIR}/platform/infra/deploy/scripts/gcp.sh" "${deploy_args[@]}"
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
    local pids=()
    local pid=""
    if [ "${do_enrichment}" = "1" ]; then
      promote_service_to_latest "$ENRICHMENT_SERVICE" &
      pids+=("$!")
    fi
    if [ "${do_frontend}" = "1" ]; then
      promote_service_to_latest "$FRONTEND_SERVICE" &
      pids+=("$!")
    fi
    if [ "${do_admin}" = "1" ]; then
      promote_service_to_latest "$ADMIN_ANALYTICS_SERVICE" &
      pids+=("$!")
    fi
    for pid in "${pids[@]}"; do
      wait "$pid"
    done
  fi

  if [ "$SKIP_DEPLOY" = "0" ]; then
    echo ""
    echo "Running runtime drift check..."
    if ! run_runtime_drift_check \
      --project "${PROJECT_ID}" \
      --region "${REGION}" \
      --check "${do_frontend}${FRONTEND_DRIFT_SPEC:1}" \
      --check "${do_enrichment}${ENRICHMENT_DRIFT_SPEC:1}" \
      --check "${do_admin}${ADMIN_DRIFT_SPEC:1}"; then
      echo "Warning: Runtime drift check detected differences (non-fatal); investigate manually." >&2
    fi
  fi

  if [ "${PRUNE_ARTIFACT_REGISTRY}" = "1" ]; then
    local prune_keep_count="${PRUNE_ARTIFACT_KEEP_COUNT:-10}"
    echo ""
    echo "Pruning Artifact Registry versions (repo=${ARTIFACT_REPOSITORY_ID}, keep-count=${prune_keep_count})..."
    if ! "${ROOT_DIR}/platform/infra/scripts/prune_artifact_registry.sh" \
      --project "${PROJECT_ID}" \
      --location "${REGION}" \
      --repo "${ARTIFACT_REPOSITORY_ID}" \
      --keep-count "${prune_keep_count}"; then
      echo "Warning: Artifact Registry prune failed (non-fatal); release itself succeeded." >&2
    fi
  fi

  export RELEASE_BASE_REBUILT="${BASE_REBUILT}"
  export RELEASE_BASE_REBUILD_REASON="${BASE_REBUILD_REASON}"
  export RELEASE_BASE_INPUT_HASH="${BASE_INPUT_HASH}"

  echo ""
  echo "Release flow completed."
}
