#!/bin/bash
# Deploy Vision Worker to Google Cloud Run
# Stage 2 of Three-Stage Pipeline

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}=======================================${NC}"
echo -e "${BLUE}  Vision Worker Deployment${NC}"
echo -e "${BLUE}=======================================${NC}"
echo ""

# Configuration
PROJECT_ID="localpulse-469114"
REGION="europe-west1"
SERVICE_NAME="vision-worker"
IMAGE_NAME="europe-west1-docker.pkg.dev/${PROJECT_ID}/localpulse/vision:latest"

# Check required environment variables
if [ -z "$VISION_MODEL" ]; then
    export VISION_MODEL="google/gemini-2.5-flash-lite-preview-09-2025"
    echo -e "${YELLOW}⚠️  VISION_MODEL not set, using default: ${VISION_MODEL}${NC}"
fi

if [ -z "$PROMPT_VERSION" ]; then
    export PROMPT_VERSION="v1"
    echo -e "${YELLOW}⚠️  PROMPT_VERSION not set, using default: ${PROMPT_VERSION}${NC}"
fi

echo -e "${GREEN}Configuration:${NC}"
echo "  Project ID: ${PROJECT_ID}"
echo "  Region: ${REGION}"
echo "  Service: ${SERVICE_NAME}"
echo "  Vision Model: ${VISION_MODEL}"
echo "  Prompt Version: ${PROMPT_VERSION}"
echo ""

# Build Docker image
echo -e "${BLUE}📦 Building Docker image...${NC}"
docker build --platform linux/amd64 -f deployment/Dockerfile.vision -t vision-worker .

if [ $? -ne 0 ]; then
    echo -e "${RED}❌ Docker build failed${NC}"
    exit 1
fi

echo -e "${GREEN}✅ Docker image built successfully${NC}"
echo ""

# Tag image
echo -e "${BLUE}🏷️  Tagging image...${NC}"
docker tag vision-worker ${IMAGE_NAME}

# Push to Artifact Registry
echo -e "${BLUE}📤 Pushing to Artifact Registry...${NC}"
docker push ${IMAGE_NAME}

if [ $? -ne 0 ]; then
    echo -e "${RED}❌ Docker push failed${NC}"
    exit 1
fi

echo -e "${GREEN}✅ Image pushed successfully${NC}"
echo ""

# Deploy to Cloud Run
echo -e "${BLUE}🚀 Deploying to Cloud Run...${NC}"
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --platform managed \
  --project ${PROJECT_ID} \
  --cpu 1 \
  --memory 2Gi \
  --timeout 300 \
  --min-instances 0 \
  --max-instances 5 \
  --add-cloudsql-instances localpulse-469114:europe-west1:de-onderbuik-db \
  --set-env-vars="VISION_MODEL=${VISION_MODEL},PROMPT_VERSION=${PROMPT_VERSION},GCS_BUCKET=localpulse-posters,ENRICHMENT_WORKER_URL=https://enrichment-worker-adwymjh2pa-ew.a.run.app" \
  --set-secrets=DATABASE_URL=DATABASE_URL:latest,OPENROUTER_API_KEY=OPENROUTER_API_KEY:latest,BATCH_SIZE=BATCH_SIZE:latest \
  --allow-unauthenticated

if [ $? -ne 0 ]; then
    echo -e "${RED}❌ Cloud Run deployment failed${NC}"
    exit 1
fi

echo ""
echo -e "${GREEN}✅ Vision worker deployed successfully!${NC}"
echo ""

# Get service URL
SERVICE_URL=$(gcloud run services describe ${SERVICE_NAME} \
  --region ${REGION} \
  --project ${PROJECT_ID} \
  --format 'value(status.url)')

echo -e "${GREEN}Service URL:${NC} ${SERVICE_URL}"
echo ""

# Test health endpoint
echo -e "${BLUE}🔍 Testing health endpoint...${NC}"
sleep 5  # Wait for service to be ready

HEALTH_RESPONSE=$(curl -s "${SERVICE_URL}/health")
echo "Health check response: ${HEALTH_RESPONSE}"
echo ""

echo -e "${GREEN}=======================================${NC}"
echo -e "${GREEN}  Deployment Complete!${NC}"
echo -e "${GREEN}=======================================${NC}"
echo ""
echo "Next steps:"
echo "  1. Test vision processing:"
echo "     curl -X POST ${SERVICE_URL}/process"
echo ""
echo "  2. Check logs:"
echo "     gcloud logging read \"resource.labels.service_name=${SERVICE_NAME}\" --limit=50"
echo ""

