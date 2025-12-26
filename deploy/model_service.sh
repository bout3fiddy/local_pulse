#!/bin/bash
# Deploy Model Service to Cloud Run
# Heavy ML processing with MobileNetV3 Large

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="model-service"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "Building and deploying Model Service..."
echo "   This contains MobileNetV3 Large (~21MB model)"
echo "   Build may take 5-10 minutes due to torch/torchvision"

# Build and push image
docker buildx build --platform linux/amd64 -t ${IMAGE_NAME} -f deploy/Dockerfile.model_service . --push --provenance=false

echo "Deploying to Cloud Run..."

# Deploy to Cloud Run
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --no-allow-unauthenticated \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest" \
  --set-env-vars="SIMILARITY_THRESHOLD=0.90,TOP_N_SIMILAR=5,MODEL_NAME=mobilenet_v3_large,EMBEDDING_DIM=960" \
  --memory 2Gi \
  --cpu 2 \
  --timeout 60 \
  --min-instances 0 \
  --max-instances 5 \
  --cpu-boost \
  --project=${PROJECT_ID}

# Get the service URL
SERVICE_URL=$(gcloud run services describe ${SERVICE_NAME} --region=${REGION} --project=${PROJECT_ID} --format='value(status.url)')

echo ""
echo "Model Service deployed!"
echo "   URL: ${SERVICE_URL}"
echo ""

# Add IAM invoker permission for ingestion service to call model service
echo "Adding IAM invoker permissions..."
INGESTION_SA="940133235587-compute@developer.gserviceaccount.com"
gcloud run services add-iam-policy-binding ${SERVICE_NAME} \
  --member="serviceAccount:${INGESTION_SA}" \
  --role="roles/run.invoker" \
  --region=${REGION} \
  --project=${PROJECT_ID} \
  --quiet || echo "Note: IAM binding may already exist"

echo ""
echo "IMPORTANT: Update ingestion deployment with MODEL_SERVICE_URL:"
echo "   MODEL_SERVICE_URL=${SERVICE_URL}"
echo ""
echo "To add to Secret Manager:"
echo "   echo -n '${SERVICE_URL}' | gcloud secrets create MODEL_SERVICE_URL --data-file=- --project=${PROJECT_ID}"
echo "   OR to update existing:"
echo "   echo -n '${SERVICE_URL}' | gcloud secrets versions add MODEL_SERVICE_URL --data-file=- --project=${PROJECT_ID}"

# Cleanup local Docker resources to reclaim disk space
echo "🧹 Cleaning up local Docker resources..."
docker image prune -af --filter "label!=keep"
docker builder prune -af  # --all flag removes ALL unused build cache, not just dangling
