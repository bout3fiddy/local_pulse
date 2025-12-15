#!/bin/bash
# Run database migrations on Cloud SQL via Cloud SQL Proxy

set -e

PROJECT_ID="localpulse-469114"
INSTANCE="de-onderbuik-db"
REGION="europe-west1"
PROXY_PORT=5433
DB_NAME="de-onderbuik-db"

echo "🔌 Checking Cloud SQL Proxy connection..."
if ! lsof -i :${PROXY_PORT} > /dev/null 2>&1; then
    echo "❌ Cloud SQL Proxy not running on port ${PROXY_PORT}"
    echo "   Start it with: cloud-sql-proxy ${PROJECT_ID}:${REGION}:${INSTANCE} --port ${PROXY_PORT}"
    exit 1
fi

echo "✅ Cloud SQL Proxy is running"

# Get database password from Secret Manager
echo "🔐 Fetching database credentials..."
DB_PASSWORD=$(python3 -c "
from google.cloud import secretmanager
import re
client = secretmanager.SecretManagerServiceClient()
name = 'projects/${PROJECT_ID}/secrets/DATABASE_URL/versions/latest'
response = client.access_secret_version(request={'name': name})
db_url = response.payload.data.decode('UTF-8')
m = re.search(r'://([^:]+):([^@]+)@', db_url)
print(m.group(2) if m else '')
" 2>/dev/null | tail -1)

if [ -z "$DB_PASSWORD" ]; then
    echo "❌ Failed to get database password from Secret Manager"
    exit 1
fi

export PGPASSWORD="${DB_PASSWORD}"

# Run migrations in order
MIGRATIONS=(
    "008_stage1_schema.sql"
    "009_cost_telemetry_schema.sql"
    "010_recurring_events.sql"
    "011_content_moderation.sql"
    "012_event_types_registry.sql"
    "013_multiple_urls.sql"
    "014_series_events.sql"
)

echo ""
echo "📦 Running migrations..."

for migration in "${MIGRATIONS[@]}"; do
    if [ -f "migrations/${migration}" ]; then
        echo "  → Running ${migration}..."
        psql -h localhost -p ${PROXY_PORT} -U postgres -d ${DB_NAME} \
            -f "migrations/${migration}" > /dev/null 2>&1
        echo "    ✅ ${migration} completed"
    else
        echo "  ⚠️  ${migration} not found, skipping"
    fi
done

echo ""
echo "✅ All migrations completed!"

# Verify tables exist
echo ""
echo "🔍 Verifying schema..."
psql -h localhost -p ${PROXY_PORT} -U postgres -d ${DB_NAME} -c "
SELECT 
    CASE WHEN EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'entity_cache') 
         THEN '✅ entity_cache table exists'
         ELSE '❌ entity_cache table missing' END as entity_cache_check,
    CASE WHEN EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'posters' AND column_name = 'user_provided_urls')
         THEN '✅ posters.user_provided_urls column exists'
         ELSE '❌ posters.user_provided_urls column missing' END as user_urls_check,
    CASE WHEN EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'api_call_metrics')
         THEN '✅ api_call_metrics table exists'
         ELSE '❌ api_call_metrics table missing' END as metrics_check;
"

unset PGPASSWORD
