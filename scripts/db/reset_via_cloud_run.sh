#!/bin/bash
# Reset enrichment data by running SQL in Cloud Run environment

set -e

PROJECT_ID="localpulse-469114"
REGION="europe-west1"

echo "🔄 Resetting enrichment data in Cloud SQL..."

# Create a temporary Cloud Run job that connects to Cloud SQL and runs the reset
gcloud run jobs create enrichment-reset \
  --image=gcr.io/google.com/cloudsdktool/google-cloud-cli:slim \
  --region=$REGION \
  --project=$PROJECT_ID \
  --set-cloudsql-instances=localpulse-469114:europe-west1:de-onderbuik-db \
  --set-secrets=DATABASE_URL=DATABASE_URL:latest \
  --command="/bin/bash" \
  --args="-c" \
  --args="apt-get update && apt-get install -y postgresql-client && psql \$DATABASE_URL -c 'DELETE FROM entities; DELETE FROM events; DELETE FROM enrichment_cache; UPDATE posters SET status = '\"'\"'pending_enrichment'\"'\"', enriched_at = NULL, failed_reason = NULL WHERE status = '\"'\"'enriched'\"'\"'; SELECT COUNT(*) as pending FROM posters WHERE status = '\"'\"'pending_enrichment'\"'\"';'" \
  --execute-now \
  --wait

echo "✅ Enrichment data reset complete"

