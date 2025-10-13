# GCP Deployment Guide - Complete Setup

Project: localpulse-469114
Region: europe-west1

---

## 1. Enable Required APIs (5 minutes)

### Steps:

```bash
# Enable all required APIs
gcloud services enable \
  sqladmin.googleapis.com \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  cloudbuild.googleapis.com \
  storage.googleapis.com \
  --project=localpulse-469114
```

### Environment Variables:

```bash
# Add to .env (already have):
GCP_PROJECT_ID="localpulse-469114"
GCP_REGION="europe-west1"
GOOGLE_APPLICATION_CREDENTIALS="./secrets/localpulse-469114-506965ea42a6.json"
```

**Manual Steps:** None - all via CLI

---

## 2. Cloud SQL PostgreSQL (15 minutes)

### Steps:

```bash
# Create PostgreSQL 15 instance (17 requires expensive ENTERPRISE_PLUS tier)
gcloud sql instances create localpulse-db \
  --database-version=POSTGRES_15 \
  --tier=db-f1-micro \
  --region=europe-west1 \
  --storage-type=SSD \
  --storage-size=10GB \
  --backup \
  --backup-start-time=03:00 \
  --project=localpulse-469114

# Note: Using public IP for simplicity. For production, use private IP with VPC connector.

# Set root password (you'll be prompted)
gcloud sql users set-password postgres \
  --instance=localpulse-db \
  --password=D0D"u4r8c+/|MFdk \
  --project=localpulse-469114

# Create database
gcloud sql databases create localpulse_production \
  --instance=localpulse-db \
  --project=localpulse-469114

# Get connection name
gcloud sql instances describe localpulse-db \
  --format='value(connectionName)' \
  --project=localpulse-469114
# Output: localpulse-469114:europe-west1:localpulse-db
```

### Environment Variables:

```bash
# Add to .env:
DATABASE_URL="postgresql://postgres:YOUR_PASSWORD@/localpulse_production?host=/cloudsql/localpulse-469114:europe-west1:localpulse-db"
CLOUD_SQL_CONNECTION_NAME="localpulse-469114:europe-west1:localpulse-db"
DB_PASSWORD="YOUR_SECURE_PASSWORD_HERE"
```

### Manual Steps:

- None - all automated via CLI
- Wait 5-10 minutes for instance to be created

**Cost:** ~$10-15/month (db-f1-micro tier)

---

## 3. Cloud Storage Bucket for Posters (2 minutes)

### Steps:

```bash
# Create bucket
gsutil mb -l europe-west1 \
  -c STANDARD \
  gs://localpulse-posters/

# Set lifecycle policy (delete old temp files after 7 days)
cat > /tmp/lifecycle.json << 'EOF'
{
  "lifecycle": {
    "rule": [
      {
        "action": {"type": "Delete"},
        "condition": {
          "age": 7,
          "matchesPrefix": ["temp/"]
        }
      }
    ]
  }
}
EOF

gsutil lifecycle set /tmp/lifecycle.json gs://localpulse-posters/

# Set permissions (allow services to read/write)
gsutil iam ch \
  serviceAccount:940133235587-compute@developer.gserviceaccount.com:objectAdmin \
  gs://localpulse-posters/
```

### Environment Variables:

```bash
# Add to .env:
GCS_BUCKET_NAME="localpulse-posters"
GCS_BUCKET_URL="gs://localpulse-posters"
POSTER_STORAGE_PATH="posters/accepted"  # Path within bucket
```

### Manual Steps:

- None

**Cost:** ~$0.02/GB/month + ~$0.01/month operations = ~$1-2/month

---

## 4. Artifact Registry for Docker Images (5 minutes)

### Steps:

```bash
# Create Docker repository
gcloud artifacts repositories create localpulse \
  --repository-format=docker \
  --location=europe-west1 \
  --description="Local Pulse Docker images" \
  --project=localpulse-469114

# Configure Docker auth
gcloud auth configure-docker europe-west1-docker.pkg.dev

# Build and push ingestion image
docker build \
  -f deployment/Dockerfile.ingestion \
  -t europe-west1-docker.pkg.dev/localpulse-469114/localpulse/ingestion:latest \
  .

docker push europe-west1-docker.pkg.dev/localpulse-469114/localpulse/ingestion:latest

# Build and push enrichment image
docker build \
  -f deployment/Dockerfile.enrichment \
  -t europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest \
  .

docker push europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest
```

### Environment Variables:

```bash
# Add to .env:
GCP_ARTIFACT_REGISTRY="europe-west1-docker.pkg.dev/localpulse-469114/localpulse"
INGESTION_IMAGE="${GCP_ARTIFACT_REGISTRY}/ingestion:latest"
ENRICHMENT_IMAGE="${GCP_ARTIFACT_REGISTRY}/enrichment:latest"
```

### Manual Steps:

- None

**Cost:** ~$0.10/GB/month = ~$1-2/month for 2 images

---

## 5. Cloud Run - Ingestion API Service (10 minutes)

### Steps:

```bash
# Deploy ingestion service
gcloud run deploy ingestion-api \
  --image=europe-west1-docker.pkg.dev/localpulse-469114/localpulse/ingestion:latest \
  --platform=managed \
  --region=europe-west1 \
  --allow-unauthenticated \
  --port=8080 \
  --memory=2Gi \
  --cpu=2 \
  --min-instances=0 \
  --max-instances=10 \
  --timeout=300 \
  --set-env-vars="MOONDREAM_API_KEY=${MOONDREAM_API_KEY},SSCD_THRESHOLD=0.80,GCS_BUCKET_NAME=localpulse-posters" \
  --set-cloudsql-instances=localpulse-469114:europe-west1:localpulse-db \
  --set-secrets=DATABASE_URL=DATABASE_URL:latest \
  --project=localpulse-469114

# Get service URL
gcloud run services describe ingestion-api \
  --platform=managed \
  --region=europe-west1 \
  --format='value(status.url)' \
  --project=localpulse-469114
```

### Environment Variables (Already in .env):

```bash
MOONDREAM_API_KEY="your-key"  # ✅ Already set
SSCD_THRESHOLD="0.80"
GCS_BUCKET_NAME="localpulse-posters"
DATABASE_URL="postgresql://postgres:PASSWORD@/localpulse_production?host=/cloudsql/localpulse-469114:europe-west1:localpulse-db"
```

### Manual Steps:

**In GCP Console:**

1. Go to Secret Manager
2. Create secret named "DATABASE_URL"
3. Value: The DATABASE_URL from above
4. Grant Cloud Run service account access to read secret

**OR via CLI:**

```bash
# Create secret
echo -n "postgresql://postgres:PASSWORD@/localpulse_production?host=/cloudsql/localpulse-469114:europe-west1:localpulse-db" | \
  gcloud secrets create DATABASE_URL --data-file=- --project=localpulse-469114

# Grant access
gcloud secrets add-iam-policy-binding DATABASE_URL \
  --member="serviceAccount:940133235587-compute@developer.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor" \
  --project=localpulse-469114
```

**Cost:** ~$0.06/hour when running (scales to zero) = ~$10-20/month typical usage

---

## 6. Cloud Run Jobs - Enrichment Worker (10 minutes)

### Steps:

```bash
# Deploy enrichment worker as Cloud Run Job
gcloud run jobs create enrichment-worker \
  --image=europe-west1-docker.pkg.dev/localpulse-469114/localpulse/enrichment:latest \
  --region=europe-west1 \
  --memory=1Gi \
  --cpu=1 \
  --max-retries=3 \
  --task-timeout=3600 \
  --set-env-vars="OPENROUTER_API_KEY=${OPENROUTER_API_KEY},MULTIMODAL_MODEL=google/gemini-2.5-flash-lite-preview-09-2025,GOOGLE_PLACES_API_KEY=${GOOGLE_PLACES_API_KEY},SPOTIFY_CLIENT_ID=${SPOTIFY_CLIENT_ID},SPOTIFY_CLIENT_SECRET=${SPOTIFY_CLIENT_SECRET},GCS_BUCKET_NAME=localpulse-posters,POLLING_INTERVAL=60,BATCH_SIZE=5" \
  --set-cloudsql-instances=localpulse-469114:europe-west1:localpulse-db \
  --set-secrets=DATABASE_URL=DATABASE_URL:latest \
  --project=localpulse-469114

# Run the job manually to test
gcloud run jobs execute enrichment-worker \
  --region=europe-west1 \
  --project=localpulse-469114

# Set up Cloud Scheduler to run every minute
gcloud scheduler jobs create http enrichment-worker-trigger \
  --location=europe-west1 \
  --schedule="* * * * *" \
  --uri="https://europe-west1-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/localpulse-469114/jobs/enrichment-worker:run" \
  --http-method=POST \
  --oauth-service-account-email=940133235587-compute@developer.gserviceaccount.com \
  --project=localpulse-469114
```

### Environment Variables (Already in .env):

```bash
OPENROUTER_API_KEY="your-key"  # ✅ Already set
MULTIMODAL_MODEL="google/gemini-2.5-flash-lite-preview-09-2025"  # ✅ Already set
GOOGLE_PLACES_API_KEY="your-key"  # ✅ Already set
SPOTIFY_CLIENT_ID="your-key"  # ✅ Already set
SPOTIFY_CLIENT_SECRET="your-key"  # ✅ Already set
GCS_BUCKET_NAME="localpulse-posters"
POLLING_INTERVAL="60"
BATCH_SIZE="5"
```

### Manual Steps:

- Enable Cloud Scheduler API (one-time):
  ```bash
  gcloud services enable cloudscheduler.googleapis.com --project=localpulse-469114
  ```

**Cost:** ~$0.10/execution × 1440/day = ~$4-5/month

---

## Summary: What Needs Manual Work

### Absolutely Manual (GCP Console):

1. **Nothing!** Everything can be done via CLI

### Requires Decision/Input from You:

1. **Cloud SQL password** - Choose a secure password
2. **Review costs** - Approve ~$25-30/month total
3. **Test credentials** - Verify service account has permissions

### One-Time CLI Commands:

```bash
# Enable APIs
gcloud services enable sqladmin.googleapis.com run.googleapis.com \
  artifactregistry.googleapis.com cloudscheduler.googleapis.com \
  --project=localpulse-469114

# Create secret for DATABASE_URL
echo -n "YOUR_DATABASE_URL_HERE" | \
  gcloud secrets create DATABASE_URL --data-file=- --project=localpulse-469114
```

---

## Key Differences vs Railway

| Aspect             | Railway      | GCP                                |
| ------------------ | ------------ | ---------------------------------- |
| **Shared Storage** | ❌ No        | ✅ Yes (Cloud Storage)             |
| **Setup Time**     | 10 min       | 40-60 min                          |
| **Deployment**     | `railway up` | Build + push + deploy (3 commands) |
| **Cost**           | $15-20/mo    | $25-30/mo                          |
| **Control**        | Limited      | Full                               |
| **Debugging**      | Hard         | Easier (logs, metrics)             |

---

## Total Setup Time

- APIs enable: 2 minutes
- Cloud SQL: 10 minutes
- Cloud Storage: 2 minutes
- Artifact Registry: 2 minutes
- Build/Push images: 15 minutes
- Deploy Cloud Run: 10 minutes
- Deploy Cloud Run Job: 10 minutes
- Cloud Scheduler: 5 minutes
- **Total: 55-60 minutes**

---

## What You'll Need from .env

**Already Have:**

- ✅ GCP_PROJECT_ID
- ✅ GOOGLE_APPLICATION_CREDENTIALS
- ✅ MOONDREAM_API_KEY
- ✅ OPENROUTER_API_KEY
- ✅ GOOGLE_PLACES_API_KEY
- ✅ SPOTIFY_CLIENT_ID
- ✅ SPOTIFY_CLIENT_SECRET

**Need to Add:**

- DATABASE_URL (after Cloud SQL created)
- CLOUD_SQL_CONNECTION_NAME (after Cloud SQL created)
- GCS_BUCKET_NAME="localpulse-posters"
- GCP_REGION="europe-west1"

Ready to proceed?
