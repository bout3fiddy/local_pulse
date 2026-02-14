#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"

if [ "${ALLOW_IMPERATIVE_INFRA:-0}" != "1" ]; then
    echo "❌ Deprecated: service accounts and IAM are managed by Terraform."
    echo "Run: ./infra/scripts/tf.sh <env> apply"
    echo "Set ALLOW_IMPERATIVE_INFRA=1 only for emergency legacy workflows."
    exit 1
fi

echo "Setting up dedicated service accounts for Local Pulse..."
echo "Project: ${PROJECT_ID}"
echo ""

create_service_account() {
    local sa_name="$1"
    local display_name="$2"
    local sa_email="${sa_name}@${PROJECT_ID}.iam.gserviceaccount.com"

    if gcloud iam service-accounts describe "$sa_email" --project="$PROJECT_ID" &>/dev/null; then
        echo "✓ ${sa_name} already exists"
    else
        echo "Creating ${sa_name}..."
        gcloud iam service-accounts create "$sa_name" \
            --display-name="$display_name" \
            --project="$PROJECT_ID"
        echo "✓ Created ${sa_name}"
    fi
}

grant_role() {
    local sa_email="$1"
    local role="$2"

    gcloud projects add-iam-policy-binding "$PROJECT_ID" \
        --member="serviceAccount:${sa_email}" \
        --role="$role" \
        --quiet &>/dev/null || true
}

echo "Creating service accounts..."
create_service_account "frontend-sa" "Frontend Service"
create_service_account "seo-site-sa" "SEO Site Service"
create_service_account "admin-analytics-sa" "Admin Analytics Service"
create_service_account "ingestion-sa" "Ingestion API Service"
create_service_account "enrichment-sa" "Enrichment Worker Service"
create_service_account "model-service-sa" "Model Service"

echo ""
echo "Granting minimal permissions..."

FRONTEND_EMAIL="frontend-sa@${PROJECT_ID}.iam.gserviceaccount.com"
grant_role "$FRONTEND_EMAIL" "roles/secretmanager.secretAccessor"
echo "✓ frontend-sa: Secret Manager access"

SEO_SITE_EMAIL="seo-site-sa@${PROJECT_ID}.iam.gserviceaccount.com"
grant_role "$SEO_SITE_EMAIL" "roles/secretmanager.secretAccessor"
echo "✓ seo-site-sa: Secret Manager access"

ADMIN_ANALYTICS_EMAIL="admin-analytics-sa@${PROJECT_ID}.iam.gserviceaccount.com"
grant_role "$ADMIN_ANALYTICS_EMAIL" "roles/secretmanager.secretAccessor"
echo "✓ admin-analytics-sa: Secret Manager access"

INGESTION_EMAIL="ingestion-sa@${PROJECT_ID}.iam.gserviceaccount.com"
grant_role "$INGESTION_EMAIL" "roles/secretmanager.secretAccessor"
grant_role "$INGESTION_EMAIL" "roles/storage.objectCreator"
grant_role "$INGESTION_EMAIL" "roles/pubsub.publisher"
echo "✓ ingestion-sa: Secret Manager, Storage, Pub/Sub access"

ENRICHMENT_EMAIL="enrichment-sa@${PROJECT_ID}.iam.gserviceaccount.com"
grant_role "$ENRICHMENT_EMAIL" "roles/secretmanager.secretAccessor"
grant_role "$ENRICHMENT_EMAIL" "roles/storage.objectViewer"
echo "✓ enrichment-sa: Secret Manager, Storage read access"

MODEL_EMAIL="model-service-sa@${PROJECT_ID}.iam.gserviceaccount.com"
grant_role "$MODEL_EMAIL" "roles/secretmanager.secretAccessor"
echo "✓ model-service-sa: Secret Manager access"

echo ""
echo "Setting up service-to-service IAM bindings..."

gcloud run services add-iam-policy-binding "${MODEL_SERVICE}" \
    --member="serviceAccount:${INGESTION_EMAIL}" \
    --role="roles/run.invoker" \
    --region="${REGION}" \
    --project="${PROJECT_ID}" \
    --quiet 2>/dev/null || echo "Note: model-service may not exist yet"

gcloud run services add-iam-policy-binding "${ENRICHMENT_SERVICE}" \
    --member="serviceAccount:${INGESTION_EMAIL}" \
    --role="roles/run.invoker" \
    --region="${REGION}" \
    --project="${PROJECT_ID}" \
    --quiet 2>/dev/null || echo "Note: enrichment-worker may not exist yet"

echo ""
echo "✅ Service accounts configured!"
echo ""
echo "Service accounts created:"
echo "  - frontend-sa@${PROJECT_ID}.iam.gserviceaccount.com"
echo "  - seo-site-sa@${PROJECT_ID}.iam.gserviceaccount.com"
echo "  - admin-analytics-sa@${PROJECT_ID}.iam.gserviceaccount.com"
echo "  - ingestion-sa@${PROJECT_ID}.iam.gserviceaccount.com"
echo "  - enrichment-sa@${PROJECT_ID}.iam.gserviceaccount.com"
echo "  - model-service-sa@${PROJECT_ID}.iam.gserviceaccount.com"
echo ""
echo "Now redeploy services to use the new service accounts:"
echo "  ./infra/deploy/scripts/frontend.sh"
echo "  ./infra/deploy/scripts/seo_site.sh"
echo "  ./infra/deploy/scripts/admin_analytics.sh"
echo "  ./infra/deploy/scripts/ingestion.sh"
echo "  ./infra/deploy/scripts/enrichment.sh"
echo "  ./infra/deploy/scripts/model_service.sh"
