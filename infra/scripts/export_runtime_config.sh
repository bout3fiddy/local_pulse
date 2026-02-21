#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./infra/scripts/export_runtime_config.sh [options]

Options:
  --environment <name>      Environment label (default: prod)
  --project <project_id>    GCP project ID (default: active gcloud project)
  --region <region>         Cloud Run region (default: active gcloud run/region)
  --service-prefix <value>  Prefix prepended to service names (default: "")
  --output-dir <path>       Output directory (default: infra/generated/<environment>)
  -h, --help                Show this help

This script discovers currently deployed Cloud Run env vars + secret refs and
emits:
  - runtime-config.json (full per-service export)
  - terraform.discovered.auto.tfvars.json (starter tfvars mapping)
EOF
}

ENVIRONMENT="prod"
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || true)}"
REGION="${REGION:-$(gcloud config get-value run/region 2>/dev/null || true)}"
SERVICE_PREFIX="${SERVICE_PREFIX:-}"
OUTPUT_DIR=""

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
    --output-dir)
      OUTPUT_DIR="$2"
      shift 2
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

if [ -z "$PROJECT_ID" ] || [ "$PROJECT_ID" = "(unset)" ]; then
  echo "PROJECT_ID is required. Use --project or set gcloud active project."
  exit 1
fi

if [ -z "$REGION" ] || [ "$REGION" = "(unset)" ]; then
  echo "REGION is required. Use --region or set gcloud run/region."
  exit 1
fi

if [ -z "$OUTPUT_DIR" ]; then
  OUTPUT_DIR="infra/generated/${ENVIRONMENT}"
fi

mkdir -p "$OUTPUT_DIR"

declare -a SERVICES=(
  "frontend"
  "ingestion-api"
  "enrichment-worker"
  "model-service"
  "mcp-service"
  "admin-analytics"
)

runtime_json="$(jq -n \
  --arg env "$ENVIRONMENT" \
  --arg project "$PROJECT_ID" \
  --arg region "$REGION" \
  --arg prefix "$SERVICE_PREFIX" \
  '{environment:$env, project_id:$project, region:$region, service_prefix:$prefix, services:{}}'
)"

secret_versions="{}"
service_images="{}"
admin_env_vars="{}"

logical_key_for_service() {
  case "$1" in
    frontend) echo "frontend" ;;
    ingestion-api) echo "ingestion" ;;
    enrichment-worker) echo "enrichment" ;;
    model-service) echo "model" ;;
    mcp-service) echo "mcp" ;;
    admin-analytics) echo "admin" ;;
    *)
      echo ""
      ;;
  esac
}

for base_service in "${SERVICES[@]}"; do
  logical_key="$(logical_key_for_service "$base_service")"
  service_name="${SERVICE_PREFIX}${base_service}"

  echo "Inspecting ${service_name}..."
  if ! service_json="$(gcloud run services describe "$service_name" \
    --project "$PROJECT_ID" \
    --region "$REGION" \
    --format json 2>/dev/null)"; then
    echo "  -> service not found, skipping"
    continue
  fi

  service_account="$(
    jq -r '.spec.template.spec.serviceAccountName // .template.serviceAccount // ""' <<<"$service_json"
  )"
  image="$(
    jq -r '.spec.template.spec.containers[0].image // .template.containers[0].image // ""' <<<"$service_json"
  )"
  plain_env="$(
    jq '[
      (.spec.template.spec.containers[0].env // .template.containers[0].env // [])[]?
      | select(.name != null)
      | select(.value != null)
      | {key: .name, value: .value}
    ] | from_entries' <<<"$service_json"
  )"
  secret_env="$(
    jq '[
      (.spec.template.spec.containers[0].env // .template.containers[0].env // [])[]?
      | select(.name != null)
      | {
          name: .name,
          secret: (.valueFrom.secretKeyRef.name // .valueSource.secretKeyRef.secret // ""),
          version: (.valueFrom.secretKeyRef.key // .valueSource.secretKeyRef.version // "latest")
        }
      | select(.secret != "")
      | {key: .name, value: {secret: .secret, version: .version}}
    ] | from_entries' <<<"$service_json"
  )"

  runtime_json="$(
    jq \
      --arg service_key "$logical_key" \
      --arg service_name "$service_name" \
      --arg service_account "$service_account" \
      --arg image "$image" \
      --argjson plain_env "$plain_env" \
      --argjson secret_env "$secret_env" \
      '.services[$service_key] = {
        cloud_run_service: $service_name,
        service_account: $service_account,
        image: $image,
        plain_env: $plain_env,
        secret_env: $secret_env
      }' <<<"$runtime_json"
  )"

  if [ -n "$image" ]; then
    service_images="$(jq --arg key "$logical_key" --arg image "$image" '.[$key] = $image' <<<"$service_images")"
  fi

  secret_versions="$(
    jq --argjson secrets "$secret_env" '
      reduce ($secrets | to_entries[]) as $item (.;
        .[$item.value.secret] = $item.value.version
      )' <<<"$secret_versions"
  )"

  if [ "$base_service" = "admin-analytics" ]; then
    admin_env_vars="$(
      jq 'to_entries
        | map(select(.key != "ADMIN_ANALYTICS_DIST_DIR"))
        | map(select(.key != "ANALYTICS_TIMEZONE"))
        | from_entries' <<<"$plain_env"
    )"
  fi
done

site_url="$(jq -r '.services.frontend.plain_env.SITE_URL // ""' <<<"$runtime_json")"
ingestion_topic="$(jq -r '.services.ingestion.plain_env.ENRICHMENT_TOPIC // ""' <<<"$runtime_json")"
pubsub_audience="$(jq -r '.services.enrichment.plain_env.PUBSUB_AUDIENCE // ""' <<<"$runtime_json")"
discovered_service_account_prefix="$SERVICE_PREFIX"
discovered_pubsub_push_service_account_id="pubsub-push-sa"

frontend_service_account="$(jq -r '.services.frontend.service_account // ""' <<<"$runtime_json")"
if [ -n "$frontend_service_account" ]; then
  frontend_account_id="${frontend_service_account%@*}"
  if [ "${frontend_account_id}" != "${frontend_service_account}" ] && [[ "${frontend_account_id}" == *frontend-sa ]]; then
    discovered_service_account_prefix="${frontend_account_id%frontend-sa}"
  fi
fi

pubsub_push_email="$(jq -r '.services.enrichment.plain_env.PUBSUB_SERVICE_ACCOUNT_EMAIL // ""' <<<"$runtime_json")"
if [ -n "$pubsub_push_email" ]; then
  pubsub_push_account_id="${pubsub_push_email%@*}"
  if [ "${pubsub_push_account_id}" != "${pubsub_push_email}" ] && [ "${pubsub_push_account_id#${discovered_service_account_prefix}}" != "${pubsub_push_account_id}" ]; then
    discovered_pubsub_push_service_account_id="${pubsub_push_account_id#${discovered_service_account_prefix}}"
  fi
fi

tfvars_json="$(jq -n \
  --arg project "$PROJECT_ID" \
  --arg region "$REGION" \
  --arg environment "$ENVIRONMENT" \
  --arg service_prefix "$SERVICE_PREFIX" \
  --arg service_account_prefix "$discovered_service_account_prefix" \
  --arg site_url "$site_url" \
  --arg enrichment_topic "$ingestion_topic" \
  --arg pubsub_audience "$pubsub_audience" \
  --arg pubsub_push_service_account_id "$discovered_pubsub_push_service_account_id" \
  --argjson service_images "$service_images" \
  --argjson secret_versions "$secret_versions" \
  --argjson admin_analytics_env_vars "$admin_env_vars" \
  '{
    project_id: $project,
    region: $region,
    environment: $environment,
    service_name_prefix: $service_prefix,
    service_account_prefix: $service_account_prefix,
    site_url: $site_url,
    enrichment_topic_name: $enrichment_topic,
    pubsub_audience: $pubsub_audience,
    pubsub_push_service_account_id: $pubsub_push_service_account_id,
    service_images: $service_images,
    secret_versions: $secret_versions,
    admin_analytics_env_vars: $admin_analytics_env_vars
  }'
)"

runtime_path="${OUTPUT_DIR}/runtime-config.json"
tfvars_path="${OUTPUT_DIR}/terraform.discovered.auto.tfvars.json"

printf '%s\n' "$runtime_json" | jq . >"$runtime_path"
printf '%s\n' "$tfvars_json" | jq . >"$tfvars_path"

echo ""
echo "Wrote:"
echo "  - ${runtime_path}"
echo "  - ${tfvars_path}"
