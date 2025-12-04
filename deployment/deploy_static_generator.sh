#!/bin/bash
# Deploy Static Site Generator as Cloud Run Job
# Optionally triggers the job and invalidates CDN cache

set -e

PROJECT_ID="localpulse-469114"
JOB_NAME="static-site-generator"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${JOB_NAME}:latest"
TOPIC_NAME="site-rebuild"
URL_MAP_NAME="localpulse-static-url-map"

# Parse command line arguments
TRIGGER_JOB=false
INVALIDATE_CACHE=false

while [[ $# -gt 0 ]]; do
    case $1 in
        --trigger)
            TRIGGER_JOB=true
            shift
            ;;
        --invalidate-cache)
            INVALIDATE_CACHE=true
            shift
            ;;
        --trigger-and-invalidate)
            TRIGGER_JOB=true
            INVALIDATE_CACHE=true
            shift
            ;;
        *)
            echo "Unknown option: $1"
            echo "Usage: $0 [--trigger] [--invalidate-cache] [--trigger-and-invalidate]"
            exit 1
            ;;
    esac
done

echo "🔨 Building and deploying Static Site Generator..."

# Build and push image (explicitly for linux/amd64 platform for Cloud Run)
docker buildx build --platform linux/amd64 -t ${IMAGE_NAME} -f deployment/Dockerfile.static_generator . --push

echo "🚀 Deploying Cloud Run Job..."

# Create Pub/Sub topic if it doesn't exist
echo "📨 Checking Pub/Sub topic..."
gcloud pubsub topics describe ${TOPIC_NAME} --project=${PROJECT_ID} 2>/dev/null || \
    gcloud pubsub topics create ${TOPIC_NAME} --project=${PROJECT_ID}

# Deploy Cloud Run Job
gcloud run jobs deploy ${JOB_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --set-secrets="DATABASE_URL=DATABASE_URL:latest" \
  --set-env-vars="GCS_BUCKET_NAME=localpulse-posters" \
  --set-env-vars="STATIC_SITE_BUCKET=localpulse-static" \
  --set-env-vars="USE_CLOUD_SQL_PROXY=false" \
  --set-env-vars="PROJECT_ID=${PROJECT_ID}" \
  --set-cloudsql-instances localpulse-469114:europe-west1:de-onderbuik-db \
  --memory 512Mi \
  --cpu 1 \
  --task-timeout 300 \
  --max-retries 1 \
  --project=${PROJECT_ID}

echo "✅ Static Site Generator Job deployed!"
echo "   Job name: ${JOB_NAME}"
echo "   Region: ${REGION}"

# Optionally trigger the job
if [ "$TRIGGER_JOB" = true ]; then
    echo ""
    echo "🚀 Triggering static site generation..."
    echo "   Waiting for completion (this may take a few minutes)..."
    
    EXECUTION_OUTPUT=$(gcloud run jobs execute ${JOB_NAME} \
        --region=${REGION} \
        --project=${PROJECT_ID} \
        --wait 2>&1)
    
    EXECUTION_NAME=$(echo "$EXECUTION_OUTPUT" | grep -oP 'Execution \[\K[^\]]+' || echo "")
    
    if [ -n "$EXECUTION_NAME" ]; then
        echo "✅ Site generation completed: ${EXECUTION_NAME}"
    else
        echo "✅ Site generation completed"
    fi
fi

# Optionally invalidate CDN cache
if [ "$INVALIDATE_CACHE" = true ]; then
    echo ""
    echo "🔄 Invalidating CDN cache..."
    gcloud compute url-maps invalidate-cdn-cache ${URL_MAP_NAME} \
        --path="/*" \
        --project=${PROJECT_ID} > /dev/null 2>&1
    echo "✅ CDN cache invalidated for all paths"
fi

echo ""
echo "📝 Next steps:"
echo "   1. Deploy the Pub/Sub bridge service: ./deployment/deploy_pubsub_bridge.sh"
echo "   2. Create Pub/Sub push subscription pointing to bridge service"
echo "   3. Or manually trigger: gcloud run jobs execute ${JOB_NAME} --region=${REGION} --project=${PROJECT_ID}"
if [ "$INVALIDATE_CACHE" = false ]; then
    echo "   4. Invalidate CDN cache: gcloud compute url-maps invalidate-cdn-cache ${URL_MAP_NAME} --path='/*' --project=${PROJECT_ID}"
fi

# Cleanup: Remove local images since they're already in GCR
echo ""
echo "🧹 Cleaning up local Docker images..."
docker image prune -af --filter "label!=keep"
docker builder prune -f

