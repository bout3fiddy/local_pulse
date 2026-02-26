#!/usr/bin/env bash
set -euo pipefail

DEFAULT_PROJECT="localpulse-469114"
DEFAULT_REGION="europe-west1"
DEFAULT_SERVICE_NAME="enrichment-worker"
DEFAULT_TOPIC_NAME="poster-enrichment"

usage() {
  cat <<'USAGE'
Usage:
  platform/infra/deploy/scripts/reenrich_poster.sh --poster-id <uuid> [options]

Options:
  --project <id>          GCP project ID (default: localpulse-469114)
  --region <region>       Cloud Run region (default: europe-west1)
  --service <name>        Cloud Run service name (default: enrichment-worker)
  --topic <name>          Pub/Sub topic name (default: poster-enrichment)
  --reset-db              Attempt DB reset via psql (requires SUPABASE_DATABASE_URL_PROD or SUPABASE_DATABASE_URL)
  --skip-sub-update        Skip Pub/Sub subscription push endpoint update
  --skip-publish           Skip publishing the poster_id message
  -h, --help               Show this help
USAGE
}

PROJECT_ID="$DEFAULT_PROJECT"
REGION="$DEFAULT_REGION"
SERVICE_NAME="$DEFAULT_SERVICE_NAME"
TOPIC_NAME="$DEFAULT_TOPIC_NAME"
POSTER_ID=""
RESET_DB=false
SKIP_SUB_UPDATE=false
SKIP_PUBLISH=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --poster-id)
      POSTER_ID="${2:-}"
      shift 2
      ;;
    --project)
      PROJECT_ID="${2:-}"
      shift 2
      ;;
    --region)
      REGION="${2:-}"
      shift 2
      ;;
    --service)
      SERVICE_NAME="${2:-}"
      shift 2
      ;;
    --topic)
      TOPIC_NAME="${2:-}"
      shift 2
      ;;
    --reset-db)
      RESET_DB=true
      shift
      ;;
    --skip-sub-update)
      SKIP_SUB_UPDATE=true
      shift
      ;;
    --skip-publish)
      SKIP_PUBLISH=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1"
      usage
      exit 1
      ;;
  esac
done

if [[ -z "$POSTER_ID" ]]; then
  echo "Missing --poster-id"
  usage
  exit 1
fi

if ! command -v gcloud >/dev/null 2>&1; then
  echo "gcloud is required but not found in PATH."
  exit 1
fi

print_reset_sql() {
  cat <<SQL
UPDATE posters
SET status = 'pending_enrichment',
    enriched_at = NULL,
    failed_reason = NULL,
    updated_at = NOW()
WHERE poster_id = '${POSTER_ID}';
SQL
}

if [[ "$RESET_DB" == "true" ]]; then
  if ! command -v psql >/dev/null 2>&1; then
    echo "psql not found. Run this SQL manually in Supabase:"
    print_reset_sql
  else
    DB_URL="${SUPABASE_DATABASE_URL_PROD:-${SUPABASE_DATABASE_URL:-}}"
    if [[ -z "$DB_URL" ]]; then
      echo "SUPABASE_DATABASE_URL_PROD or SUPABASE_DATABASE_URL not set."
      echo "Run this SQL manually in Supabase:"
      print_reset_sql
    else
      psql "$DB_URL" -v ON_ERROR_STOP=1 -c "$(print_reset_sql)"
    fi
  fi
fi

SERVICE_URL="$(gcloud run services describe "$SERVICE_NAME" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --format="value(status.url)")"

if [[ -z "$SERVICE_URL" ]]; then
  echo "Failed to resolve Cloud Run service URL for ${SERVICE_NAME}."
  exit 1
fi

if [[ "$SKIP_SUB_UPDATE" == "false" ]]; then
  SUBSCRIPTIONS="$(gcloud pubsub subscriptions list \
    --project "$PROJECT_ID" \
    --filter="topic:${TOPIC_NAME}" \
    --format="value(name)")"

  if [[ -z "$SUBSCRIPTIONS" ]]; then
    echo "No subscriptions found for topic ${TOPIC_NAME}."
  else
    while IFS= read -r SUB; do
      [[ -z "$SUB" ]] && continue
      NAME="${SUB##*/}"
      gcloud pubsub subscriptions update "$NAME" \
        --project "$PROJECT_ID" \
        --push-endpoint="${SERVICE_URL}/pubsub-push"
    done <<< "$SUBSCRIPTIONS"
  fi
fi

if [[ "$SKIP_PUBLISH" == "false" ]]; then
  gcloud pubsub topics publish "$TOPIC_NAME" \
    --project "$PROJECT_ID" \
    --message "" \
    --attribute "poster_id=${POSTER_ID}"
fi

cat <<EOF
Done.
Next: check logs
  gcloud run services logs read ${SERVICE_NAME} \\
    --project ${PROJECT_ID} \\
    --region ${REGION} \\
    --limit 200 \\
    --filter='textPayload:"${POSTER_ID}"'
EOF
