#!/bin/bash
#
# Start local development environment: model service, ingestion API, and frontend.
#
# Architecture:
#   - Model Service (port 8082): Heavy ML processing with MobileNetV3
#   - Ingestion API (port 8001): Lightweight service that calls model service
#   - Frontend (port 8000): User-facing web app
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

# Clear port 8082 (model service)
echo "🧹 Clearing port 8082 (model service)..."
PORT=8082
PID=$(lsof -ti:$PORT 2>/dev/null || echo "")
if [ ! -z "$PID" ]; then
    echo "   Killing process $PID on port $PORT..."
    kill -9 $PID 2>/dev/null || true
    sleep 1
    echo "   ✅ Port cleared"
else
    echo "   ✅ Port 8082 is free"
fi
echo ""

# Database configuration
# Use SUPABASE_DATABASE_URL from .env (cloud Supabase with all data)
# Only fall back to local DB if USE_LOCAL_DB=true is explicitly set
if [ "$USE_LOCAL_DB" = "true" ]; then
    echo "🏠 USE_LOCAL_DB=true - Using local database"
    if [ -z "$DATABASE_URL_LOCAL" ]; then
        export DATABASE_URL_LOCAL="postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
    fi
    export DATABASE_URL="$DATABASE_URL_LOCAL"
    export SUPABASE_DATABASE_URL="$DATABASE_URL_LOCAL"
else
    echo "☁️  Using Supabase cloud database"
    if [ -z "$SUPABASE_DATABASE_URL" ]; then
        echo "❌ SUPABASE_DATABASE_URL not set in .env"
        echo "   Set it in .env or use USE_LOCAL_DB=true for local database"
        exit 1
    fi
    export DATABASE_URL="$SUPABASE_DATABASE_URL"
fi

# Set Model Service URL for ingestion to call
export MODEL_SERVICE_URL="http://localhost:8082"
echo "🤖 MODEL_SERVICE_URL=$MODEL_SERVICE_URL"

# Force local ingestion API URL for frontend
export INGESTION_API_URL="http://localhost:8001"
echo "🌐 INGESTION_API_URL=$INGESTION_API_URL"

# Set storage to local filesystem in LOCAL_MODE
export POSTER_STORAGE_DIR="storage/posters"
echo "📁 POSTER_STORAGE_DIR=$POSTER_STORAGE_DIR (local filesystem)"
echo ""

# ============================================================
# Start Model Service (Heavy ML - MobileNetV3)
# ============================================================
echo "🧠 Starting model service on port 8082..."
echo "   (First request will be slow - loading MobileNetV3 model)"
poetry run python -m uvicorn apps.model_service.main:app --reload --host 0.0.0.0 --port 8082 > /tmp/model-service.log 2>&1 &
MODEL_PID=$!

echo "   ⏳ Waiting for model service to start..."
sleep 3

if ! kill -0 $MODEL_PID 2>/dev/null; then
    echo "   ❌ Failed to start model service. Check /tmp/model-service.log for errors."
    cat /tmp/model-service.log 2>/dev/null || true
    exit 1
fi

echo "   ✅ Model service started (PID: $MODEL_PID)"
echo "   📋 Logs: /tmp/model-service.log"
echo ""

# ============================================================
# Start Ingestion API (Lightweight)
# ============================================================
echo "📥 Starting ingestion API on port 8001..."
poetry run python -m uvicorn apps.ingestion.main:app --reload --host 0.0.0.0 --port 8001 > /tmp/ingestion-api.log 2>&1 &
INGESTION_PID=$!

echo "   ⏳ Waiting for ingestion API to start..."
sleep 2

if ! kill -0 $INGESTION_PID 2>/dev/null; then
    echo "   ❌ Failed to start ingestion API. Check /tmp/ingestion-api.log for errors."
    cat /tmp/ingestion-api.log 2>/dev/null || true
    kill $MODEL_PID 2>/dev/null || true
    exit 1
fi

echo "   ✅ Ingestion API started (PID: $INGESTION_PID)"
echo "   📋 Logs: /tmp/ingestion-api.log"
echo ""

# Setup cleanup trap to kill all services on exit
cleanup() {
    echo ""
    echo "🛑 Stopping services..."
    kill $INGESTION_PID 2>/dev/null || true
    kill $MODEL_PID 2>/dev/null || true
    wait $INGESTION_PID 2>/dev/null || true
    wait $MODEL_PID 2>/dev/null || true
    echo "✅ Cleanup complete"
    exit
}
trap cleanup EXIT INT TERM

# ============================================================
# Start Frontend (Foreground)
# ============================================================
echo "🌐 Starting frontend on port 8000..."
echo ""
echo "════════════════════════════════════════════════════════"
echo "  Local Development Environment Ready"
echo "════════════════════════════════════════════════════════"
echo ""
echo "  🌐 Frontend:       http://localhost:8000"
echo "  📥 Ingestion API:  http://localhost:8001"
echo "  🧠 Model Service:  http://localhost:8082"
echo ""
echo "  📊 Health Checks:"
echo "     curl http://localhost:8001/api/v1/health"
echo "     curl http://localhost:8082/health"
echo ""
echo "  📋 Logs:"
echo "     tail -f /tmp/model-service.log"
echo "     tail -f /tmp/ingestion-api.log"
echo ""
echo "  📊 Database: ${USE_LOCAL_DB:+LOCAL: }$DATABASE_URL"
echo ""
echo "  Press Ctrl+C to stop all services"
echo "════════════════════════════════════════════════════════"
echo ""

poetry run python -m uvicorn apps.frontend.main:app --reload --host 0.0.0.0 --port 8000

