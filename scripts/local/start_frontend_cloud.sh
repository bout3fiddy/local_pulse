#!/bin/bash
#
# Start local frontend server with Cloud SQL (via Cloud SQL Proxy).
#
# Requires Cloud SQL Proxy to be running on port 5433:
#   cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db --port 5433
#
# Usage:
#   ./scripts/local/start_frontend_cloud.sh
#

set -e

echo "🚀 Starting local frontend with Cloud SQL backend..."
echo ""

# Kill any process using port 8000
echo "🧹 Clearing port 8000..."
PORT=8000
PID=$(lsof -ti:$PORT 2>/dev/null || echo "")
if [ ! -z "$PID" ]; then
    echo "   Killing process $PID on port $PORT..."
    kill -9 $PID 2>/dev/null || true
    sleep 1
    echo "   ✅ Port cleared"
else
    echo "   ✅ Port 8000 is free"
fi
echo ""

# Start Cloud SQL Proxy if not already running
echo "🔍 Checking Cloud SQL Proxy..."
if ! lsof -i :5433 > /dev/null 2>&1; then
    echo "   Starting Cloud SQL Proxy..."
    nohup cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db \
        --port 5433 \
        --credentials-file ~/.config/gcloud/application_default_credentials.json \
        > /tmp/cloud-sql-proxy.log 2>&1 &
    sleep 3
    if lsof -i :5433 > /dev/null 2>&1; then
        echo "   ✅ Cloud SQL Proxy started on port 5433"
    else
        echo "❌ Failed to start Cloud SQL Proxy"
        cat /tmp/cloud-sql-proxy.log
        exit 1
    fi
else
    echo "   ✅ Cloud SQL Proxy is already running on port 5433"
fi
echo ""

# Unset DATABASE_URL_LOCAL to force use of Cloud SQL Proxy connection
unset DATABASE_URL_LOCAL
unset DATABASE_URL

# Set GCS bucket name
export GCS_BUCKET_NAME="${GCS_BUCKET_NAME:-localpulse-posters}"

# Navigate to project root
cd "$(dirname "$0")/../.."

echo "☁️  Using Cloud SQL Proxy connection (localhost:5433)"
echo "📦 GCS Bucket: $GCS_BUCKET_NAME"
echo ""
echo "🌐 Frontend will be available at: http://localhost:8000"
echo ""

poetry run python -m uvicorn apps.frontend.main:app --reload --host 0.0.0.0 --port 8000

