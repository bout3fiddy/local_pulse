#!/bin/bash
# Setup GCS Bucket + Cloud CDN + Load Balancer for Static Site Hosting

set -e

PROJECT_ID="localpulse-469114"
BUCKET_NAME="localpulse-static"
REGION="europe-west1"
DOMAIN="localpulse.nl"

echo "🏗️  Setting up static site hosting infrastructure..."

# Enable required APIs
echo "📡 Enabling required GCP APIs..."
gcloud services enable \
    storage-component.googleapis.com \
    compute.googleapis.com \
    cloudbuild.googleapis.com \
    --project=${PROJECT_ID}

# Create GCS bucket if it doesn't exist
echo "🪣 Creating GCS bucket..."
if gsutil ls -b gs://${BUCKET_NAME} 2>/dev/null; then
    echo "   Bucket ${BUCKET_NAME} already exists"
else
    gsutil mb -p ${PROJECT_ID} -c STANDARD -l ${REGION} gs://${BUCKET_NAME}
    echo "✅ Created bucket: ${BUCKET_NAME}"
fi

# Configure bucket for website hosting
echo "🌐 Configuring bucket for website hosting..."
gsutil web set -m index.html -e 404.html gs://${BUCKET_NAME}

# Make bucket publicly readable
echo "🔓 Setting bucket permissions..."
gsutil iam ch allUsers:objectViewer gs://${BUCKET_NAME}

# Set default cache control for HTML files
echo "⚙️  Setting cache headers..."
gsutil -m setmeta -h "Cache-Control:public, max-age=3600" gs://${BUCKET_NAME}/**/*.html 2>/dev/null || true
gsutil -m setmeta -h "Cache-Control:public, max-age=31536000" gs://${BUCKET_NAME}/**/*.css 2>/dev/null || true
gsutil -m setmeta -h "Cache-Control:public, max-age=31536000" gs://${BUCKET_NAME}/**/*.js 2>/dev/null || true
gsutil -m setmeta -h "Cache-Control:public, max-age=31536000" gs://${BUCKET_NAME}/**/*.woff2 2>/dev/null || true

echo "✅ GCS bucket configured!"
echo ""
echo "📝 Next steps for Cloud CDN + Load Balancer:"
echo ""
echo "1. Create HTTPS Load Balancer with Cloud CDN backend:"
echo "   gcloud compute backend-buckets create ${BUCKET_NAME}-backend \\"
echo "     --gcs-bucket-name=${BUCKET_NAME} \\"
echo "     --enable-cdn \\"
echo "     --project=${PROJECT_ID}"
echo ""
echo "2. Create URL map:"
echo "   gcloud compute url-maps create ${BUCKET_NAME}-url-map \\"
echo "     --default-backend-bucket=${BUCKET_NAME}-backend \\"
echo "     --project=${PROJECT_ID}"
echo ""
echo "3. Create HTTPS proxy with SSL certificate:"
echo "   gcloud compute target-https-proxies create ${BUCKET_NAME}-https-proxy \\"
echo "     --url-map=${BUCKET_NAME}-url-map \\"
echo "     --ssl-certificates=${DOMAIN}-ssl-cert \\"
echo "     --project=${PROJECT_ID}"
echo ""
echo "4. Create global forwarding rule:"
echo "   gcloud compute forwarding-rules create ${BUCKET_NAME}-forwarding-rule \\"
echo "     --target-https-proxy=${BUCKET_NAME}-https-proxy \\"
echo "     --ports=443 \\"
echo "     --global \\"
echo "     --project=${PROJECT_ID}"
echo ""
echo "5. Get Load Balancer IP:"
echo "   gcloud compute forwarding-rules describe ${BUCKET_NAME}-forwarding-rule \\"
echo "     --global \\"
echo "     --format='value(IPAddress)' \\"
echo "     --project=${PROJECT_ID}"
echo ""
echo "6. Update DNS A record for ${DOMAIN} to point to the Load Balancer IP"
echo ""
echo "⚠️  Note: SSL certificate must be created separately using:"
echo "   gcloud compute ssl-certificates create ${DOMAIN}-ssl-cert \\"
echo "     --domains=${DOMAIN} \\"
echo "     --global \\"
echo "     --project=${PROJECT_ID}"
echo ""
echo "✅ Infrastructure setup complete!"
echo "   Bucket: gs://${BUCKET_NAME}"
echo "   Region: ${REGION}"

