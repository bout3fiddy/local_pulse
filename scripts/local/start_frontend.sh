#!/bin/bash
set -e

cd "$(dirname "$0")/../.."

echo "🚀 Starting local development environment..."
echo ""

if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

# Force cloud mode for staging - unset LOCAL_MODE if it was in .env
unset LOCAL_MODE
unset POSTER_STORAGE_DIR

# Validate required env vars
if [ -z "$SUPABASE_DATABASE_URL" ]; then
    echo "❌ SUPABASE_DATABASE_URL not set in .env"
    exit 1
fi

if [ -z "$SUPABASE_STORAGE_BUCKET" ]; then
    echo "❌ SUPABASE_STORAGE_BUCKET not set in .env"
    echo "   Add: SUPABASE_STORAGE_BUCKET=posters"
    exit 1
fi

if [ -z "$SUPABASE_URL" ] || [ -z "$SUPABASE_SECRET_KEY" ]; then
    echo "❌ SUPABASE_URL or SUPABASE_SECRET_KEY not set in .env"
    exit 1
fi

export DATABASE_URL="$SUPABASE_DATABASE_URL"
export MODEL_SERVICE_URL="http://localhost:8082"
export INGESTION_API_URL="http://localhost:8001"

clear_port() {
    local port=$1
    local pid=$(lsof -ti:$port 2>/dev/null || echo "")
    if [ ! -z "$pid" ]; then
        kill -9 $pid 2>/dev/null || true
        sleep 1
    fi
}

clear_port 8000
clear_port 8001
clear_port 8082

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
NC='\033[0m'

prefix_logs() {
    local prefix="$1"
    local color="$2"
    while IFS= read -r line; do
        echo -e "${color}[${prefix}]${NC} $line"
    done
}

echo "════════════════════════════════════════════════════════"
echo "  Configuration"
echo "════════════════════════════════════════════════════════"
echo "  Database: Supabase (${SUPABASE_URL})"
echo "  Storage:  Supabase (bucket: ${SUPABASE_STORAGE_BUCKET})"
echo "════════════════════════════════════════════════════════"
echo ""

echo "🧠 Starting model service..."
poetry run python -m uvicorn apps.model_service.main:app --reload --host 0.0.0.0 --port 8082 2>&1 | prefix_logs "MODEL" "$CYAN" &
MODEL_PID=$!
sleep 3

if ! kill -0 $MODEL_PID 2>/dev/null; then
    echo "❌ Model service failed to start"
    exit 1
fi

echo "📥 Starting ingestion API..."
poetry run python -m uvicorn apps.ingestion.main:app --reload --host 0.0.0.0 --port 8001 2>&1 | prefix_logs "INGEST" "$GREEN" &
INGESTION_PID=$!
sleep 2

if ! kill -0 $INGESTION_PID 2>/dev/null; then
    echo "❌ Ingestion API failed to start"
    kill $MODEL_PID 2>/dev/null || true
    exit 1
fi

cleanup() {
    echo ""
    echo "🛑 Stopping services..."
    kill $INGESTION_PID $MODEL_PID 2>/dev/null || true
    wait $INGESTION_PID $MODEL_PID 2>/dev/null || true
    echo "✅ Done"
    exit
}
trap cleanup EXIT INT TERM

echo ""
echo "════════════════════════════════════════════════════════"
echo "  Ready"
echo "════════════════════════════════════════════════════════"
echo "  🌐 Frontend:  http://localhost:8000"
echo "  📥 Ingestion: http://localhost:8001"
echo "  🧠 Model:     http://localhost:8082"
echo ""
echo -e "  ${CYAN}[MODEL]${NC} ${GREEN}[INGEST]${NC} ${YELLOW}[FRONT]${NC}"
echo ""
echo "  Press Ctrl+C to stop"
echo "════════════════════════════════════════════════════════"
echo ""

poetry run python -m uvicorn apps.frontend.main:app --reload --host 0.0.0.0 --port 8000 2>&1 | prefix_logs "FRONT" "$YELLOW"
