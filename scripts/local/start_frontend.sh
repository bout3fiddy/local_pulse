#!/bin/bash
#
# Start local frontend server and ingestion API with DATABASE_URL_LOCAL.
#
# Usage:
#   ./scripts/local/start_frontend.sh
#

set -e

echo "🚀 Starting local development environment..."
echo ""

# Change to project root directory
cd "$(dirname "$0")/../.."

# Source .env file if it exists
if [ -f ".env" ]; then
    echo "📄 Loading .env file..."
    set -a  # Export all variables
    source .env
    set +a
fi

# Ensure LOCAL_MODE is set for local services
export LOCAL_MODE="true"
echo "🏠 LOCAL_MODE=true (local development mode)"
echo ""

# Clear port 8000 (frontend)
echo "🧹 Clearing port 8000 (frontend)..."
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

# Clear port 8001 (ingestion API)
echo "🧹 Clearing port 8001 (ingestion API)..."
PORT=8001
PID=$(lsof -ti:$PORT 2>/dev/null || echo "")
if [ ! -z "$PID" ]; then
    echo "   Killing process $PID on port $PORT..."
    kill -9 $PID 2>/dev/null || true
    sleep 1
    echo "   ✅ Port cleared"
else
    echo "   ✅ Port 8001 is free"
fi
echo ""

# Check if DATABASE_URL_LOCAL is set
if [ -z "$DATABASE_URL_LOCAL" ]; then
    echo "⚠️  DATABASE_URL_LOCAL not set in .env"
    echo "   Using default: postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
    echo ""
    export DATABASE_URL_LOCAL="postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
fi

# Set DATABASE_URL to DATABASE_URL_LOCAL for both services
# IMPORTANT: Unset DATABASE_URL first to prevent it from overriding DATABASE_URL_LOCAL
unset DATABASE_URL
export DATABASE_URL="$DATABASE_URL_LOCAL"

# Force local ingestion API URL
export INGESTION_API_URL="http://localhost:8001"
echo "🌐 INGESTION_API_URL=$INGESTION_API_URL"

# Also set GCS_BUCKET_NAME if not set (for poster URLs)
if [ -z "$GCS_BUCKET_NAME" ]; then
    export GCS_BUCKET_NAME="localpulse-posters"
fi

# Start ingestion API in background
echo "🚀 Starting ingestion API on port 8001..."
poetry run python -m uvicorn apps.ingestion.main:app --reload --host 0.0.0.0 --port 8001 > /tmp/ingestion-api.log 2>&1 &
INGESTION_PID=$!

# Wait a moment for ingestion API to start
echo "   ⏳ Waiting for ingestion API to start..."
sleep 2

# Check if ingestion API started successfully
if ! kill -0 $INGESTION_PID 2>/dev/null; then
    echo "   ❌ Failed to start ingestion API. Check /tmp/ingestion-api.log for errors."
    cat /tmp/ingestion-api.log 2>/dev/null || true
    exit 1
fi

# Setup cleanup trap to kill ingestion API on exit
trap "echo ''; echo '🛑 Stopping ingestion API...'; kill $INGESTION_PID 2>/dev/null || true; wait $INGESTION_PID 2>/dev/null || true; echo '✅ Cleanup complete'; exit" EXIT INT TERM

echo "   ✅ Ingestion API started (PID: $INGESTION_PID)"
echo "   📋 Logs: /tmp/ingestion-api.log"
echo ""

# Start frontend in foreground
echo "🚀 Starting frontend on port 8000..."
echo "📊 Database: $DATABASE_URL"
echo "📦 GCS Bucket: $GCS_BUCKET_NAME"
echo ""
echo "🌐 Frontend: http://localhost:8000"
echo "🌐 Ingestion API: http://localhost:8001"
echo "📊 Health check: http://localhost:8001/api/v1/health"
echo ""
echo "Press Ctrl+C to stop both services"
echo ""

poetry run python -m uvicorn apps.frontend.main:app --reload --host 0.0.0.0 --port 8000

