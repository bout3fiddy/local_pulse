#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"

if [ "${ALLOW_IMPERATIVE_INFRA:-0}" != "1" ]; then
    echo "❌ Deprecated: Pub/Sub infrastructure is managed by Terraform."
    echo "Run: ./platform/infra/scripts/tf.sh <env> apply"
    echo "Set ALLOW_IMPERATIVE_INFRA=1 only for emergency legacy workflows."
    exit 1
fi

TOPIC_NAME="${ENRICHMENT_TOPIC:-poster-enrichment}"
SUBSCRIPTION_NAME="${PUBSUB_SUBSCRIPTION:-poster-enrichment-push}"
PUSH_SA_NAME="${PUBSUB_PUSH_SA_NAME:-pubsub-push-sa}"
PUSH_SA_EMAIL="${PUSH_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

active_account=$(gcloud auth list --filter="status:ACTIVE" --format="value(account)" | head -n 1)
if [ -z "$active_account" ]; then
    echo "❌ No active gcloud account. Run: gcloud auth login"
    exit 1
fi

echo "Configuring Pub/Sub for enrichment..."
echo "Project: ${PROJECT_ID}"
echo "Region: ${REGION}"
echo "Topic: ${TOPIC_NAME}"
echo "Subscription: ${SUBSCRIPTION_NAME}"
echo "Push SA: ${PUSH_SA_EMAIL}"

gcloud services enable pubsub.googleapis.com >/dev/null

ENRICHMENT_URL=$(gcloud run services describe "${ENRICHMENT_SERVICE}" \
    --region="${REGION}" \
    --project="${PROJECT_ID}" \
    --format="value(status.url)")

if [ -z "$ENRICHMENT_URL" ]; then
    echo "❌ Enrichment service URL not found. Deploy enrichment first."
    exit 1
fi

if ! gcloud iam service-accounts describe "$PUSH_SA_EMAIL" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud iam service-accounts create "$PUSH_SA_NAME" \
        --display-name="Pub/Sub push invoker" \
        --project="$PROJECT_ID"
fi

gcloud run services add-iam-policy-binding "${ENRICHMENT_SERVICE}" \
    --member="serviceAccount:${PUSH_SA_EMAIL}" \
    --role="roles/run.invoker" \
    --region="${REGION}" \
    --project="${PROJECT_ID}" \
    --quiet || echo "Note: invoker binding may already exist"

if ! gcloud pubsub topics describe "$TOPIC_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud pubsub topics create "$TOPIC_NAME" --project="$PROJECT_ID"
fi

if ! gcloud pubsub subscriptions describe "$SUBSCRIPTION_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud pubsub subscriptions create "$SUBSCRIPTION_NAME" \
        --topic="$TOPIC_NAME" \
        --push-endpoint="${ENRICHMENT_URL}/pubsub-push" \
        --push-auth-service-account="${PUSH_SA_EMAIL}" \
        --push-auth-token-audience="${ENRICHMENT_URL}" \
        --project="$PROJECT_ID"
fi

gcloud run services update "${ENRICHMENT_SERVICE}" \
    --region="${REGION}" \
    --project="${PROJECT_ID}" \
    --update-env-vars="PUBSUB_SERVICE_ACCOUNT_EMAIL=${PUSH_SA_EMAIL},PUBSUB_AUDIENCE=${ENRICHMENT_URL}"

echo ""
echo "✅ Pub/Sub configured."
echo "Topic: ${TOPIC_NAME}"
echo "Push subscription: ${SUBSCRIPTION_NAME}"
echo "Enrichment endpoint: ${ENRICHMENT_URL}/pubsub-push"
